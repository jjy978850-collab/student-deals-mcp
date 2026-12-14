#!/usr/bin/env python3
"""学生实用版羊毛情报站 MCP 服务器（stdio，无第三方依赖）。

把全程 0 元、无需绑卡的福利情报暴露为 MCP 工具，供任何 MCP 客户端
（Claude Code、Cursor、豆包连接器等）调用：
- list_deals：列出福利，可按类别筛选
- search_deals：按关键词搜索（多词 AND，标题/提供方命中优先）
- expiring_soon：即将到期的福利
数据在 data/deals.json，由情报站定期复查更新；只提供情报，不注册、不下单、不绑卡。
已过截止时间的福利默认不返回（include_expired=true 可包含），
每次返回都带数据快照日期，过期太久会提醒复查。
"""
import json
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).parent / "data" / "deals.json"
VERSION = "1.4.0"
# 数据快照超过这个天数未复查，返回结果里加提醒
STALE_AFTER_DAYS = 7

_INCLUDE_EXPIRED = {"type": "boolean",
                    "description": "是否包含已过截止时间的福利，默认 false"}
_LIMIT = {"type": "integer", "description": "最多返回条数，默认 20，范围 1-100"}
_OFFSET = {"type": "integer", "description": "分页偏移，默认 0；配合 limit 翻页，响应尾行含 total 与 has_more"}

TOOLS = [
    {"name": "list_deals",
     "description": "列出全程 0 元、无需绑卡的福利情报，可按类别筛选（ai/dev/cloud/compute 等，以数据中实际类别为准）",
     "inputSchema": {"type": "object", "properties": {
         "category": {"type": "string", "description": "类别筛选，留空为全部，不区分大小写"},
         "limit": _LIMIT, "offset": _OFFSET,
         "include_expired": _INCLUDE_EXPIRED}}},
    {"name": "search_deals",
     "description": "按关键词搜索福利情报（标题、提供方、摘要、标签）；多个词空格分隔表示全部命中",
     "inputSchema": {"type": "object", "properties": {
         "keyword": {"type": "string", "description": "搜索关键词，多个词空格分隔"},
         "limit": _LIMIT, "offset": _OFFSET,
         "include_expired": _INCLUDE_EXPIRED},
         "required": ["keyword"]}},
    {"name": "expiring_soon",
     "description": "列出未来 N 天内即将到期的福利，默认 7 天",
     "inputSchema": {"type": "object", "properties": {
         "days": {"type": "integer", "description": "天数，默认 7，范围 0-365"},
         "limit": _LIMIT}}},
]


def load_deals():
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def parse_deadline(value):
    """解析截止时间；支持 'YYYY-MM-DD HH:MM' 和 'YYYY-MM-DD'（按当天 23:59）。

    解析不了返回 None（视为未公布，不当作已过期误杀）。
    """
    if not value or not isinstance(value, str):
        return None
    value = value.strip()
    for fmt_str, width in (("%Y-%m-%d %H:%M", 16), ("%Y-%m-%d", 10)):
        try:
            when = datetime.strptime(value[:width], fmt_str)
        except ValueError:
            continue
        if fmt_str == "%Y-%m-%d":
            when = when.replace(hour=23, minute=59)
        return when
    return None


def is_expired(deal, now=None):
    when = parse_deadline(deal.get("deadline"))
    return when is not None and when < (now or datetime.now())


def _clamp_int(value, default, lo, hi):
    """参数容错：非数字用默认值，超出范围截断，不抛错。"""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def freshness_header(deals, now=None):
    """数据新鲜度提示：快照日期取 lastVerified 最大值，太旧就提醒。"""
    now = now or datetime.now()
    verified = [d.get("lastVerified") for d in deals if d.get("lastVerified")]
    if not verified:
        return "（数据快照日期未知，领取前请到官方入口复核）"
    latest = max(verified)
    try:
        age = (now.date() - datetime.strptime(latest[:10], "%Y-%m-%d").date()).days
    except ValueError:
        return "（数据快照日期未知，领取前请到官方入口复核）"
    if age > STALE_AFTER_DAYS:
        return ("（数据快照：%s，已 %d 天未复查，额度与截止时间可能已变化，"
                "领取前务必到官方入口确认）" % (latest, age))
    return "（数据快照：%s，领取前请以官方入口为准）" % latest


def fmt(deals, all_deals=None, now=None, total=None, offset=0):
    lines = [freshness_header(all_deals if all_deals is not None else deals, now)]
    for d in deals:
        lines.append(
            "- 【%s】%s\n  %s\n  额度：%s｜费用：%s｜截止：%s\n  官方入口：%s" % (
                d.get("provider", ""), d.get("title", ""), d.get("summary", ""),
                d.get("quota", ""), d.get("cost", ""),
                d.get("deadline") or "未公布", d.get("officialUrl", "")))
    if len(lines) == 1:
        lines.append("没有符合条件的福利。")
    if total is not None:
        lines.append("（分页：total=%d，offset=%d，returned=%d，has_more=%s）"
                     % (total, offset, len(deals),
                        "true" if offset + len(deals) < total else "false"))
    return "\n".join(lines)


def _visible(deals, args, now):
    if args.get("include_expired"):
        return deals
    return [d for d in deals if not is_expired(d, now)]


def call_tool(name, args, now=None):
    args = args or {}
    now = now or datetime.now()
    deals = load_deals()
    limit = _clamp_int(args.get("limit"), 20, 1, 100)
    offset = _clamp_int(args.get("offset"), 0, 0, 100000)
    if name == "list_deals":
        cat = str(args.get("category") or "").strip().lower()
        pool = _visible(deals, args, now)
        if cat:
            hits = [d for d in pool if str(d.get("category") or "").lower() == cat]
            if not hits:
                cats = sorted({str(d.get("category")) for d in deals if d.get("category")})
                return ("没有类别为「%s」的福利。现有类别：%s。\n%s"
                        % (cat, "、".join(cats) or "无", freshness_header(deals, now)))
            pool = hits
        return fmt(pool[offset:offset + limit], deals, now, total=len(pool), offset=offset)
    if name == "search_deals":
        terms = str(args.get("keyword") or "").lower().split()
        if not terms:
            return "请提供搜索关键词，例如 search_deals(keyword=\"免费额度\")。"
        scored = []
        for d in _visible(deals, args, now):
            haystack = json.dumps(d, ensure_ascii=False).lower()
            if not all(t in haystack for t in terms):
                continue
            # 标题/提供方命中权重更高，排前面
            head = (str(d.get("title") or "") + " " + str(d.get("provider") or "")).lower()
            score = sum(2 if t in head else 1 for t in terms)
            scored.append((score, d))
        scored.sort(key=lambda x: -x[0])
        page = [d for _, d in scored[offset:offset + limit]]
        return fmt(page, deals, now, total=len(scored), offset=offset)
    if name == "expiring_soon":
        days = _clamp_int(args.get("days"), 7, 0, 365)
        soon = []
        for d in deals:
            when = parse_deadline(d.get("deadline"))
            if when is not None and now <= when <= now + timedelta(days=days):
                soon.append((when, d))
        soon.sort(key=lambda x: x[0])
        return fmt([d for _, d in soon[:limit]], deals, now)
    raise ValueError("未知工具：" + str(name))


# ---- 访问统计（内存，重启清零）----
_STATS_LOCK = threading.Lock()
_STATS = {"started_at": datetime.now().isoformat(timespec="seconds"),
          "total_requests": 0, "tool_calls": {}}


def _record_request(tool_name=None):
    with _STATS_LOCK:
        _STATS["total_requests"] += 1
        if tool_name:
            _STATS["tool_calls"][tool_name] = _STATS["tool_calls"].get(tool_name, 0) + 1


def stats_snapshot():
    with _STATS_LOCK:
        return {"started_at": _STATS["started_at"],
                "total_requests": _STATS["total_requests"],
                "tool_calls": dict(_STATS["tool_calls"])}


# ---- IP 限流：每 IP 每分钟 60 次（滑动窗口，内存）----
RATE_LIMIT_PER_MINUTE = 60
_RATE_LOCK = threading.Lock()
_RATE_HITS = {}


def rate_limit_ok(ip, now_ts=None):
    """True=放行并记录；False=超限。now_ts 可注入便于测试。"""
    now_ts = time.time() if now_ts is None else now_ts
    with _RATE_LOCK:
        hits = [t for t in _RATE_HITS.get(ip, []) if now_ts - t < 60]
        if len(hits) >= RATE_LIMIT_PER_MINUTE:
            _RATE_HITS[ip] = hits
            return False
        hits.append(now_ts)
        _RATE_HITS[ip] = hits
        return True


def client_ip(headers, remote_addr):
    """Altare 在代理后：优先 X-Forwarded-For 第一个 IP，否则直连 IP。"""
    xff = headers.get("X-Forwarded-For") if headers else None
    if xff:
        first = xff.split(",")[0].strip()
        if first:
            return first
    return remote_addr or "unknown"


def handle(req):
    method = req.get("method")
    rid = req.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "student-deals", "version": VERSION}}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = req.get("params") or {}
        _record_request(params.get("name"))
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


LANDING_HTML = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>student-deals-mcp · 学生免费福利情报</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:#0b1220;color:#e8eef7}
.wrap{max-width:860px;margin:0 auto;padding:48px 20px 64px}
h1{font-size:34px;margin:0 0 8px}h1 span{color:#5eead4}
.sub{color:#9fb0c3;line-height:1.7;margin:0 0 28px}
.card{background:#111a2e;border:1px solid #1e2c47;border-radius:16px;padding:20px;margin:16px 0}
code{background:#0b1220;border:1px solid #1e2c47;border-radius:8px;padding:2px 8px;color:#5eead4;word-break:break-all}
.row{display:flex;gap:10px;flex-wrap:wrap}
input{flex:1;min-width:200px;padding:12px 14px;border-radius:12px;border:1px solid #1e2c47;background:#0b1220;color:#e8eef7;font-size:16px}
button{padding:12px 20px;border:0;border-radius:12px;background:#14b8a6;color:#04211d;font-weight:700;font-size:16px;cursor:pointer}
.deal{border-top:1px solid #1e2c47;padding:14px 0}.deal:first-child{border-top:0}
.deal b{font-size:17px}.meta{color:#9fb0c3;font-size:14px;line-height:1.7;margin-top:4px}
a{color:#5eead4}.tag{display:inline-block;background:#12312c;color:#5eead4;border-radius:999px;padding:1px 10px;font-size:12px;margin-right:6px}
footer{color:#64748b;font-size:13px;margin-top:36px;line-height:1.8}
</style></head><body><div class="wrap">
<h1>student-deals<span>-mcp</span></h1>
<p class="sub">全程 0 元、无需绑卡的学生免费福利情报：AI 免费额度、云服务与学生权益、开发工具、免费算力。每天更新，过期自动过滤。</p>
<div class="card"><b>给智能体用</b>
<p class="meta">MCP 接口（Streamable HTTP）：<code id="mcp"></code><br>
工具：<code>list_deals</code> <code>search_deals</code> <code>expiring_soon</code>，填进豆包连接器、Claude Code 等支持远程 MCP 的客户端即可。</p></div>
<div class="card"><b>直接搜</b>
<div class="row" style="margin-top:12px"><input id="q" placeholder="比如：GPU、学生、API、云服务器" onkeydown="if(event.key==='Enter')go()">
<button onclick="go()">搜索</button><button onclick="soon()">即将到期</button></div>
<div id="out" style="margin-top:8px"></div></div>
<footer>数据为公开情报整理，领取前请以官方页面为准。开源：<a href="https://github.com/jjy978850-collab/student-deals-mcp">GitHub</a></footer>
</div><script>
document.getElementById('mcp').textContent=location.origin+'/mcp';
async function call(name,args){
 const r=await fetch('/mcp',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
 const j=await r.json();return j.result.content.map(c=>c.text).join('\n');}
function esc(s){return s.replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function render(t){
 const blocks=t.split(/\n(?=【|\d+\.)/).filter(x=>x.trim());
 document.getElementById('out').innerHTML=blocks.length?blocks.map(b=>{
  const lines=b.trim().split('\n');const head=esc(lines[0]);
  const rest=lines.slice(1).map(l=>esc(l).replace(/(https?:\/\/[^\s]+)/g,'<a href="$1" target="_blank" rel="noopener">$1</a>')).join('<br>');
  return '<div class="deal"><b>'+head+'</b><div class="meta">'+rest+'</div></div>'}).join('')
 :'<div class="meta">'+esc(t)+'</div>';}
async function go(){const q=document.getElementById('q').value.trim();
 document.getElementById('out').innerHTML='<div class="meta">搜索中…</div>';
 render(await call('search_deals',{keyword:q||'免费',limit:20}));}
async function soon(){document.getElementById('out').innerHTML='<div class="meta">查询中…</div>';
 render(await call('expiring_soon',{days:14}));}
go();
</script></body></html>"""

def serve_http(port):
    """HTTP 传输：POST /mcp 收 JSON-RPC（与 stdio 同协议），GET / 健康检查。

    零依赖（http.server），供云端部署后被远程 MCP 客户端连接。
    """
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _rate_limited(self):
            if rate_limit_ok(client_ip(self.headers, self.client_address[0])):
                return False
            self._send(429, json.dumps(
                {"error": "rate limit exceeded: max %d requests per minute per IP"
                          % RATE_LIMIT_PER_MINUTE}, ensure_ascii=False))
            return True

        def do_GET(self):
            _record_request()
            if self.path != "/health" and self._rate_limited():
                return
            if self.path == "/":
                self._send(200, LANDING_HTML, "text/html; charset=utf-8")
            elif self.path == "/health":
                self._send(200, json.dumps(
                    {"ok": True, "name": "student-deals", "version": VERSION,
                     "tools": [t["name"] for t in TOOLS],
                     "stats": stats_snapshot()}, ensure_ascii=False))
            else:
                self._send(404, json.dumps({"error": "not found"}))

        def do_POST(self):
            if self._rate_limited():
                return
            if self.path.rstrip("/") not in ("/mcp", ""):
                self._send(404, json.dumps({"error": "not found"}))
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                req = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                self._send(400, json.dumps(
                    {"jsonrpc": "2.0", "id": None,
                     "error": {"code": -32700, "message": "parse error"}}))
                return
            resp = handle(req)
            if resp is None:
                self._send(202, "")
            else:
                self._send(200, json.dumps(resp, ensure_ascii=False))

        def log_message(self, *args):
            pass

    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


def main():
    import os
    if "--http" in sys.argv:
        idx = sys.argv.index("--http")
        port = int(sys.argv[idx + 1]) if idx + 1 < len(sys.argv) else int(os.environ.get("PORT", "8000"))
        serve_http(port)
        return
    if os.environ.get("PORT"):
        serve_http(int(os.environ["PORT"]))
        return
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
