#!/bin/bash

echo "
✨ Server starting up...
"

echo "
🌐 Server Access Information:"
echo "    ├─ WebUI (local): http://localhost:9621"
echo "    ├─ Remote Access: http://<your-ip-address>:9621"
echo "    ├─ API Documentation (local): http://localhost:9621/docs"
echo "    └─ Alternative Documentation (local): http://localhost:9621/redoc"
echo "
📝 Note:"
echo "    Fund Performance Analysis - Dedicated LightRAG Instance"
echo "    This service is isolated from other applications"
echo ""

uvicorn app:app \
    --host ${LIGHTRAG_HOST:-0.0.0.0} \
    --port ${LIGHTRAG_PORT:-9621} \
    --log-level info
