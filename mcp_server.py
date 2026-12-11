#!/usr/bin/env python3
"""学生实用版羊毛情报站 MCP 服务器（stdio，无第三方依赖）。

把全程 0 元、无需绑卡的福利情报暴露为 MCP 工具，供任何 MCP 客户端
（Claude Code、Cursor、豆包连接器等）调用：
- list_deals：列出福利，可按类别筛选
- search_deals：按关键词搜索
- expiring_soon：即将到期的福利
数据在 data/deals.json，由情报站定期复查更新；只提供情报，不注册、不下单、不绑卡。
"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).parent / "data" / "deals.json"

TOOLS = [
    {"name": "list_deals",
     "description": "列出全程 0 元、无需绑卡的福利情报，可按类别筛选（ai/dev/cloud/student 等）",
     "inputSchema": {"type": "object", "properties": {
         "category": {"type": "string", "description": "类别筛选，留空为全部"},
         "limit": {"type": "integer", "description": "最多返回条数，默认 20"}}}},
    {"name": "search_deals",
     "description": "按关键词搜索福利情报（标题、提供方、摘要、标签）",
     "inputSchema": {"type": "object", "properties": {
         "keyword": {"type": "string", "description": "搜索关键词"},
         "limit": {"type": "integer", "description": "最多返回条数，默认 20"}},
         "required": ["keyword"]}},
    {"name": "expiring_soon",
     "description": "列出未来 N 天内即将到期的福利，默认 7 天",
     "inputSchema": {"type": "object", "properties": {
         "days": {"type": "integer", "description": "天数，默认 7"},
         "limit": {"type": "integer", "description": "最多返回条数，默认 20"}}}},
]


def load_deals():
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def fmt(deals):
    lines = []
    for d in deals:
        lines.append(
            "- 【%s】%s\n  %s\n  额度：%s｜费用：%s｜截止：%s\n  官方入口：%s" % (
                d.get("provider", ""), d.get("title", ""), d.get("summary", ""),
                d.get("quota", ""), d.get("cost", ""),
                d.get("deadline") or "未公布", d.get("officialUrl", "")))
    return "\n".join(lines) or "没有符合条件的福利。"


def call_tool(name, args):
    deals = load_deals()
    limit = int(args.get("limit") or 20)
    if name == "list_deals":
        cat = (args.get("category") or "").strip()
        if cat:
            deals = [d for d in deals if d.get("category") == cat]
        return fmt(deals[:limit])
    if name == "search_deals":
        kw = (args.get("keyword") or "").lower()
        hits = [d for d in deals if kw in json.dumps(d, ensure_ascii=False).lower()]
        return fmt(hits[:limit])
    if name == "expiring_soon":
        days = int(args.get("days") or 7)
        now = datetime.now()
        soon = []
        for d in deals:
            dl = d.get("deadline")
            if not dl:
                continue
            try:
                when = datetime.strptime(dl[:16], "%Y-%m-%d %H:%M")
            except ValueError:
                continue
            if now <= when <= now + timedelta(days=days):
                soon.append((when, d))
        soon.sort(key=lambda x: x[0])
        return fmt([d for _, d in soon[:limit]])
    raise ValueError("未知工具：" + str(name))


def handle(req):
    method = req.get("method")
    rid = req.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "student-deals", "version": "1.0.0"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = req.get("params") or {}
        try:
            text = call_tool(params.get("name"), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": text}], "isError": False}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": str(e)}], "isError": True}}
    if rid is None:
        return None
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": -32601, "message": "未知方法：" + str(method)}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
