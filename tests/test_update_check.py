import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from robodrop import update_check
from robodrop.update_check import (
    already_checked_today, fetch_latest, is_newer, mark_checked_today,
    parse_version,
)


class FakeSettings:
    def __init__(self):
        self.store = {}

    def value(self, key):
        return self.store.get(key)

    def setValue(self, key, value):
        self.store[key] = value


class VersionTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_version("v1.2.3"), (1, 2, 3))
        self.assertEqual(parse_version("1.0"), (1, 0))
        self.assertIsNone(parse_version("beta"))
        self.assertIsNone(parse_version(""))
        self.assertIsNone(parse_version("-1.0.0"))
        self.assertIsNone(parse_version("+1.2"))

    def test_is_newer(self):
        self.assertTrue(is_newer("1.0.1", "1.0.0"))
        self.assertTrue(is_newer("1.1.0", "1.0.0"))
        self.assertFalse(is_newer("1.0.0", "1.0.0"))
        self.assertFalse(is_newer("0.9.9", "1.0.0"))
        self.assertFalse(is_newer("junk", "1.0.0"))


class OnceADayTests(unittest.TestCase):
    def test_mark_and_check(self):
        settings = FakeSettings()
        self.assertFalse(already_checked_today(settings, "2026-12-13"))
        mark_checked_today(settings, "2026-12-13")
        self.assertTrue(already_checked_today(settings, "2026-12-13"))
        self.assertFalse(already_checked_today(settings, "2026-12-14"))


class FetchTests(unittest.TestCase):
    def test_failure_returns_none(self):
        with mock.patch.object(update_check.urllib.request, "urlopen",
                               side_effect=OSError("offline")):
            self.assertIsNone(fetch_latest(timeout=0.1))

    def test_parses_latest_release(self):
        import io
        import json

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        payload = json.dumps({
            "tag_name": "v1.1.0",
            "html_url": "https://github.com/dieroboter/robodrop/releases/tag/v1.1.0",
        }).encode()
        with mock.patch.object(update_check.urllib.request, "urlopen",
                               return_value=FakeResponse(payload)):
            self.assertEqual(
                fetch_latest(timeout=0.1),
                ("1.1.0",
                 "https://github.com/dieroboter/robodrop/releases/tag/v1.1.0"))


    def test_strips_tag_and_rejects_non_https_url(self):
        import io
        import json

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        payload = json.dumps({
            "tag_name": " v1.2.0 ",
            "html_url": "javascript:alert(1)",
        }).encode()
        with mock.patch.object(update_check.urllib.request, "urlopen",
                               return_value=FakeResponse(payload)):
            version, url = fetch_latest(timeout=0.1)
        self.assertEqual(version, "1.2.0")
        self.assertTrue(url.startswith("https://"))


if __name__ == "__main__":
    unittest.main()
