# MCP stdio server 容器镜像。
# stdio 传输本身不监听端口——容器化后通常经 supergateway 等网桥转 SSE/WS
# 供远程客户端访问，见 README「Docker 部署」章节。
FROM python:3.12-slim

WORKDIR /app

# 先拷依赖清单利用层缓存，再拷源码
COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir .

# 非 root 运行
RUN useradd -m tapuser
USER tapuser

ENTRYPOINT ["python", "-m", "chinese_holiday_mcp.server"]
