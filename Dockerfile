FROM python:3.12-slim
WORKDIR /app
COPY mcp_server.py ./
COPY data ./data
ENV PORT=8000
EXPOSE 8000
CMD ["python3", "mcp_server.py", "--http", "8000"]
