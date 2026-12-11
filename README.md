# student-deals-mcp · 学生实用版羊毛情报站 MCP

把「全程 0 元、无需绑卡」的福利情报暴露为 MCP 工具，供任何 MCP 客户端
（Claude Code、Cursor、豆包连接器等）调用。只提供情报，不注册、不下单、不绑卡。

收录范围：AI 免费额度、云服务与学生免费权益、开发工具、免费算力。
排除：需购买/充值/押金/运费/补差价、绑卡试用、试用后自动扣费的福利。

## 工具

- `list_deals`：列出福利，可按类别筛选（ai/dev/cloud/student）
- `search_deals`：按关键词搜索
- `expiring_soon`：未来 N 天内即将到期的福利

## 使用

```bash
python3 mcp_server.py   # stdio 模式，由 MCP 客户端拉起
```

MCP 客户端配置示例：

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

数据在 `data/deals.json`，由情报站定期复查更新（核实状态与截止时间以官方页为准）。

## License

MIT
