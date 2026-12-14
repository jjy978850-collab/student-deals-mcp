"""Unit tests for mcp_server (stdlib unittest, no network).

Run: python3 -m unittest discover -s tests
"""
import os
import sys
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mcp_server as m  # noqa: E402

NOW = datetime(2026, 12, 13, 12, 0)


class DeadlineTest(unittest.TestCase):
    def test_datetime_and_date_only(self):
        self.assertEqual(m.parse_deadline("2026-12-31 23:59"), datetime(2026, 12, 31, 23, 59))
        self.assertEqual(m.parse_deadline("2026-12-31"), datetime(2026, 12, 31, 23, 59))

    def test_unparseable_is_not_expired(self):
        self.assertIsNone(m.parse_deadline(None))
        self.assertIsNone(m.parse_deadline("长期有效"))
        self.assertFalse(m.is_expired({"deadline": "长期有效"}, NOW))

    def test_expired(self):
        self.assertTrue(m.is_expired({"deadline": "2026-12-13 00:00"}, NOW))
        self.assertFalse(m.is_expired({"deadline": "2026-12-13 23:59"}, NOW))
        self.assertFalse(m.is_expired({"deadline": None}, NOW))


class ParamTest(unittest.TestCase):
    def test_clamp(self):
        self.assertEqual(m._clamp_int(-5, 20, 1, 100), 1)
        self.assertEqual(m._clamp_int(9999, 20, 1, 100), 100)
        self.assertEqual(m._clamp_int("abc", 20, 1, 100), 20)
        self.assertEqual(m._clamp_int(None, 20, 1, 100), 20)
        self.assertEqual(m._clamp_int("3", 20, 1, 100), 3)


class ToolTest(unittest.TestCase):
    """Uses the real bundled data/deals.json (read-only)."""

    # Expired-filter tests use fixture data, not the bundled deals.json:
    # daily data syncs remove expired deals, so asserting on a specific
    # expired entry in the real snapshot breaks on every sync.
    FIXTURE = [
        {"title": "Expired deal", "provider": "Fixture", "category": "ai",
         "summary": "s", "quota": "q", "cost": "全程 0 元",
         "deadline": "2026-12-13 00:00", "officialUrl": "https://example.com",
         "lastVerified": "2026-12-13"},
        {"title": "Active deal", "provider": "Fixture", "category": "ai",
         "summary": "s", "quota": "q", "cost": "全程 0 元",
         "deadline": "2026-12-31 23:59", "officialUrl": "https://example.com",
         "lastVerified": "2026-12-13"},
    ]

    def test_list_excludes_expired_by_default(self):
        with mock.patch.object(m, "load_deals", return_value=self.FIXTURE):
            text = m.call_tool("list_deals", {"limit": 100}, now=NOW)
        self.assertNotIn("2026-12-13 00:00", text)
        self.assertIn("Active deal", text)

    def test_include_expired(self):
        with mock.patch.object(m, "load_deals", return_value=self.FIXTURE):
            text = m.call_tool("list_deals", {"limit": 100, "include_expired": True}, now=NOW)
        self.assertIn("2026-12-13 00:00", text)

    def test_unknown_category_lists_valid_ones(self):
        text = m.call_tool("list_deals", {"category": "student"}, now=NOW)
        self.assertIn("现有类别", text)
        self.assertIn("ai", text)

    def test_category_case_insensitive(self):
        text = m.call_tool("list_deals", {"category": "AI", "limit": 1}, now=NOW)
        self.assertNotIn("没有类别", text)

    def test_empty_keyword_asks_for_keyword(self):
        self.assertIn("请提供搜索关键词", m.call_tool("search_deals", {"keyword": "  "}, now=NOW))

    def test_bad_limit_does_not_crash(self):
        text = m.call_tool("list_deals", {"limit": "abc"}, now=NOW)
        self.assertIn("数据快照", text)

    def test_freshness_header_present(self):
        text = m.call_tool("list_deals", {"limit": 1}, now=NOW)
        self.assertTrue(text.startswith("（数据快照"))


class ProtocolTest(unittest.TestCase):
    def test_initialize_and_ping(self):
        self.assertEqual(m.handle({"method": "initialize", "id": 1})["result"]["serverInfo"]["name"], "student-deals")
        self.assertEqual(m.handle({"method": "ping", "id": 2})["result"], {})

    def test_notification_gets_no_reply(self):
        self.assertIsNone(m.handle({"method": "notifications/initialized"}))


if __name__ == "__main__":
    unittest.main()
