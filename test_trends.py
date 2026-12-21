"""Public trend scan tests. All API responses are synthetic and local."""
# First: keeps tests out of the user's data, settings and temp folders.
if __package__:
    from . import user_sandbox
else:
    import user_sandbox
from datetime import datetime, timedelta, timezone
import json
import threading
import unittest
from unittest.mock import Mock, patch

if __package__:
    from . import trends
else:
    import trends


NOW = datetime(2026, 12, 19, 15, 30, 0, tzinfo=timezone.utc)


def details(ident, age=2, views=120, duration="PT12H"):
    published = (NOW - timedelta(days=age)).isoformat().replace("+00:00", "Z")
    return {
        "id": ident, "status": {"privacyStatus": "public"},
        "snippet": {
            "publishedAt": published, "title": f"Example {ident}", "channelTitle": "Mock channel",
            "liveBroadcastContent": "none",
        },
        "statistics": {"viewCount": str(views)},
        "contentDetails": {"duration": duration},
    }


class Channel:
    def __init__(self, ids_by_search, records):
        self.ids = iter(ids_by_search)
        self.records = records
        self.calls = []

    def data(self, resource, params, *, stop):
        self.calls.append((resource, params))
        if resource == "search":
            return {"items": [{"id": {"videoId": key}} for key in next(self.ids)],
                    "nextPageToken": "do-not-follow"}
        if resource != "videos":
            raise AssertionError("Unexpected API method")
        ids = params["id"].split(",")
        return {"items": [record for record in self.records if record.get("id") in ids]}


class DiscoverTests(unittest.TestCase):
    def setUp(self):
        clock = patch.object(trends, "_now", return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)
        self.stop = threading.Event()

    def scan(self, source, topics=("Rain",), days=14, region="us", **kwargs):
        return trends.discover(source, list(topics), days, region, self.stop, **kwargs)

    def test_periods_daily_means_and_percent(self):
        source = Channel(
            [["a", "b", "c"], ["d", "e", "f"]],
            [details("a", age=.25, views=10), details("b", age=2, views=40),
             details("c", age=7, views=210), details("d", age=8, views=80),
             details("e", age=10, views=100), details("f", age=14, views=140)])
        progress = []
        result = self.scan(source, progress=progress.append)
        row = result["topics"][0]
        self.assertEqual((row["topic"], row["count"], row["recent"], row["previous"]), ("Rain", 6, 3, 3))
        self.assertEqual((row["average"], row["prior_average"], row["change"]), (20, 10, 100))
        self.assertFalse(row["low_sample"])
        self.assertEqual(row["latest"], "2026-12-19")
        self.assertEqual(result["region"], "US")
        self.assertEqual(result["checked_at"], "2026-12-19T15:30:00Z")
        first = result["videos"][0]
        self.assertEqual((first["id"], first["period"], first["per_day"]), ("c", "recent", 30))
        self.assertEqual(result["videos"][-1]["period"], "previous")
        recent, prior = source.calls[0][1], source.calls[1][1]
        self.assertEqual(recent["publishedAfter"], prior["publishedBefore"])
        self.assertEqual(prior["publishedAfter"], result["start"])
        self.assertEqual(recent["publishedBefore"], result["checked_at"])
        self.assertEqual((recent["maxResults"], recent["order"], recent["type"]), (50, "relevance", "video"))
        self.assertEqual(recent["videoDuration"], "long")
        self.assertEqual(recent["regionCode"], "US")
        self.assertEqual(recent["q"], "Rain 12 hours")
        self.assertIn("liveStreamingDetails", source.calls[-1][1]["part"])
        self.assertTrue(progress == sorted(progress) and progress[0] == 0 and progress[-1] == 1)
        json.dumps(result, allow_nan=False)

    def test_accurate_duration_and_public_only(self):
        rows = [
            details("lower", duration="PT11H30M"), details("upper", duration="PT12H3M"),
            details("middle", duration="PT43199.75S"),
            details("under", duration="PT11H29M59.99S"), details("over", duration="PT12H3M0.1S"),
            details("other", duration="P1D"), details("short", duration="PT3M"),
            details("malformed", duration="11:59:59"), details("invalid", duration="PT"),
            details("empty", duration="P0D"), details("invalid_date", age=15),
            details("future", age=-1), details("badcount", views=-1), details("zero", views=0),
            details("fractional", views=123.5),
        ]
        for privacy in ["private", "unlisted"]:
            entry = details(privacy)
            entry["status"]["privacyStatus"] = privacy
            rows.append(entry)
        for state in ("upcoming", "live"):
            entry = details(state)
            entry["snippet"]["liveBroadcastContent"] = state
            rows.append(entry)
        for name, data in (("replay", {"liveStreamingDetails": {"actualEndTime": "2026-12-16T05:00:00Z"}}),
                           ("broadcast", {"liveStreamingDetails": {}}), ("unavailable", {"statistics": {}}),
                           ("invalid", {"snippet": {}}), ("broken", {"contentDetails": None})):
            rows.append({**details(name), **data})
        for name, zone in (("filtered", {"allowed": ["CA"]}), ("blocked", {"blocked": ["US"]}),
                           ("everywhere", {"allowed": []})):
            entry = details(name)
            entry["contentDetails"]["regionRestriction"] = zone
            rows.append(entry)
        result = self.scan(Channel([[v['id'] for v in rows] + ["removed"], []], rows))
        lengths = {v["id"]: v["duration"] for v in result["videos"]}
        self.assertEqual(lengths, {"lower": 41400, "upper": 43380, "middle": 43199.75, "zero": 43200})
        self.assertIsNone(result["topics"][0]["change"])

    def test_deduplication_across_topics_and_periods(self):
        source = Channel(
            [["a", "b", "b", "c"], ["b"], ["b"], []],
            [details("a"), details("b"), details("b"), details("c")])
        result = self.scan(source, topics=(" Rain ", "rain", "Wind"))
        self.assertEqual(result["search_calls"], 4)
        self.assertEqual(result["video_calls"], 1)
        self.assertEqual(result["candidates"], 3)
        self.assertEqual([r["count"] for r in result["topics"]], [3, 1])
        self.assertEqual(len(result["videos"]), 3)
        match = next(v for v in result["videos"] if v["id"] == "b")
        self.assertEqual(match["topic"], "Wind")
        self.assertEqual(match["topics"], ["Wind", "Rain"])
        self.assertEqual(source.calls[-1][1]["id"], "a,b,c")

    def test_zero_previous_and_low_samples(self):
        source = Channel(
            [["a", "b", "c"], ["d", "e", "f"], ["viral"], [], [], []],
            [details("a"), details("b"), details("c"),
             details("d", age=8, views=0), details("e", age=9, views=0),
             details("f", age=10, views=0), details("viral", views=9999999)])
        result = self.scan(source, topics=("Rain", "Wind", "Dry"))
        a, b, c = result["topics"]
        self.assertEqual([a['topic'], b['topic'], c['topic']], ["Rain", "Wind", "Dry"])
        self.assertEqual(a["prior_average"], 0)
        self.assertIsNone(a["change"])
        self.assertTrue(b["low_sample"])
        self.assertIsNone(c["average"])
        self.assertEqual(c["latest"], "")

    def test_batches_capped_and_no_pagination(self):
        ids = [str(i) for i in range(500)]
        rows = [details(k, age=2 if int(k) % 100 < 50 else 10) for k in ids]
        source = Channel([ids[i:i+50] for i in range(0, 500, 50)], rows)
        result = self.scan(source, topics=trends.TOPICS[:5])
        self.assertEqual(result["search_calls"], 10)
        self.assertEqual(result["video_calls"], 10)
        self.assertEqual(len(result["videos"]), 500)
        for resource, params in source.calls:
            if resource == "videos":
                self.assertEqual(len(params["id"].split(',')), 50)
                self.assertNotIn("maxResults", params)

    def test_empty_result_no_detail_calls(self):
        source = Channel([[], []], [])
        result = self.scan(source, topics=("Rain 12h",), region="")
        params = source.calls[0][1]
        self.assertEqual(params["q"], "Rain 12h")
        self.assertNotIn("regionCode", params)
        self.assertEqual(result["video_calls"], 0)
        self.assertEqual(result["topics"][0]["count"], 0)
        self.assertEqual(result["videos"], [])

    def test_custom_utc_duration(self):
        item = details("matched", duration="P0DT8H")
        item["snippet"]["publishedAt"] = "2026-12-17T01:15:00+05:00"
        source = Channel([["matched", "other"], []], [item, details("other")])
        result = self.scan(source, days=15, min_hours=7.75, max_hours=8.25)
        self.assertEqual(result["midpoint"], "2026-12-12T03:30:00Z")
        self.assertEqual(result["videos"][0]["date"], "2026-12-16")
        self.assertEqual(source.calls[0][1]["q"], "Rain 8 hours")
        self.assertEqual(len(result["videos"]), 1)

    def test_invalid_input_does_not_consume_quota(self):
        channel = Mock()
        for bad in (dict(topics=[]), dict(topics=trends.TOPICS[:6]), dict(min_hours=13),
                    dict(max_hours=float("inf")), dict(region="USA"), dict(days=0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.scan(channel, **bad)
        channel.data.assert_not_called()

    def test_daily_quota_no_retry_and_bad_payload(self):
        source = Mock()
        source.data.return_value = {"error": {"code": 403, "errors": [{"reason": "quotaExceeded"}]}}
        with self.assertRaisesRegex(trends.ScanError, "quota"):
            self.scan(source)
        self.assertEqual(source.data.call_count, 1)
        source.data.return_value = {}
        with self.assertRaisesRegex(trends.ScanError, "incomplete"):
            self.scan(source)

    def test_transient_retry_and_cancel(self):
        client = Mock()
        client.data.side_effect = [RuntimeError("rate limit"), {"items": []}, {"items": []}]
        with patch.object(self.stop, 'wait', return_value=False) as wait:
            result = self.scan(client)
            self.assertEqual(result["retries"], 1)
            self.assertEqual(result["search_calls"], 3)
            wait.assert_called_once_with(1)
        client.data.side_effect = RuntimeError("HTTP 429")
        with patch.object(self.stop, 'wait', return_value=False) as wait:
            with self.assertRaisesRegex(trends.ScanError, "rate limiting"):
                self.scan(client)
            self.assertEqual(wait.call_count, 2)
        with patch.object(self.stop, 'wait', return_value=True):
            with self.assertRaises(trends.Cancelled):
                self.scan(client)

    def test_interrupted_scan_never_returns_partial_ranking(self):
        source = Channel([["a"], []], [details("a")])
        with self.assertRaises(trends.Cancelled):
            self.scan(source, progress=lambda p: self.stop.set() if p else None)
        self.assertEqual(len(source.calls), 1)
        with self.assertRaises(trends.Cancelled):
            self.scan(source)
        self.assertEqual(len(source.calls), 1)


if __name__ == "__main__":
    unittest.main()

