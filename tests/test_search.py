"""Offline tests for the DuckDuckGo helper in app.py.

requests is faked, so no network is used. The point of these is the query
encoding: the query used to be pasted into the URL, which broke on spaces and
truncated at a hash.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests

import app as backend


class FakeResponse:
    def __init__(self, payload=None, json_error=None):
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise self._json_error
        return self._payload


class SearchTests(unittest.TestCase):
    def call(self, payload=None, json_error=None, side_effect=None):
        fake = mock.Mock(side_effect=side_effect) if side_effect else mock.Mock(
            return_value=FakeResponse(payload, json_error)
        )
        with mock.patch.object(backend.requests, "get", fake):
            result = backend.web_search("what is a duck")
        return result, fake

    def test_the_query_travels_as_a_parameter(self):
        _, fake = self.call({"AbstractText": "A duck."})
        args, kwargs = fake.call_args
        self.assertEqual(args[0], "https://api.duckduckgo.com/")
        self.assertEqual(kwargs["params"], {"q": "what is a duck", "format": "json"})
        self.assertNotIn("what is a duck", args[0])

    def test_a_query_with_a_hash_or_ampersand_is_passed_through_whole(self):
        query = "cats & dogs #2"
        fake = mock.Mock(return_value=FakeResponse({"AbstractText": "x"}))
        with mock.patch.object(backend.requests, "get", fake):
            backend.web_search(query)
        self.assertEqual(fake.call_args[1]["params"]["q"], query)

    def test_the_abstract_is_returned(self):
        result, _ = self.call({"AbstractText": "A duck is a bird."})
        self.assertEqual(result, "A duck is a bird.")

    def test_related_topics_are_included_and_capped(self):
        payload = {"RelatedTopics": [{"Text": "one"}, {"Text": "two"}, {"Text": "three"}, {"Text": "four"}]}
        result, _ = self.call(payload)
        self.assertEqual(result.splitlines(), ["one", "two", "three"])

    def test_topics_without_text_are_skipped(self):
        payload = {"RelatedTopics": [{"Topics": []}, {"Text": "kept"}]}
        result, _ = self.call(payload)
        self.assertEqual(result, "kept")

    def test_nothing_useful_says_so(self):
        result, _ = self.call({})
        self.assertEqual(result, "No results found.")

    def test_a_request_error_is_reported(self):
        result, _ = self.call(side_effect=requests.RequestException("boom"))
        self.assertEqual(result, "Search failed.")

    def test_a_non_json_body_is_reported(self):
        result, _ = self.call(json_error=ValueError("no json"))
        self.assertEqual(result, "Search failed.")

    def test_a_timeout_is_used(self):
        _, fake = self.call({"AbstractText": "x"})
        self.assertEqual(fake.call_args[1]["timeout"], 10)


if __name__ == "__main__":
    unittest.main()
