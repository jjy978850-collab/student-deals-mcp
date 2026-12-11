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

## Roadmap

- [ ] Automatic data updates (#1)
- [ ] HTTP transport mode (#2)

## Contributing

Issues and pull requests are welcome.

## License

MIT
