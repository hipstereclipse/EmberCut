"""Offline connection, reporting and uploader integration tests. No network traffic."""
# First: keeps tests out of the user's data, settings and temp folders.
if __package__:
    from . import user_sandbox
else:
    import user_sandbox
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

if __package__:
    from . import channel as c, publish as p
else:
    import channel as c, publish as p


def reply(data, status=200, **headers):
    result = MagicMock(status_code=status, headers=headers)
    result.json.return_value = data
    return result


def table(columns, *rows):
    return reply(dict(columnHeaders=[{"name": name} for name in columns.split(",")], rows=rows))


def error(reason, status=403):
    return reply({"error": {"errors": [{"reason": reason}], "message": "secret"}}, status)


class ChannelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = Path(folder.name) / "desktop.json"
        self.config.write_text(json.dumps({"installed": {
            "client_id": "fake.apps.googleusercontent.com", "client_secret": "secret",
            "token_uri": "https://example.com"}}))
        self.ch = c.Channel(str(self.config))
        self.stop = threading.Event()
        self.get = self.enterContext(patch.object(c.requests, "get"))
        self.post = self.enterContext(patch.object(c.requests, "post"))
        self.browser = self.enterContext(patch.object(c, "browser_code", return_value={"code": "fake"}))
        self.identity = {"id": "UC123", "snippet": {"title": "Quiet Lake"},
                         "statistics": {"subscriberCount": "520", "viewCount": "4012", "videoCount": "34"}}
        self.get.return_value = reply({"items": [self.identity]})
        self.post.return_value = reply({"access_token": "fake-token", "refresh_token": "refresh",
                                       "scope": " ".join(c.SCOPES)})

    def connect(self):
        return self.ch.connect(MagicMock(), self.stop)

    def test_connect_and_disconnect(self):
        self.assertEqual(self.connect(), {"id": "UC123", "title": "Quiet Lake",
                                          "views": 4012, "videos": 34, "subscribers": 520})
        self.assertCountEqual(self.browser.call_args.kwargs["scope"].split(), c.SCOPES)
        self.assertEqual(self.post.call_args.args[0], c.TOKEN)
        self.assertEqual(self.get.call_args.args[0], c.DATA + "channels")
        self.assertEqual(self.get.call_args.kwargs["params"]["mine"], "true")
        self.assertFalse(self.get.call_args.kwargs["allow_redirects"])
        self.ch.info["id"] = "alien"
        self.assertEqual(self.ch.info["id"], "UC123")
        self.assertTrue(self.ch.can_upload)
        with self.assertRaises(c.PublishError):
            self.ch.upload_authorizer("alien")
        auth = self.ch.upload_authorizer("UC123")
        self.ch.disconnect()
        self.assertEqual(self.ch.info, {})
        self.assertFalse(self.ch.can_upload)
        with self.assertRaises(c.PublishError):
            auth(self.stop)
        with self.assertRaises(c.PublishError):
            self.ch.data("videos", {}, self.stop)
        self.connect()
        with self.assertRaises(c.PublishError):
            auth(self.stop)  # even reconnecting to the same account needs a fresh confirmation

    def test_declined_permissions_and_private_metrics(self):
        self.post.return_value = reply({"access_token": "fake", "scope": c.READ})
        self.identity["statistics"]["hiddenSubscriberCount"] = True
        self.assertIsNone(self.connect()["subscribers"])
        self.assertFalse(self.ch.can_upload)
        with self.assertRaisesRegex(c.PublishError, "Analytics"):
            self.ch.report(28, self.stop)
        self.assertEqual(self.get.call_count, 1)
        self.ch.disconnect()
        self.post.return_value = reply({"access_token": "fake", "scope": c.SCOPE})
        with self.assertRaisesRegex(c.PublishError, "account access"):
            self.connect()
        self.assertFalse(self.ch.info)

    def test_missing_channel_and_cancelled_connection(self):
        self.get.return_value = reply({"items": []})
        with self.assertRaisesRegex(c.PublishError, "No channel"):
            self.connect()
        self.stop.set()
        with self.assertRaisesRegex(c.PublishError, "Cancelled"):
            self.connect()
        self.assertEqual(self.browser.call_count, 1)
        self.assertFalse(self.ch.info)

    def test_reports_use_independent_totals_and_join_titles_by_id(self):
        self.connect()
        self.get.side_effect = [
            table(c.METRICS, [1002, 590, 32, 9]),
            table("day,views,estimatedMinutesWatched", ["2026-01-05", 50, 30]),
            table("video," + c.METRICS, ["first", 441, 244, 31, 4], ["other", 15, 55, 114, 1]),
            reply({"items": [{"id": "other", "snippet": {"title": "Snow"},
                              "contentDetails": {"duration": "PT2H1M2S"}}]}),
            table("insightTrafficSourceDetail,estimatedMinutesWatched,views", ["snowy night", 18, 14])]
        result = self.ch.report(28, self.stop)
        d = date.fromisoformat
        self.assertEqual((d(result["endDate"]) - d(result["startDate"])).days, 27)
        self.assertEqual(result["totals"], dict(views=1002, minutes=590, average=32, subscribers=9))
        self.assertEqual(result["daily"], [dict(date="2026-01-05", minutes=30, views=50)])
        self.assertEqual(result["terms"], [dict(term="snowy night", views=14, minutes=18)])
        self.assertEqual(result["videos"][0]["title"], "first")
        self.assertIsNone(result["videos"][0]["duration"])
        self.assertEqual(result["videos"][1]["title"], "Snow")
        self.assertEqual(result["videos"][1]["duration"], 7262)
        self.assertEqual(result["warnings"], [])
        requests = self.get.call_args_list[1:]
        self.assertEqual(requests[0].kwargs["params"]["ids"], "channel==UC123")
        self.assertNotIn("dimensions", requests[0].kwargs["params"])
        self.assertEqual(requests[-1].kwargs["params"]["filters"], "insightTrafficSourceType==YT_SEARCH")
        self.assertEqual(requests[-1].kwargs["params"]["maxResults"], 25)
        self.assertEqual(requests[2].kwargs["params"]["sort"], "-views")
        self.assertEqual(requests[3].kwargs["params"]["id"], "first,other")

    def test_sparse_or_withheld_data(self):
        self.connect()
        empty = reply({"kind": "youtubeAnalytics#resultTable"})
        self.get.side_effect = [empty, empty, empty, error("forbidden")]
        result = self.ch.report(7, self.stop)
        self.assertIsNone(result["totals"]["views"])
        self.assertEqual(result["terms"], [])
        self.assertEqual(result["daily"], [])
        self.assertEqual(result["videos"], [])
        self.assertEqual(len(result["warnings"]), 2)
        self.get.side_effect = [error("accessNotConfigured")]
        with self.assertRaisesRegex(c.PublishError, "Enable YouTube Analytics API"):
            self.ch.report(28, self.stop)

    def test_video_metadata_uses_batches(self):
        self.connect()
        ids = [[str(i), i, 21, 2, 0] for i in range(53)]
        self.get.side_effect = [table(c.METRICS, [100, 50, 30, 0]), table("day"),
                                table("video," + c.METRICS, *ids), reply({"items": []}),
                                reply({"items": []}), table("insightTrafficSourceDetail")]
        result = self.ch.report(90, self.stop)
        self.assertEqual(len(result["videos"]), 53)
        self.assertEqual(self.get.call_args_list[-2].kwargs["params"]["id"], "50,51,52")

    def test_scope_and_endpoint_restrictions_and_safe_errors(self):
        self.connect()
        self.get.reset_mock()
        for name, params in [("videos/../other", {}), ("https://example.com/", {}),
                             ("search", {"access_token": "secret"})]:
            with self.assertRaises(c.PublishError):
                self.ch.data(name, params, self.stop)
        self.get.assert_not_called()
        self.get.side_effect = [error("quotaExceeded"), error("userRateLimitExceeded"),
                                error("blocked", 429), c.requests.Timeout("secret")]
        for reason in ("quota", "rate limit", "rate limit", "connection"):
            with self.assertRaisesRegex(c.PublishError, reason) as issue:
                self.ch.data("search", {"q": "castle"}, self.stop)
            self.assertNotIn("secret", str(issue.exception))

    def test_parallel_unauthorized_refreshes_once(self):
        self.connect()
        self.post.return_value = reply({"access_token": "new-token"})
        barrier = threading.Barrier(2)
        def read(url, **opts):
            self.assertEqual(url, c.DATA + "videos")
            if opts["headers"]["Authorization"] == "Bearer fake-token":
                barrier.wait(timeout=2)
                return error("expired", 401)
            self.assertEqual(opts["headers"]["Authorization"], "Bearer new-token")
            return reply({"items": []})
        self.get.side_effect = read
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.ch.data("videos", {}, self.stop), range(2)))
        self.assertEqual(results, [{"items": []}, {"items": []}])
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual(self.post.call_args.kwargs["data"]["refresh_token"], "refresh")

    def test_publisher_uses_confirmed_channel_without_another_sign_in(self):
        self.connect()
        path = self.config.with_name("local.mp4")
        path.write_bytes(b"movie")
        dialog = p.PublishDialog(None, str(path), "Winter", "", "", channel=self.ch)
        self.assertEqual(dialog.credentials.text(), "Quiet Lake")
        dialog.audience.setCurrentIndex(1)
        dialog.synthetic.setCurrentIndex(1)
        with patch.object(p.QMessageBox, "exec", return_value=0), patch.object(p, "UploadThread") as worker:
            dialog.review()
            worker.assert_not_called()
        job = p.UploadThread(None, path, "", dialog.details(), path.stat(), self.ch.upload_authorizer("UC123"))
        http = MagicMock()
        http.post.return_value = reply({}, Location="https://www.googleapis.com/fake")
        http.put.side_effect = [error("expired", 401), reply({"id": "video-id"}, 201)]
        self.post.return_value = reply({"access_token": "new-token"})
        with (patch.object(p.requests, "Session") as session,
              patch.object(p, "probe", return_value={"video": True, "image": False, "duration": 4}),
              patch.object(p, "browser_code") as sign_in):
            session.return_value.__enter__.return_value = http
            job.run()
            sign_in.assert_not_called()
        self.assertEqual(job.result[0], "video-id")
        self.assertEqual(http.post.call_args.kwargs["headers"]["Authorization"], "Bearer fake-token")
        self.assertEqual(http.put.call_args.kwargs["headers"]["Authorization"], "Bearer new-token")
        dialog.close()


if __name__ == "__main__":
    unittest.main()
