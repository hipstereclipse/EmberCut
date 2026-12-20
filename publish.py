"""Embercut's optional, session-only YouTube publisher."""
import base64
import hashlib
import json
import mimetypes
import os
import re
import secrets
import threading
import time
import urllib.parse as url
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from PySide6.QtCore import QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)
if __package__:
    from .engine import probe
    from .style import ACCENT, icon
else:
    from engine import probe
    from style import ACCENT, icon

SCOPE = "https://www.googleapis.com/auth/youtube.upload"
AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
INSERT = "https://youtube.googleapis.com/upload/youtube/v3/videos"
STUDIO = "https://studio.youtube.com/"
CHUNK = 8 * 1024 * 1024
TIMEOUT = (15, 60)
CATEGORIES = {
    "Film & Animation": "1", "Autos & Vehicles": "2", "Music": "10",
    "Pets & Animals": "15", "Sports": "17", "Travel & Events": "19",
    "Gaming": "20", "People & Blogs": "22", "Comedy": "23", "Entertainment": "24",
    "News & Politics": "25", "Howto & Style": "26", "Education": "27",
    "Science & Technology": "28", "Nonprofits & Activism": "29",
}
VIDEO_TYPES = ".mp4 .mov .mkv .webm .m4v .avi .mpg .mpeg .wmv .flv .3gp .mts .m2ts .mxf".split()
VIDEO_FILTER = "Videos (" + " ".join("*" + ext for ext in VIDEO_TYPES) + ")"


class PublishError(Exception):
    """An actionable message safe to show without revealing a private URL."""


def check_cancel(stop):
    if stop.is_set():
        raise PublishError("Stopped. If the last chunk was in flight, check Studio before retrying.")


def client_config(path):
    try:
        with open(path, encoding="utf-8-sig") as source:
            data = json.loads(source.read(64 * 1024))["installed"]
        client_id = data["client_id"]
        secret = data.get("client_secret", "")
        if (isinstance(client_id, str) and client_id.endswith(".apps.googleusercontent.com")
                and isinstance(secret, str)):
            return {"client_id": client_id, "client_secret": secret}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise PublishError("Choose a Google OAuth client JSON for a Desktop app. Web clients and API keys cannot sign in.")


def api_message(response):
    try:
        error = response.json()["error"]
        if isinstance(error, dict):
            reason = (error.get("errors") or [{}])[0].get("reason", "")
            message = error.get("message", "")
        else:
            reason, message = str(error), ""
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        reason, message = "", ""
    advice = {
        "accessNotConfigured": "Enable YouTube Data API v3 in your Google Cloud project.",
        "quotaExceeded": "This project has reached its YouTube quota. Try later or use Studio.",
        "uploadLimitExceeded": "This channel has reached its upload limit. Try again later.",
        "youtubeSignupRequired": "Create a YouTube channel for this account first.",
        "invalid_client": "Choose the current OAuth JSON for your Desktop app.",
        "invalid_grant": "Google sign-in expired. Sign in again and choose the intended channel.",
        "insufficientPermissions": "Sign in again and allow YouTube uploads.",
    }
    if reason in advice:
        return advice[reason]
    if response.status_code in (401, 403):
        return "Google refused the request. Check channel access, app test users and API permissions."
    if response.status_code in (404, 410):
        return "This upload session expired. Check Studio before starting over."
    detail = re.sub(r"https?://\S+", "", str(message or reason))[:220]
    return f"YouTube returned HTTP {response.status_code}. {detail or 'Review the video and try again.'}"


def browser_code(client_id, stop, launch, scope=SCOPE):
    """Use a single-use loopback redirect, random state and PKCE in the default browser."""
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    arrived = threading.Event()
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass  # The path contains a one-time authorization code.

        def do_GET(self):
            req = url.urlsplit(self.path)
            query = url.parse_qs(req.query)
            if (req.path != "/" or self.headers.get("Host") != host
                    or query.get("state") != [state] or arrived.is_set()
                    or not ("code" in query or "error" in query)):
                self.send_error(400, "Invalid or expired sign-in")
                return
            result["code"] = query.get("code", [""])[0] if "error" not in query else ""
            arrived.set()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(b"Return to Embercut to finish signing in. You can close this tab.")

    with ThreadingHTTPServer(("127.0.0.1", 0), Callback) as server:
        server.timeout = 0.2
        host = f"127.0.0.1:{server.server_port}"
        redirect = f"http://{host}/"
        auth_url = AUTHORIZE + "?" + url.urlencode({
            "client_id": client_id, "response_type": "code", "redirect_uri": redirect,
            "scope": scope, "access_type": "offline", "prompt": "select_account consent",
            "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        })
        check_cancel(stop)
        launch(auth_url)
        end = time.monotonic() + 300
        while not arrived.is_set():
            check_cancel(stop)
            if time.monotonic() > end:
                raise PublishError("Sign-in timed out. Start again and finish in your browser within five minutes.")
            server.handle_request()
    if not result["code"]:
        raise PublishError("Sign-in declined. Check your Google app’s test users or upload in Studio.")
    return {"code": result["code"], "redirect_uri": redirect, "code_verifier": verifier,
            "grant_type": "authorization_code"}


class Upload:
    """One in-memory session. Never persist or log tokens or resumable URLs."""

    def __init__(self, http, client, stop, report, authorize=None):
        self.http, self.client, self.stop, self.report = http, client, stop, report
        self.authorize = authorize
        self.refresh = self.token = ""
        self.expires = 0

    def exchange(self, grant):
        check_cancel(self.stop)
        response = self.http.post(TOKEN, data={**self.client, **grant}, timeout=TIMEOUT, allow_redirects=False)
        if response.status_code != 200:
            raise PublishError(api_message(response))
        data = response.json()
        if SCOPE not in data.get("scope", SCOPE).split():
            raise PublishError("Allow YouTube uploads on Google's consent screen.")
        self.token = data["access_token"]
        self.expires = time.monotonic() + int(data.get("expires_in", 3600)) - 120
        self.refresh = data.get("refresh_token", self.refresh)

    def authorization(self, force=False):
        check_cancel(self.stop)
        if self.authorize:
            return self.authorize(self.stop, force)
        if force or time.monotonic() >= self.expires:
            if not self.refresh:
                raise PublishError("Sign-in expired. Check Studio before starting a new upload.")
            self.exchange({"grant_type": "refresh_token", "refresh_token": self.refresh})
        return {"Authorization": "Bearer " + self.token}

    def send(self, source, mime, metadata):
        initial = os.fstat(source.fileno())
        total = initial.st_size
        self.report("Starting YouTube upload…", 0)
        response = self.http.post(
            INSERT, params={"part": "snippet,status", "uploadType": "resumable",
                            "notifySubscribers": "false"},
            headers={**self.authorization(), "X-Upload-Content-Length": str(total),
                     "X-Upload-Content-Type": mime},
            json=metadata, timeout=TIMEOUT, allow_redirects=False)
        if response.status_code not in (200, 201):
            raise PublishError(api_message(response))
        endpoint = response.headers.get("Location", "")
        target = url.urlsplit(endpoint)
        if (target.scheme != "https"
                or not re.fullmatch(r"[a-z0-9.-]+\.googleapis\.com", target.netloc)):
            raise PublishError("YouTube returned an invalid upload location. Try again later.")

        offset = retries = 0
        probe = renewed = refresh_now = False
        while True:
            headers = self.authorization(refresh_now)
            refresh_now = False
            if os.fstat(source.fileno()).st_mtime_ns != initial.st_mtime_ns:
                raise PublishError("The file changed during upload. Wait for the export to finish first.")
            if probe:
                chunk = b""
                span = "*"
            else:
                source.seek(offset)
                chunk = source.read(CHUNK)
                if not chunk:
                    raise PublishError("The file ended unexpectedly. Check the export and YouTube Studio.")
                span = f"{offset}-{offset + len(chunk) - 1}"
            headers.update({"Content-Range": f"bytes {span}/{total}", "Content-Type": mime})
            check_cancel(self.stop)
            try:
                r = self.http.put(endpoint, data=chunk, headers=headers,
                                  timeout=TIMEOUT, allow_redirects=False)
            except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError):
                r = None
            if r is not None and r.status_code in (200, 201):
                result = r.json()
                video_id = result.get("id", "")
                if not re.fullmatch(r"[a-zA-Z0-9_-]+", video_id):
                    raise PublishError("Upload received. Check Studio for processing status before retrying.")
                return video_id, result.get("status", {}).get("privacyStatus", "")
            if r is not None and r.status_code == 401 and not renewed:
                refresh_now = renewed = probe = True
                continue
            if r is not None and r.status_code == 308:
                match = re.fullmatch(r"bytes=0-(\d+)", r.headers.get("Range", ""))
                start = int(match[1]) + 1 if match else 0
                if start < offset or start > total:
                    raise PublishError("YouTube reported unexpected progress. Check Studio before trying again.")
                if start > offset:
                    offset, retries, renewed = start, 0, False
                    self.report(f"Uploading   {offset / total:.1%}   ·   {offset / 1e6:.1f} / {total / 1e6:.1f} MB",
                                int(offset * 1000 / total))
                    probe = offset == total
                    continue
                if probe and offset < total:
                    probe = False
                    continue
            elif r is not None and r.status_code not in (408, 429) and r.status_code < 500:
                raise PublishError(api_message(r))
            retries += 1
            if retries > 6:
                raise PublishError("Upload interrupted. Check your connection and Studio before retrying.")
            delay = r.headers.get("Retry-After", "") if r is not None else ""
            seconds = min(int(delay), 120) if delay.isdigit() else 2 ** (retries - 1)
            self.report(f"Checking YouTube progress in {seconds}s   ·   Retry {retries}/6", int(offset * 1000 / total))
            self.stop.wait(seconds)
            probe = True


class UploadThread(QThread):
    status = Signal(str, int)
    launch_browser = Signal(str)

    def __init__(self, parent, path, config, metadata, reviewed, authorize=None):
        super().__init__(parent)
        self.path, self.config, self.metadata = path, config, metadata
        self.reviewed = reviewed
        self.authorize = authorize
        self.stop = threading.Event()
        self.result, self.error = None, ""

    def run(self):
        try:
            client = None if self.authorize else client_config(self.config)
            mime = mimetypes.guess_type(str(self.path))[0] or "application/octet-stream"
            if not mime.startswith("video/"):
                mime = "application/octet-stream"
            with self.path.open("rb") as source, requests.Session() as http:
                initial = os.fstat(source.fileno())
                if not os.path.samestat(initial, self.reviewed) or initial.st_mtime_ns != self.reviewed.st_mtime_ns:
                    raise PublishError("The selected video changed. Review the final export again.")
                self.status.emit("Checking the exported video…", -1)
                try:
                    info = probe(str(self.path))
                except (ValueError, RuntimeError) as exc:
                    raise PublishError(str(exc)) from exc
                if not info["video"] or info["image"]:
                    raise PublishError("Choose an exported video with a moving picture track.")
                if info["duration"] > 43200:
                    raise PublishError("YouTube limits videos to 12 hours. Shorten the export before uploading.")
                check_cancel(self.stop)
                upload = Upload(http, client, self.stop, self.status.emit, self.authorize)
                if not self.authorize:
                    self.status.emit("Choose the YouTube channel in your browser…", -1)
                    grant = browser_code(client["client_id"], self.stop, self.launch_browser.emit)
                    self.status.emit("Signing in to Google…", -1)
                    upload.exchange(grant)
                if os.fstat(source.fileno()).st_mtime_ns != initial.st_mtime_ns:
                    raise PublishError("The video changed during sign-in. Review the final export again.")
                self.result = upload.send(source, mime, self.metadata)
        except PublishError as exc:
            self.error = str(exc)
        except requests.RequestException:
            self.error = "Could not reach Google. Check your connection and Studio before trying again."
        except OSError:
            self.error = "Could not read the video or start local sign-in. Check file and network permissions."
        except Exception:
            self.error = "Unexpected response. Check Studio before trying again."


def metadata_for(title, description, tags, category, privacy, audience, synthetic):
    title = title.strip()
    if not 1 <= len(title) <= 100 or any(c in title for c in "<>"):
        raise PublishError("Enter a title of 1–100 characters without < or >.")
    if len(description) > 5000 or any(c in description for c in "<>"):
        raise PublishError("Keep the description within 5,000 characters and remove < or >.")
    values = list(dict.fromkeys(s.strip() for s in tags.split(",") if s.strip()))
    if (len(",".join(values)) + 2 * sum(" " in s for s in values) > 500
            or any(len(s) > 100 for s in values)):
        raise PublishError("Keep tags within 500 characters in total and 100 per tag. Spaces add two quotes.")
    snippet = {"title": title, "description": description, "categoryId": category}
    if values:
        snippet["tags"] = values
    status = {"privacyStatus": privacy}
    if audience is not None:
        status["selfDeclaredMadeForKids"] = audience
    if synthetic is not None:
        status["containsSyntheticMedia"] = synthetic
    return {"snippet": snippet, "status": status}


def text_metadata(data):
    snippet, status = data["snippet"], data["status"]
    category = next(k for k, v in CATEGORIES.items() if v == snippet["categoryId"])
    options = {True: "Yes", False: "No", None: "Choose in Studio"}
    return "\n".join([
        snippet["title"], "", snippet["description"], "",
        "Tags — " + ", ".join(snippet.get("tags", [])), "Category — " + category,
        "Visibility — " + status["privacyStatus"].title(),
        "Made for kids — " + options[status.get("selfDeclaredMadeForKids")],
        "Realistic AI content — " + options[status.get("containsSyntheticMedia")], "",
    ])


def muted(text):
    label = QLabel(text)
    label.setObjectName("muted")
    label.setWordWrap(True)
    label.setOpenExternalLinks(True)
    return label


def link(url_, title):
    return f'<a href="{url_}" style="color:{ACCENT}">{title}</a>'


def combo(options):
    box = QComboBox()
    for name, value in options.items():
        box.addItem(name, value)
    return box


class PublishDialog(QDialog):
    def __init__(self, parent, video_path: str, title: str, description: str, tags: str, channel=None,
                 project=None):
        super().__init__(parent)
        self.worker = None
        self.channel = channel if channel and channel.can_upload else None
        self.account = self.channel.info if self.channel else {}
        self.setWindowTitle("Publish to YouTube  •  Embercut")
        bounds = self.screen().availableGeometry()
        self.resize(min(940, bounds.width() - 50), min(690, bounds.height() - 70))
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)
        heading = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(icon("publish", ACCENT, 25).pixmap(25, 25))
        heading.addWidget(mark)
        headline = QLabel("Publish to YouTube")
        headline.setObjectName("head")
        heading.addWidget(headline)
        heading.addStretch()
        save = QPushButton("Save details…")
        save.setIcon(icon("save"))
        save.clicked.connect(self.save_details)
        studio = QPushButton("Open Studio ↗")
        studio.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(STUDIO)))
        heading.addWidget(save)
        heading.addWidget(studio)
        root.addLayout(heading)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        fields = QWidget()
        fields.setMinimumWidth(640)
        content = QHBoxLayout(fields)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(16)
        self.scroll.setWidget(fields)
        root.addWidget(self.scroll, 1)
        left, right = QVBoxLayout(), QVBoxLayout()
        for layout, weight in ((left, 6), (right, 5)):
            panel = QFrame()
            panel.setObjectName("publishPanel")
            panel.setStyleSheet("QFrame#publishPanel {background:#17191d; border:1px solid #2c2e32; border-radius:10px;}")
            layout.setContentsMargins(16, 15, 16, 15)
            layout.setSpacing(9)
            panel.setLayout(layout)
            content.addWidget(panel, weight)

        def file_row(layout, field, caption, select):
            row = QHBoxLayout()
            row.addWidget(field, 1)
            button = QPushButton(caption)
            button.clicked.connect(select)
            row.addWidget(button)
            layout.addLayout(row)

        self.video = QLineEdit(video_path or "")
        self.video.setPlaceholderText("Choose your exported video")
        self.video.setToolTip(video_path or "")
        self.video.textChanged.connect(self.video.setToolTip)
        left.addWidget(QLabel("Video file"))
        file_row(left, self.video, "Browse…", self.pick_video)
        self.title = QLineEdit(title or "")
        self.description = QPlainTextEdit(description or "")
        self.description.setMinimumHeight(110)
        self.description.setPlaceholderText("Tell viewers what to expect")
        self.description.setTabChangesFocus(True)
        for label, field, limit in (("Title", self.title, 100), ("Description", self.description, 5000)):
            row = QHBoxLayout()
            count = muted("")
            row.addWidget(QLabel(label))
            row.addStretch()
            if field == self.description and project is not None:
                self.credits = QPushButton("Music credits…")
                self.credits.setIcon(icon("Music", "#c4b7d6"))
                self.credits.setToolTip("Copy or insert the current timeline's music credits")
                self.credits.clicked.connect(lambda: self.show_credits(project))
                row.addWidget(self.credits)
            row.addWidget(count)
            left.addLayout(row)
            if field == self.title:
                count.setText(f"{len(field.text())} / {limit}")
                field.textChanged.connect(lambda t, c=count: c.setText(f"{len(t)} / 100"))
            else:
                count.setText(f"{len(field.toPlainText())} / {limit}")
                field.textChanged.connect(lambda c=count: c.setText(f"{len(self.description.toPlainText())} / 5000"))
            left.addWidget(field, 1 if field == self.description else 0)
        self.tags = QLineEdit(tags or "")
        self.tags.setPlaceholderText("Separate keywords with commas")
        left.addWidget(QLabel("Tags"))
        left.addWidget(self.tags)
        left.addWidget(muted("For manual uploads, save the details and open Studio. Choose the video there and copy in the text."))

        self.category = combo(CATEGORIES)
        self.privacy = combo({"Private": "private", "Unlisted": "unlisted", "Public": "public"})
        self.audience = combo({"Choose audience…": None, "Not made for kids": False, "Made for kids": True})
        self.synthetic = combo({"Choose AI use…": None, "Yes": True, "No": False})
        choices = QFormLayout()
        choices.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        choices.setVerticalSpacing(10)
        for label, box in (("Visibility", self.privacy), ("Category", self.category),
                           ("Audience", self.audience), ("AI use", self.synthetic)):
            choices.addRow(label, box)
        right.addLayout(choices)
        privacy_note = muted("")

        def display_visibility():
            privacy_note.setText({
                "private": "Only you and people you invite can watch a private video.",
                "unlisted": "Anyone with the link can watch and share this video.",
                "public": "Anyone can find and watch this video once YouTube processes it.",
            }[self.privacy.currentData()])

        self.privacy.currentIndexChanged.connect(display_visibility)
        display_visibility()
        right.addWidget(privacy_note)
        right.addWidget(muted("Disclose realistic scenes created or changed with AI. " +
                              link("https://support.google.com/youtube/answer/14328491", "AI guidance")))
        right.addStretch()
        direct = QHBoxLayout()
        direct_title = QLabel("Direct upload")
        direct_title.setObjectName("title")
        direct.addWidget(direct_title)
        direct.addStretch()
        setup = QPushButton("Setup guide")
        setup.clicked.connect(self.setup_guide)
        direct.addWidget(setup)
        right.addLayout(direct)
        self.credentials = QLineEdit()
        self.credentials.setPlaceholderText("Desktop client JSON")
        self.credentials.setReadOnly(True)
        if self.account:
            self.credentials.setText(self.account["title"])
            self.credentials.setToolTip(self.account["id"])
            right.addWidget(self.credentials)
            right.addWidget(muted("Using the connected channel. Disconnect it to sign in with a different account."))
        else:
            file_row(right, self.credentials, "Choose…", self.pick_client)
            right.addWidget(muted(
                "Sign in through your browser. Embercut keeps tokens in memory during this upload only. " +
                link("https://console.cloud.google.com/auth/clients", "Google Cloud ↗")))
        right.addWidget(muted(
            "Your channel must be verified for videos over 15 minutes. " +
            link("https://support.google.com/youtube/answer/71673", "Upload limits")))
        right.addWidget(muted(link("https://www.youtube.com/t/terms", "YouTube terms") + "   ·   " +
                              link("https://policies.google.com/privacy", "Google privacy")))
        self.message = muted("No video is sent until you confirm the upload." if not channel or self.account
                             else "Upload access is unavailable. Select a desktop client JSON to sign in separately.")
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        root.addWidget(self.message)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.hide()
        root.addWidget(self.progress)
        bottom = QHBoxLayout()
        bottom.addStretch()
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.reject)
        self.upload_btn = QPushButton("Review upload…")
        self.upload_btn.setObjectName("accent")
        self.upload_btn.setIcon(icon("export", "#21130b"))
        self.upload_btn.clicked.connect(self.review)
        bottom.addWidget(self.close_btn)
        bottom.addWidget(self.upload_btn)
        root.addLayout(bottom)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)

    def setup_guide(self):
        guide = QMessageBox(self)
        guide.setWindowTitle("Set up direct uploads")
        guide.setTextFormat(Qt.TextFormat.RichText)
        guide.setText("<b>Use your own Google Cloud project</b>")
        guide.setInformativeText(
            "1. Create or select a project and enable " +
            link("https://console.cloud.google.com/apis/library/youtube.googleapis.com", "YouTube Data API v3") +
            ".<br><br>2. Configure the Google Auth Platform app, " +
            link("https://console.cloud.google.com/auth/audience", "audience and test users") +
            ". Add your channel’s Google account while testing.<br><br>3. Create a " +
            link("https://console.cloud.google.com/auth/clients", "Desktop app OAuth client") +
            ". Download its JSON file, keep it private and select it in Embercut.<br><br>"
            "You can also upload manually in YouTube Studio without setting up an API project.")
        guide.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        guide.exec()

    def pick_video(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Select an exported video", self.video.text(), VIDEO_FILTER)
        if filename:
            self.video.setText(filename)
            if not self.title.text():
                self.title.setText(Path(filename).stem)

    def pick_client(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a Google desktop client", "", "Google OAuth client (*.json)")
        if path:
            try:
                client_config(path)
            except PublishError as exc:
                self.message.setText(str(exc))
                return
            self.credentials.setText(path)
            self.credentials.setToolTip(path)
            self.message.setText("Ready to review. Choose your channel in the browser after confirming.")

    def show_credits(self, project):
        from credits_ui import MusicCreditsDialog
        from util import stock
        MusicCreditsDialog(self, project, stock(), description=self.description).exec()

    def details(self):
        return metadata_for(self.title.text(), self.description.toPlainText(), self.tags.text(),
                            self.category.currentData(), self.privacy.currentData(),
                            self.audience.currentData(), self.synthetic.currentData())

    def save_details(self):
        try:
            data = self.details()
            video = Path(self.video.text() or "video.mp4")
            path, _ = QFileDialog.getSaveFileName(self, "Save video details", str(video.with_suffix(".youtube.txt")),
                                                   "Plain text (*.txt);;JSON (*.json)")
            if not path:
                return
            output = Path(path)
            if output.suffix.lower() not in (".json", ".txt"):
                raise PublishError("Choose a .txt or .json filename for video details.")
            client_path = self.channel.config_path if self.account else self.credentials.text()
            if output.resolve() in (video.resolve(), Path(client_path).resolve()):
                raise PublishError("Choose a separate file for video details.")
            text = (json.dumps(data, ensure_ascii=False, indent=2) + "\n"
                    if output.suffix.lower() == ".json" else text_metadata(data))
            output.write_text(text, encoding="utf-8")
            self.message.setText(f"Saved details to {output.name}")
        except (PublishError, OSError, ValueError) as exc:
            self.message.setText(str(exc))

    def review(self):
        if self.worker:
            return
        try:
            data = self.details()
            video = Path(self.video.text()).expanduser()
            if not video.is_file() or video.suffix.lower() not in VIDEO_TYPES:
                raise PublishError("Choose your exported video file before uploading.")
            reviewed = video.stat()
            size = reviewed.st_size
            if not 0 < size <= 256 * 1024 ** 3:
                raise PublishError("Choose a non-empty export up to 256 GB.")
            if self.audience.currentData() is None or self.synthetic.currentData() is None:
                raise PublishError("Choose the audience and AI use before uploading.")
            config = self.credentials.text()
            authorize = self.channel.upload_authorizer(self.account["id"]) if self.account else None
            if not authorize:
                client_config(config)
        except (PublishError, OSError) as exc:
            self.message.setText(str(exc))
            return
        confirm = QMessageBox(self)
        confirm.setWindowTitle("Confirm YouTube upload")
        confirm.setTextFormat(Qt.TextFormat.PlainText)
        confirm.setText(f"Upload “{data['snippet']['title']}” as {self.privacy.currentText().lower()}?")
        destination = (f"Upload immediately to {self.account['title']} ({self.account['id']}). "
                       if self.account else "Choose the intended channel during sign-in. Upload starts after approval. ")
        confirm.setInformativeText(
            f"{video.name}  ·  {size / 1e6:.1f} MB\n{self.category.currentText()}  ·  "
            f"{self.audience.currentText()}  ·  AI use — {self.synthetic.currentText()}\n\n"
            f"{destination}Subscriber notifications are off. By proceeding, you agree to YouTube’s terms.")
        yes = confirm.addButton("Upload now" if self.account else "Sign in and upload", QMessageBox.ButtonRole.AcceptRole)
        cancel = confirm.addButton(QMessageBox.StandardButton.Cancel)
        confirm.setDefaultButton(cancel)
        confirm.exec()
        if confirm.clickedButton() != yes:
            return
        self.worker = UploadThread(self, video, config, data, reviewed, authorize)
        self.worker.status.connect(self.on_status)
        self.worker.launch_browser.connect(self.open_browser)
        self.worker.finished.connect(self.on_finished)
        self.scroll.setEnabled(False)
        self.upload_btn.setEnabled(False)
        self.close_btn.setText("Cancel upload")
        self.progress.show()
        self.on_status("Checking video…" if self.account else "Preparing browser…", -1)
        self.worker.start()

    def open_browser(self, address):
        if self.worker and not self.worker.stop.is_set() and not QDesktopServices.openUrl(QUrl(address)):
            self.worker.stop.set()
            self.worker.setProperty("browserFailed", True)

    def on_status(self, text, value):
        if self.worker and not self.worker.stop.is_set():
            self.message.setText(text)
            self.progress.setRange(0, 1000 if value >= 0 else 0)
            self.progress.setValue(max(0, value))

    def on_finished(self):
        job, self.worker = self.worker, None
        self.progress.hide()
        self.close_btn.setText("Close")
        self.close_btn.setEnabled(True)
        self.scroll.setEnabled(True)
        self.upload_btn.setEnabled(True)
        if job.result:
            video_id, privacy = job.result
            self.message.setText("Upload received. Check processing and visibility in YouTube Studio.")
            done = QMessageBox(self)
            done.setWindowTitle("Video uploaded")
            done.setText(f"YouTube received your video. Visibility — {privacy or 'check Studio'}.")
            done.setInformativeText("YouTube is processing the file. Review it in Studio before sharing.")
            show = done.addButton("View in Studio", QMessageBox.ButtonRole.ActionRole)
            done.addButton(QMessageBox.StandardButton.Close)
            done.exec()
            if done.clickedButton() == show:
                QDesktopServices.openUrl(QUrl(STUDIO + f"video/{video_id}/edit"))
            self.accept()
        else:
            self.message.setText("Could not open your browser. Check desktop settings."
                                 if job.property("browserFailed") else job.error)
        job.deleteLater()

    def reject(self):
        if self.worker:
            self.worker.stop.set()
            self.close_btn.setEnabled(False)
            self.message.setText("Stopping after the current request…")
        else:
            super().reject()

    def closeEvent(self, event):
        if self.worker:
            self.reject()
            event.ignore()
        else:
            super().closeEvent(event)
