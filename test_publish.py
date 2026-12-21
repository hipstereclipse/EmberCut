"""Offline assertions for the publisher. No real API, files, browser or network required."""
# First: keeps tests out of the user's data, settings and temp folders.
if __package__:
    from . import user_sandbox
else:
    import user_sandbox
import base64
import hashlib
import io
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlencode, urlsplit

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

if __package__:
    from . import publish as p
else:
    import publish as p


def response(code, body=None, **headers):
    result = MagicMock(status_code=code, headers=headers)
    result.json.return_value = body or {}
    return result


class PublishTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.path = Path(space.name) / "snow.mp4"
        self.path.write_bytes(b"1234567890")
        self.config = self.path.with_name("client.json")
        self.client = {"client_id": "sample.apps.googleusercontent.com", "client_secret": "sentinel"}
        self.config.write_text(json.dumps({"installed": self.client, "token_uri": "https://example.com/"}))
        self.metadata = p.metadata_for("A winter evening", "With snow", "winter, hearth, winter",
                                       "1", "private", False, True)
        self.stop = threading.Event()
        self.report = MagicMock()
        self.http = MagicMock()
        self.upload = p.Upload(self.http, self.client, self.stop, self.report)
        self.start = response(200, Location="https://www.googleapis.com/upload/mock")
        self.token = response(200, {"access_token": "t1", "refresh_token": "r", "scope": p.SCOPE})
        self.done = response(201, {"id": "demo_id-1", "status": {"privacyStatus": "private"}})

    def test_metadata(self):
        self.assertEqual(self.metadata["snippet"]["tags"], ["winter", "hearth"])
        self.assertEqual(self.metadata["status"], {
            "privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True})
        self.assertIn("Film & Animation", p.text_metadata(self.metadata))
        for title, desc, tags in [(" ", "", ""), ("x" * 101, "", ""), ("abc", ">", ""),
                                  ("abc", "x" * 5001, ""), ("abc", "", "x" * 101),
                                  ("abc", "", ",".join(str(x) + " z" * 49 for x in range(5)))]:
            with self.assertRaises(p.PublishError):
                p.metadata_for(title, desc, tags, "1", "private", False, True)

    def test_dialog_manual_save_and_cancel(self):
        ui = p.PublishDialog(None, str(self.path), "Winter", "Snow", "seasonal")
        self.assertEqual(ui.details()["status"], {"privacyStatus": "private"})
        ui.credentials.setText(str(self.config))
        ui.audience.setCurrentIndex(1)
        ui.synthetic.setCurrentIndex(1)
        self.assertIs(ui.details()["status"]["selfDeclaredMadeForKids"], False)
        for ext in (".json", ".txt"):
            output = self.path.with_suffix(ext)
            with patch.object(p.QFileDialog, "getSaveFileName", return_value=(str(output), "")):
                ui.save_details()
            text = output.read_text()
            self.assertIn("Winter", text)
            self.assertNotIn("sentinel", text)
            self.assertNotIn(str(self.config), text)
            if ext == ".json":
                self.assertEqual(json.loads(text), ui.details())
        with patch.object(p.QMessageBox, "exec", return_value=0), patch.object(p, "UploadThread") as worker:
            ui.review()
            worker.assert_not_called()
        ui.close()

    def test_credential_format(self):
        self.assertEqual(self.client, p.client_config(self.config))
        self.config.write_text(json.dumps({"web": self.client}))
        with self.assertRaises(p.PublishError):
            p.client_config(self.config)

    def test_loopback_state_and_pkce(self):
        launch = MagicMock()
        callbacks = []
        with patch.object(p, "ThreadingHTTPServer") as server_type:
            server = server_type.return_value.__enter__.return_value
            server.server_port = 14444
            def receive():
                auth = urlsplit(launch.call_args.args[0])
                params = parse_qs(auth.query)
                self.assertEqual(auth.hostname, "accounts.google.com")
                self.assertEqual(params["scope"], [p.SCOPE])
                self.assertEqual(params["redirect_uri"], ["http://127.0.0.1:14444/"])
                self.assertEqual(params["code_challenge_method"], ["S256"])
                handler = server_type.call_args.args[1]
                state = "forged" if not callbacks else params["state"][0]
                request = MagicMock(path="/?" + urlencode({"state": state, "code": "ok"}),
                                    headers={"Host": "127.0.0.1:14444"}, wfile=io.BytesIO())
                handler.do_GET(request)
                callbacks.append(request)
                if len(callbacks) > 2:
                    self.fail("Valid callback was ignored")
            server.handle_request.side_effect = receive
            grant = p.browser_code(self.client["client_id"], self.stop, launch)
            self.assertEqual(server_type.call_args.args[0], ("127.0.0.1", 0))
        callbacks[0].send_error.assert_called_once()
        callbacks[1].send_response.assert_called_once_with(200)
        self.assertEqual(grant["code"], "ok")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(grant["code_verifier"].encode()).digest())
        self.assertEqual(parse_qs(urlsplit(launch.call_args.args[0]).query)["code_challenge"],
                         [challenge.decode().rstrip("=")])

    def run_upload(self):
        with self.path.open("rb") as source, patch.object(p, "CHUNK", 4), patch.object(self.stop, "wait"):
            self.upload.exchange({"code": "mock"})
            return self.upload.send(source, "video/mp4", self.metadata)

    def test_partial_transfer_probes_before_resuming(self):
        self.http.post.side_effect = [self.token, self.start]
        self.http.put.side_effect = [
            response(308, Range="bytes=0-3"), p.requests.Timeout(),
            response(308, Range="bytes=0-5"), self.done]
        self.assertEqual(self.run_upload(), ("demo_id-1", "private"))
        sent = self.http.put.call_args_list
        self.assertEqual([r.kwargs["data"] for r in sent], [b"1234", b"5678", b"", b"7890"])
        self.assertEqual([r.kwargs["headers"]["Content-Range"] for r in sent],
                         ["bytes 0-3/10", "bytes 4-7/10", "bytes */10", "bytes 6-9/10"])
        self.assertTrue(all(r.kwargs["allow_redirects"] is False for r in sent))
        self.assertEqual(self.http.post.call_args.kwargs["json"], self.metadata)
        self.assertEqual(self.http.post.call_args.kwargs["params"]["notifySubscribers"], "false")

    def test_expired_token_and_completed_final_probe(self):
        self.http.post.side_effect = [self.token, self.start, response(200, {"access_token": "t2"})]
        self.http.put.side_effect = [response(401), response(308), response(308, Range="bytes=0-3"),
                                     response(308, Range="bytes=0-7"), response(503), self.done]
        self.assertEqual(self.run_upload(), ("demo_id-1", "private"))
        self.assertEqual(self.http.post.call_args.kwargs["data"]["refresh_token"], "r")
        self.assertEqual(self.http.put.call_args.kwargs["headers"]["Authorization"], "Bearer t2")
        self.assertEqual(self.http.put.call_args.kwargs["data"], b"")

    def test_cancel_and_untrusted_session(self):
        self.http.post.side_effect = [self.token, response(200, Location="https://example.com/steal")]
        with self.assertRaises(p.PublishError):
            self.run_upload()
        self.http.put.assert_not_called()
        self.stop.set()
        self.http.reset_mock()
        with self.assertRaises(p.PublishError):
            self.run_upload()
        self.http.post.assert_not_called()

    def test_stop_after_first_chunk(self):
        self.http.post.side_effect = [self.token, self.start]
        def stop(*args, **kwargs):
            self.stop.set()
            return response(308, Range="bytes=0-3")
        self.http.put.side_effect = stop
        with self.assertRaisesRegex(p.PublishError, "Stopped"):
            self.run_upload()
        self.assertEqual(self.http.put.call_count, 1)

    def test_file_changed_after_review(self):
        job = p.UploadThread(None, self.path, str(self.config), self.metadata, self.path.stat())
        other = self.path.with_suffix(".new")
        other.write_bytes(b"replacement")
        other.replace(self.path)
        with patch.object(p, "browser_code") as browser:
            job.run()
            browser.assert_not_called()
        self.assertIn("changed", job.error)

    def test_worker_blocks_long_videos_before_authorization(self):
        job = p.UploadThread(None, self.path, str(self.config), self.metadata, self.path.stat())
        media = {"video": True, "image": False, "duration": 43200.01}
        with patch.object(p, "probe", return_value=media), patch.object(p, "browser_code") as browser:
            job.run()
            browser.assert_not_called()
        self.assertIn("12 hours", job.error)

    def test_worker_simulated_success(self):
        job = p.UploadThread(None, self.path, str(self.config), self.metadata, self.path.stat())
        media = {"video": True, "image": False, "duration": 43200.0}
        self.http.post.side_effect = [self.token, self.start]
        self.http.put.return_value = self.done
        with (patch.object(p, "probe", return_value=media),
              patch.object(p, "browser_code", return_value={"code": "fake"}),
              patch.object(p.requests, "Session") as session):
            session.return_value.__enter__.return_value = self.http
            job.start()
            self.assertTrue(job.wait(3000))
        self.assertEqual(job.result, ("demo_id-1", "private"))
        self.assertFalse(job.error)


if __name__ == "__main__":
    unittest.main()
