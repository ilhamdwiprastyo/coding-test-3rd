FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    lightrag \
    fastapi \
    uvicorn[standard] \
    python-multipart \
    openai \
    numpy \
    networkx

COPY app.py /app/
COPY start.sh /app/

RUN chmod +x /app/start.sh

EXPOSE 9621

ENV LIGHTRAG_PORT=9621
ENV LIGHTRAG_HOST=0.0.0.0
ENV LIGHTRAG_WORKING_DIR=/app/data

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:9621/health || exit 1

CMD ["/app/start.sh"]
