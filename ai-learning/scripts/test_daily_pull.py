import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse

import daily_pull as pull


def page(tweet, cursor=""):
    return io.BytesIO(json.dumps({
        "status": "success", "data": {"tweets": [{"id": tweet, "text": "post"}]},
        "has_next_page": bool(cursor), "next_cursor": cursor,
    }).encode())


class TimelineTest(unittest.TestCase):
    @patch.dict(pull.os.environ, {"BLIPBIRD_API_KEY": " new ", "TWITTERAPI_KEY": "old"})
    def test_pagination_stops_at_known_post(self):
        with patch.object(pull, "api_key", side_effect=AssertionError):
            provider, key = pull.x_source()
        with patch.object(pull.urllib.request, "urlopen",
                          side_effect=[page("2", "a+b"), page("1", "more")]) as get:
            rows = pull.fetch_x("demo", {"1"}, key, provider)
        self.assertEqual(set(rows), {"1", "2"})
        self.assertEqual(get.call_count, 2)
        for call in get.call_args_list:
            req = call.args[0]
            self.assertEqual(req.host, "api.blipbird.com")
            self.assertEqual(req.get_header("X-api-key"), "new")
            self.assertNotIn("X-api-key", req.headers)
        self.assertEqual(parse_qs(urlparse(req.full_url).query)["cursor"], ["a+b"])

    @patch.dict(pull.os.environ, {"BLIPBIRD_API_KEY": " ", "TWITTERAPI_KEY": "old"})
    def test_retired_host_is_not_retried(self):
        provider, key = pull.x_source()
        error = HTTPError(pull.TWITTERAPI_URL, 410, "Gone", {}, None)
        with patch.object(pull.urllib.request, "urlopen", side_effect=error) as get:
            with self.assertRaises(HTTPError):
                pull.fetch_x("demo", set(), key, provider)
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0].host, "api.twitterapi.io")
        self.assertEqual(get.call_args.args[0].get_header("X-api-key"), "old")

    def test_repeated_cursor_does_not_consume_remaining_pages(self):
        with patch.object(pull.urllib.request, "urlopen",
                          side_effect=[page("2", "next"), page("1", "next")]):
            with self.assertRaisesRegex(RuntimeError, "repeated"):
                pull.fetch_x("demo", set(), "fake", "blipbird")
