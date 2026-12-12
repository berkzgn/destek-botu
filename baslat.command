#!/bin/zsh
# Botu başlatır ve demo mağazayı Safari'de açar. Durdurmak için bu pencerede Ctrl+C.
cd "$(dirname "$0")"
source .venv/bin/activate
(sleep 3 && open -a Safari "http://localhost:8000") &
echo "Bot çalışıyor: http://localhost:8000  (durdurmak için Ctrl+C)"
uvicorn app.server:app --port 8000
