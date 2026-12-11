# student-deals-mcp

MCP server exposing zero-cost, no-card-required deal intel as tools for any
MCP client (Claude Code, Cursor, Doubao connector, ...). Intel only: no
registration, no ordering, no card binding.

Coverage: free AI credits, cloud and student offers, dev tools, free compute.
Excluded: anything requiring purchase, top-up, deposit, shipping, price
difference, card-required trials, or auto-charging trials.

## Tools

- `list_deals`: list deals, optionally filtered by category (ai/dev/cloud/student)
- `search_deals`: keyword search
- `expiring_soon`: deals expiring within N days

## Usage

```bash
python3 mcp_server.py   # stdio mode, launched by the MCP client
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

## License

MIT
