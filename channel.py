"""Session-only YouTube identity, read-only API queries and creator reports."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import re
import threading
import time

import requests

if __package__:
    from .publish import PublishError, TOKEN, SCOPE, browser_code, client_config
else:
    from publish import PublishError, TOKEN, SCOPE, browser_code, client_config

READ = "https://www.googleapis.com/auth/youtube.readonly"
ANALYTICS = "https://www.googleapis.com/auth/yt-analytics.readonly"
SCOPES = (READ, ANALYTICS, SCOPE)
DATA = "https://youtube.googleapis.com/youtube/v3/"
REPORTS = "https://youtubeanalytics.googleapis.com/v2/reports"
RESOURCES = frozenset(("channels", "search", "videos", "playlists", "playlistItems",
                       "videoCategories", "i18nRegions", "i18nLanguages", "commentThreads"))
METRICS = "views,estimatedMinutesWatched,averageViewDuration,subscribersGained"
TIMEOUT = (10, 32)


def _check(stop):
    if stop.is_set():
        raise PublishError("Cancelled.")


def _response(http, api):
    try:
        data = http.json()
    except ValueError:
        data = {}
    if http.status_code == 200:
        if isinstance(data, dict) and data:
            return data
        raise PublishError("Google returned an unreadable response. Try again later.")
    try:
        error = data["error"]
        reason = error if isinstance(error, str) else (error.get("errors") or [{}])[0].get("reason")
    except (AttributeError, TypeError, KeyError, IndexError):
        reason = ""
    if reason in ("quotaExceeded", "dailyLimitExceeded", "dailyLimitExceededUnreg"):
        raise PublishError("This Google Cloud project has reached its YouTube quota. Try again later.")
    if http.status_code == 429 or reason in ("rateLimitExceeded", "userRateLimitExceeded"):
        raise PublishError("YouTube rate limit reached. Wait a moment before trying again.")
    if reason in ("accessNotConfigured", "serviceDisabled"):
        raise PublishError(f"Enable {api} in the Google Cloud project that owns this OAuth client.")
    if reason == "invalid_client":
        raise PublishError("Choose the current desktop OAuth client JSON from Google Cloud.")
    if reason == "youtubeSignupRequired":
        raise PublishError("This Google account needs a YouTube channel before it can connect.")
    if reason == "invalid_grant" or http.status_code == 401:
        raise PublishError("Your Google sign-in expired. Reconnect the channel.")
    if http.status_code == 403:
        raise PublishError(f"Google denied access. Check {api}, channel ownership and the permissions granted at sign-in.")
    if api == "Google sign-in":
        raise PublishError("Google sign-in failed. Check the desktop client JSON and test users.")
    raise PublishError(f"{api} returned HTTP {http.status_code}. Please try again later.")


def _request(method, endpoint, api, stop, **kwargs):
    _check(stop)
    try:
        http = method(endpoint, timeout=TIMEOUT, allow_redirects=False, **kwargs)
    except requests.RequestException:
        raise PublishError(f"Could not reach {api}. Check your connection and try again.") from None
    _check(stop)
    return http


class _Grant:
    """One account grant. Concurrent workers share a single refresh operation."""
    def __init__(self, client, grant, stop):
        self.client = client
        self._lock = threading.Lock()
        self.refresh = ""
        self.scopes = frozenset(SCOPES)
        self._exchange(grant, stop)

    def _exchange(self, fields, stop):
        api = "Google sign-in"
        reply = _request(requests.post, TOKEN, api, stop, data={**self.client, **fields})
        data = _response(reply, api)
        try:
            token = data["access_token"]
            if not isinstance(token, str) or not token:
                raise ValueError()
            expiry = int(data.get("expires_in", 3600))
            scopes = frozenset(data["scope"].split()) if "scope" in data else self.scopes
        except (KeyError, ValueError, TypeError, AttributeError):
            raise PublishError("Google returned incomplete sign-in details. Please reconnect.") from None
        self.scopes = scopes
        self.token = token
        self.expires = time.monotonic() + max(0, expiry - min(120, expiry // 5))
        self.refresh = data.get("refresh_token", self.refresh)

    def headers(self, scope, stop, failed_token=None):
        with self._lock:
            _check(stop)
            if time.monotonic() >= self.expires or self.token == failed_token:
                if not self.refresh:
                    raise PublishError("Google sign-in expired. Reconnect your channel to continue.")
                self._exchange({"grant_type": "refresh_token", "refresh_token": self.refresh}, stop)
            if scope not in self.scopes:
                access = {READ: "YouTube account access", ANALYTICS: "YouTube Analytics access",
                          SCOPE: "YouTube uploads"}[scope]
                raise PublishError(f"Reconnect the channel and allow {access} on Google's consent screen.")
            return {"Authorization": "Bearer " + self.token}


def _read(grant, endpoint, params, stop):
    analytics = endpoint == REPORTS
    scope, api = (ANALYTICS, "YouTube Analytics API") if analytics else (READ, "YouTube Data API v3")
    failed = None
    for attempt in range(2):
        headers = grant.headers(scope, stop, failed)
        http = _request(requests.get, endpoint, api, stop, params=params, headers=headers)
        if http.status_code != 401 or attempt:
            return _response(http, api)
        failed = headers["Authorization"][7:]


def _count(value):
    try:
        return int(value)
    except (ValueError, TypeError, OverflowError):
        return 0


def _duration(value):
    # YouTube returns ISO 8601 elapsed time, including days on some long videos.
    match = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)(?:\.\d+)?S)?)?", str(value))
    if not match or not any(match.groups()):
        return None
    return sum(_count(n) * scale for n, scale in zip(match.groups(), (86400, 3600, 60, 1)))


def _rows(data):
    rows = data.get("rows") or []
    if not rows:
        return []
    try:
        fields = [h["name"] for h in data["columnHeaders"]]
        return [dict(zip(fields, row, strict=True)) for row in rows]
    except (TypeError, KeyError, ValueError):
        raise PublishError("The analytics response has unexpected columns. Try refreshing the report.") from None


def _metrics(row):
    # Keep unavailable analytics distinct from measured zeroes in the report cards.
    names = ("views", "minutes", "average", "subscribers")
    return {label: _count(row[key]) if row.get(key) is not None else None
            for label, key in zip(names, METRICS.split(","))}


def _period(days):
    if not isinstance(days, int) or days < 1:
        raise PublishError("Choose at least one day for your report.")
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
    return {"startDate": (today - timedelta(days=days)).isoformat(),
            "endDate": (today - timedelta(days=1)).isoformat()}


class Channel:
    """Keep identity in memory until disconnect. A reconnect invalidates prior operations."""
    def __init__(self, config_path: str):
        self.config_path = config_path
        self._lock = threading.RLock()
        self._grant = None
        self._info = {}
        self._generation = 0

    @property
    def info(self):
        with self._lock:
            return self._info.copy()

    @property
    def can_upload(self):
        with self._lock:
            return bool(self._grant and SCOPE in self._grant.scopes)

    def disconnect(self):
        with self._lock:
            self._generation += 1
            self._grant = None
            self._info = {}

    def connect(self, launch, stop):
        _check(stop)
        client = client_config(self.config_path)
        with self._lock:
            self._generation += 1
            attempt = self._generation
        try:
            code = browser_code(client["client_id"], stop, launch, scope=" ".join(SCOPES))
        except OSError:
            raise PublishError("Google sign-in needs a local browser and an available loopback port.") from None
        except PublishError:
            _check(stop)
            raise
        grant = _Grant(client, code, stop)
        reply = _read(grant, DATA + "channels", {"mine": "true", "part": "snippet,statistics"}, stop)
        channels = reply.get("items") or []
        if not channels or not channels[0].get("id"):
            raise PublishError("No channel found. Sign in with a Google account that owns a YouTube channel.")
        if len(channels) != 1:
            raise PublishError("Google returned several channels. Sign in again and select just one channel.")
        record = channels[0]
        stats = record.get("statistics") or {}
        hidden = stats.get("hiddenSubscriberCount") or stats.get("subscriberCount") is None
        info = dict(id=record["id"], title=(record.get("snippet") or {}).get("title") or record["id"],
                    subscribers=None if hidden else _count(stats.get("subscriberCount")),
                    views=_count(stats.get("viewCount")), videos=_count(stats.get("videoCount")))
        with self._lock:
            _check(stop)
            if attempt != self._generation:
                raise PublishError("This sign-in was superseded.")
            self._grant, self._info = grant, info
            return info.copy()

    def _current(self, expected=None):
        with self._lock:
            if not self._grant:
                raise PublishError("Connect a YouTube channel to continue.")
            if expected is not None and self._grant is not expected:
                raise PublishError("The connected channel changed. Try again with the current channel.")
            return self._grant

    def upload_authorizer(self, channel_id):
        """Bind one confirmed upload to the same account, including token refreshes."""
        with self._lock:
            if self._info.get("id") != channel_id or not self.can_upload:
                raise PublishError("Check the connected channel and allow uploads before continuing.")
            generation = self._generation
        previous = None

        def authorize(stop, force=False):
            nonlocal previous
            with self._lock:
                if generation != self._generation:
                    raise PublishError("The channel connection changed. Review the upload again.")
                grant = self._current()
            result = grant.headers(SCOPE, stop, previous if force else None)
            self._current(grant)
            previous = result["Authorization"][7:]
            return result
        return authorize

    def data(self, resource: str, params: dict, stop) -> dict:
        if resource not in RESOURCES:
            raise PublishError("Unsupported YouTube resource.")
        if any(str(k).lower() in {"access_token", "oauth_token", "key", "callback", "uploadtype"}
               for k in params):
            raise PublishError("Use the connected channel for YouTube authorization.")
        grant = self._current()
        result = _read(grant, DATA + resource, dict(params), stop)
        self._current(grant)
        return result

    def report(self, days: int, stop) -> dict:
        """Read channel totals independently of ranked videos and privacy-limited detail."""
        with self._lock:
            grant = self._current()
            period = _period(days)
            base = {"ids": "channel==" + self._info["id"], **period}
        warnings = []

        def query(metrics=METRICS, **params):
            self._current(grant)
            return _rows(_read(grant, REPORTS, {**base, "metrics": metrics, **params}, stop))

        def optional(label, **params):
            try:
                return query(**params)
            except PublishError as exc:
                _check(stop)
                self._current(grant)
                warnings.append(f"{label} unavailable. {exc}")
                return []

        summary = query()
        if not summary:
            warnings.append("No channel totals are available for these dates yet.")
        totals = _metrics(summary[0] if summary else {})
        daily = [{"date": r["day"], "views": _count(r.get("views")),
                  "minutes": _count(r.get("estimatedMinutesWatched"))}
                 for r in optional("Daily data", dimensions="day", sort="day",
                                   metrics="views,estimatedMinutesWatched") if r.get("day")]
        ranked = optional("Top videos", dimensions="video", sort="-views", maxResults=200)
        videos = [dict(id=r["video"], title=r["video"], duration=None, **_metrics(r))
                  for r in ranked if r.get("video")]
        details = {}
        for i in range(0, len(videos), 50):
            self._current(grant)
            try:
                params = {"part": "snippet,contentDetails", "id": ",".join(v["id"] for v in videos[i:i + 50])}
                reply = _read(grant, DATA + "videos", params, stop)
                details.update({v["id"]: v for v in (reply.get("items") or []) if v.get("id")})
            except PublishError as exc:
                _check(stop)
                self._current(grant)
                warnings.append(f"Some video titles and lengths are unavailable. {exc}")
                break
        for video in videos:
            detail = details.get(video["id"], {})
            video["title"] = (detail.get("snippet") or {}).get("title") or video["id"]
            video["duration"] = _duration((detail.get("contentDetails") or {}).get("duration"))
        searches = optional("Search terms", dimensions="insightTrafficSourceDetail",
                            filters="insightTrafficSourceType==YT_SEARCH", maxResults=25,
                            sort="-views", metrics="views,estimatedMinutesWatched")
        terms = [dict(term=r["insightTrafficSourceDetail"], views=_count(r.get("views")),
                      minutes=_count(r.get("estimatedMinutesWatched")))
                 for r in searches if r.get("insightTrafficSourceDetail")]
        _check(stop)
        self._current(grant)
        return dict(totals=totals, videos=videos, daily=daily, terms=terms, warnings=warnings, **period)
