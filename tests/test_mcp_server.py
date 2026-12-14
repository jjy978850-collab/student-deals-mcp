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


class PaginationTest(unittest.TestCase):
    FIXTURE = [{"title": "Deal %d" % i, "provider": "Fixture", "category": "ai",
                "summary": "s", "quota": "q", "cost": "全程 0 元",
                "deadline": None, "officialUrl": "https://example.com",
                "lastVerified": "2026-12-13"} for i in range(5)]

    def test_list_offset_and_has_more(self):
        with mock.patch.object(m, "load_deals", return_value=self.FIXTURE):
            page1 = m.call_tool("list_deals", {"limit": 2, "offset": 0}, now=NOW)
            page3 = m.call_tool("list_deals", {"limit": 2, "offset": 4}, now=NOW)
            beyond = m.call_tool("list_deals", {"limit": 2, "offset": 99}, now=NOW)
        self.assertIn("total=5", page1)
        self.assertIn("has_more=true", page1)
        self.assertIn("Deal 0", page1)
        self.assertNotIn("Deal 2", page1)
        self.assertIn("Deal 4", page3)
        self.assertIn("has_more=false", page3)
        self.assertIn("returned=0", beyond)

    def test_search_offset(self):
        with mock.patch.object(m, "load_deals", return_value=self.FIXTURE):
            text = m.call_tool("search_deals", {"keyword": "deal", "limit": 2, "offset": 2}, now=NOW)
        self.assertIn("total=5", text)
        self.assertIn("offset=2", text)
        self.assertIn("has_more=true", text)

    def test_bad_offset_falls_back(self):
        with mock.patch.object(m, "load_deals", return_value=self.FIXTURE):
            text = m.call_tool("list_deals", {"limit": 1, "offset": "abc"}, now=NOW)
        self.assertIn("offset=0", text)


class RateLimitTest(unittest.TestCase):
    def setUp(self):
        m._RATE_HITS.clear()

    def test_sixty_per_minute_then_blocked(self):
        for _ in range(60):
            self.assertTrue(m.rate_limit_ok("1.2.3.4", now_ts=1000.0))
        self.assertFalse(m.rate_limit_ok("1.2.3.4", now_ts=1000.0))
        self.assertTrue(m.rate_limit_ok("5.6.7.8", now_ts=1000.0))  # other IP unaffected
        self.assertTrue(m.rate_limit_ok("1.2.3.4", now_ts=1061.0))  # window slides

    def test_client_ip_x_forwarded_for(self):
        self.assertEqual(m.client_ip({"X-Forwarded-For": "9.9.9.9, 10.0.0.1"}, "127.0.0.1"), "9.9.9.9")
        self.assertEqual(m.client_ip({}, "127.0.0.1"), "127.0.0.1")
        self.assertEqual(m.client_ip({"X-Forwarded-For": "  "}, "127.0.0.1"), "127.0.0.1")


class StatsTest(unittest.TestCase):
    def test_stats_count_requests_and_tools(self):
        before = m.stats_snapshot()
        m.handle({"method": "tools/call", "id": 1,
                  "params": {"name": "list_deals", "arguments": {"limit": 1}}})
        after = m.stats_snapshot()
        self.assertEqual(after["total_requests"], before["total_requests"] + 1)
        self.assertEqual(after["tool_calls"].get("list_deals", 0),
                         before["tool_calls"].get("list_deals", 0) + 1)
        self.assertIn("started_at", after)
