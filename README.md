# student-deals-mcp

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![MCP](https://img.shields.io/badge/MCP-stdio-green.svg)

MCP server exposing zero-cost, no-card-required deal intel as tools for any
MCP client (Claude Code, Cursor, Doubao connector, ...). Intel only: no
registration, no ordering, no card binding.

Coverage: free AI credits, cloud and student offers, dev tools, free compute.
Excluded: anything requiring purchase, top-up, deposit, shipping, price
difference, card-required trials, or auto-charging trials.

## Tools

- `list_deals`: list deals, optionally filtered by category
  (ai/dev/cloud/compute in the current snapshot; case-insensitive,
  unknown categories return the valid list); supports `offset`
  pagination, response footer carries `total` and `has_more`
- `search_deals`: keyword search; space-separated terms must all match,
  title/provider hits rank first; also supports `offset` pagination
- `expiring_soon`: deals expiring within N days

Deals past their deadline are excluded by default
(`include_expired: true` to include them). Every response starts with the
data snapshot date and warns when it is more than 7 days old.
`limit` is clamped to 1-100 and `days` to 0-365; invalid values fall
back to defaults instead of erroring.

## Usage

```bash
python3 mcp_server.py            # stdio mode, launched by the MCP client
python3 mcp_server.py --http 8000  # HTTP mode: POST /mcp (JSON-RPC), GET /health
# PORT env var also switches to HTTP mode; Dockerfile included for cloud deploys
```

MCP client config:

```json
{
  "mcpServers": {
    "student-deals": {
      "command": "python3",
      "args": ["/path/to/student-deals-mcp/mcp_server.py"]
    }
  }
}
```

Data lives in `data/deals.json`, refreshed by periodic re-verification
(status and deadlines subject to official pages).

HTTP mode notes: per-IP rate limit of 60 requests/minute (HTTP 429 when
exceeded; client IP taken from the first `X-Forwarded-For` entry when
behind a proxy). `GET /health` includes in-memory `stats` (start time,
total requests, per-tool call counts; reset on restart).

## Deployment (Altare)

The public instance runs on Altare free hosting, deployed from this
public GitHub repository. **Altare does not auto-deploy new commits**
("Pushes are ignored; deploy by hand"): after pushing an update, open
the Altare console app page → Deployments and click
"部署最新版本" (deploy latest version), then verify `GET /health`
shows the new version. A daily sync job refreshes `data/deals.json`
and pushes it; once console login automation is available (saved
password after reset), the sync job can click deploy itself — until
then the deploy click is manual.

## Roadmap

- [x] Automatic data updates (#1, daily sync; deploy click still manual on Altare)
- [x] HTTP transport mode (#2)
- [x] Pagination, per-IP rate limiting, usage stats (v1.4.0)

## Tests

```bash
python3 -m unittest discover -s tests   # stdlib only, no extra deps
```

## Contributing

Issues and pull requests are welcome.

## License

MIT
