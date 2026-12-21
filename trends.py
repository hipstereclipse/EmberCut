"""Compare recent groups of public long-form YouTube uploads by search term.

All requests go through the same authorized YouTube client as the channel UI.
The scan is read-only. It keeps no history, credentials or cached public data.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import math
import re
from statistics import fmean


# Search suggestions, never presented as observed trends.
TOPICS = [
    "Fireplace ambience", "Rain sounds for sleep", "Brown noise",
    "Ocean waves", "Medieval tavern ambience", "Thunderstorm sounds",
    "Black screen sleep sounds", "White noise", "Cozy cabin ambience",
    "Winter blizzard", "Forest sounds", "Night train ambience",
    "Christmas fireplace", "Relaxing piano music", "Space ambience",
    "Deep focus music", "Mountain stream", "Fan sounds",
    "Cat purring", "Birdsong", "Rain on a tent", "Snowy village ambience",
]

MIN_SAMPLE = 3
MAX_TOPICS = 5
BATCH = 50
METHODOLOGY = (
    "Each search term samples up to 50 relevant YouTube results in each half of the selected "
    "period. Only public uploads in the selected duration range qualify. Live broadcasts and "
    "their replays are excluded. Region filters availability. View counts are worldwide. "
    "Views per day divides each video's public lifetime views by its age in days, counting "
    "the first 24 hours as one day. Topics are sorted by the recent group's arithmetic mean, "
    "with groups of fewer than three recent videos listed last. Change compares the two "
    "groups' averages and requires three videos per half and a nonzero earlier average. "
    "A video can match several searches and appears once in the video list. "
    "This compares groups of uploads. It cannot measure individual view growth or search volume."
)

_DURATION = re.compile(
    r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?", re.ASCII)
_HOUR_TERM = re.compile(r"\b\d+(?:\.\d+)?[- ]?(?:h|hr|hrs|hour|hours)\b", re.IGNORECASE)


class ScanError(RuntimeError):
    """A public scan could not be completed."""


class Cancelled(ScanError):
    """The scan was stopped by the user."""


def _check(stop):
    if stop.is_set():
        raise Cancelled("Topic scan cancelled.")


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _timestamp(value):
    return value.isoformat().replace('+00:00', 'Z')


def _duration(value):
    """Parse the day/hour/minute/second subset returned by videos.list."""
    match = _DURATION.fullmatch(value) if isinstance(value, str) else None
    if not match or value.endswith('T') or not any(match.groups()):
        return None
    d, h, m, s = (float(part or 0) for part in match.groups())
    seconds = d * 86400 + h * 3600 + m * 60 + s
    if not math.isfinite(seconds):
        return None
    return int(seconds) if seconds.is_integer() else seconds


def _terms(topics):
    if isinstance(topics, str):
        raise ValueError("Provide a list of topics.")
    result, seen = [], set()
    for term in topics:
        if not isinstance(term, str):
            raise ValueError("Enter search terms as text.")
        text = " ".join(term.split())
        if text and text.casefold() not in seen:
            result.append(text)
            seen.add(text.casefold())
    if not 1 <= len(result) <= MAX_TOPICS:
        raise ValueError(f"Choose between one and {MAX_TOPICS} different topics.")
    return result


def _query(term, low, high):
    if _HOUR_TERM.search(term) or high - low > 2:
        return term
    hours = 12 if low <= 12 <= high else round((low + high) / 2, 1)
    return f"{term} {hours:g} hours"


def _items(payload):
    if isinstance(payload, dict):
        if "error" in payload:
            error = payload["error"]
            if isinstance(error, dict):
                reasons = [v.get("reason", "") for v in error.get("errors", []) if isinstance(v, dict)]
                raise ScanError(f"YouTube API error {error.get('code', '')} {' '.join(reasons)}".strip())
            raise ScanError("YouTube could not process the request.")
        items = payload.get("items")
        if isinstance(items, list):
            return items
        if "items" not in payload and payload.get("kind") in (
                "youtube#searchListResponse", "youtube#videoListResponse"):
            return []
    raise ScanError("YouTube returned an incomplete response. Please retry the scan.")


def _request(channel, resource, params, stop, calls):
    """Bound transient retries across the entire scan. Never retry a daily quota error."""
    attempt = 0
    while True:
        _check(stop)
        calls[resource] += 1
        try:
            payload = channel.data(resource, params, stop=stop)
            _check(stop)
            return _items(payload)
        except Exception as exc:
            _check(stop)
            reason = str(exc).casefold()
            if any(token in reason for token in ("quota", "daily limit", "dailylimit")):
                raise ScanError("YouTube quota reached. Check the project's quota in Google Cloud "
                                "or retry after the daily reset at midnight Pacific time.") from exc
            rate = any(token in reason for token in ("rate limit", "ratelimit", "429", "too many requests"))
            temporary = isinstance(exc, (ConnectionError, TimeoutError)) or any(
                token in reason for token in ("backenderror", "temporarily unavailable", "502", "503", "504"))
            if not (rate or temporary):
                raise
            if calls["retries"] >= 2:
                message = ("YouTube is rate limiting requests. Wait a few minutes before scanning again."
                           if rate else "YouTube is temporarily unavailable. Please retry later.")
                raise ScanError(message) from exc
            calls["retries"] += 1
            if stop.wait(2 ** attempt):
                raise Cancelled("Topic scan cancelled.") from exc
            attempt += 1


def _video(item, ranks, beginning, middle, now, low, high, region):
    try:
        snippet = item["snippet"]
        details = item["contentDetails"]
        duration = _duration(details.get("duration"))
        if (duration is None or duration <= 0 or not low <= duration <= high
                or "liveStreamingDetails" in item
                or snippet.get("liveBroadcastContent", "none") != "none"
                or item.get("status", {}).get("privacyStatus", "public") != "public"):
            return None
        if region:
            geo = details.get("regionRestriction", {})
            if (region in geo.get("blocked", [])
                    or ("allowed" in geo and region not in geo["allowed"])):
                return None
        published = datetime.fromisoformat(snippet["publishedAt"])
        if published.tzinfo is None:
            return None
        published = published.astimezone(timezone.utc)
        if not beginning <= published < now:
            return None
        raw = str(item["statistics"]["viewCount"])
        if not re.fullmatch(r"[0-9]{1,20}", raw):
            return None
        views = int(raw)
        title, name = snippet["title"], snippet["channelTitle"]
        if not isinstance(title, str) or not isinstance(name, str):
            return None
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
        # Private, removed and partially processed items can disappear between
        # the search and metadata calls. Missing counts do not represent zero.
        return None
    # A result can appear on both sides of the midpoint. Use the publication
    # time in videos.list to settle the boundary and select its search rank.
    period = "recent" if published >= middle else "previous"
    ranks = ranks.get(period, {})
    if not ranks:
        return None
    terms = sorted(ranks, key=lambda term: (ranks[term], term.casefold()))
    age = (now - published).total_seconds() / 86400
    return dict(id=item["id"], title=title, channel=name, topic=terms[0], topics=terms,
                duration=duration, date=published.date().isoformat(), views=views,
                period=period,
                per_day=views / max(1, age))


def _summary(term, rows):
    matched = [v for v in rows if term in v["topics"]]
    recent = [v["per_day"] for v in matched if v["period"] == "recent"]
    older = [v["per_day"] for v in matched if v["period"] == "previous"]
    avg = fmean(recent) if recent else None
    prior = fmean(older) if older else None
    change = None
    if min(len(recent), len(older)) >= MIN_SAMPLE and prior:
        change = (avg - prior) * 100 / prior
    return dict(topic=term, count=len(matched), recent=len(recent), previous=len(older),
                average=avg, prior_average=prior, change=change,
                low_sample=len(recent) < MIN_SAMPLE, prior_low_sample=len(older) < MIN_SAMPLE,
                latest=max((v["date"] for v in matched), default=""))


def discover(channel, topics: list[str], days: int, region: str, stop,
             progress=lambda fraction: None, *, min_hours=11.5, max_hours=12.05) -> dict:
    """Make two search calls per term plus one detail request per 50 unique IDs.

    The final rows are returned only once the comparison is complete. This
    avoids presenting a partial scan as an apparent drop in interest.
    """
    _check(stop)
    terms = _terms(topics)
    if not isinstance(days, int) or isinstance(days, bool) or days < 1:
        raise ValueError("Choose a positive number of days.")
    low, high = float(min_hours), float(max_hours)
    if not 0 <= low <= high or high <= 0 or not math.isfinite(high * 3600):
        raise ValueError("Choose a valid minimum and maximum duration.")
    region = (region or "").strip().upper()
    if region and not re.fullmatch("[A-Z]{2}", region):
        raise ValueError("Use a two-letter country code or leave the region empty.")
    now = _now()
    try:
        beginning = now - timedelta(days=days)
    except OverflowError as exc:
        raise ValueError("The selected date range is too large.") from exc
    middle = beginning + (now - beginning) / 2
    progress(0.)
    calls = Counter()
    candidates = {}
    completed = 0
    for term in terms:
        for period, since, until in (("recent", middle, now), ("previous", beginning, middle)):
            params = dict(part="snippet", type="video", order="relevance",
                          maxResults=BATCH, q=_query(term, low, high),
                          publishedAfter=_timestamp(since), publishedBefore=_timestamp(until),
                          fields="kind,items(id/videoId)")
            if low > 1/3:
                params["videoDuration"] = "long"
            if region:
                params["regionCode"] = region
            items = _request(channel, "search", params, stop, calls)
            for rank, result in enumerate(items[:BATCH]):
                ident = result.get("id") if isinstance(result, dict) else None
                key = ident.get("videoId") if isinstance(ident, dict) else None
                if isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_-]+", key):
                    by_term = candidates.setdefault(key, {}).setdefault(period, {})
                    by_term[term] = min(rank, by_term.get(term, rank))
            completed += 1
            progress(.6 * completed / (2 * len(terms)))

    unique, ids = {}, list(candidates)
    for pos in range(0, len(ids), BATCH):
        batch = ids[pos:pos+BATCH]
        params = dict(
            part="snippet,contentDetails,statistics,status,liveStreamingDetails",
            id=",".join(batch),
            fields=("kind,items(id,snippet(title,channelTitle,publishedAt,liveBroadcastContent),"
                    "contentDetails(duration,regionRestriction),statistics/viewCount,"
                    "status/privacyStatus,liveStreamingDetails)"))
        for item in _request(channel, "videos", params, stop, calls):
            key = item.get("id") if isinstance(item, dict) else None
            if key not in batch or key in unique:
                continue
            video = _video(item, candidates[key], beginning, middle, now, low * 3600,
                           high * 3600, region)
            if video is not None:
                unique[key] = video
        progress(.6 + .39 * (pos + len(batch)) / len(ids))
    _check(stop)
    videos = sorted(unique.values(), key=lambda v: (
        v["period"] != "recent", -v["per_day"], -v["views"], v["id"]))
    summaries = [_summary(term, videos) for term in terms]
    summaries.sort(key=lambda t: (t["low_sample"], not t["recent"], -(t["average"] or 0),
                                  -t["recent"], -t["count"], t["topic"].casefold()))
    progress(1.)
    return dict(topics=summaries, videos=videos, days=days, region=region,
                checked_at=_timestamp(now), start=_timestamp(beginning),
                midpoint=_timestamp(middle), search_calls=calls["search"],
                video_calls=calls["videos"], retries=calls["retries"], candidates=len(ids),
                min_hours=low, max_hours=high, methodology=METHODOLOGY)

