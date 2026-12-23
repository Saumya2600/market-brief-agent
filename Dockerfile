# Container for the MCP server. Used by Glama's automated checks.
# Runs the stdio server by default; a client talks to it over stdin/stdout.
# HTTP mode: docker run -p 8000:8000 <image> python mcp_server.py --http

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "mcp_server.py"]
