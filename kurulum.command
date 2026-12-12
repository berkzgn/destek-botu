#!/bin/zsh
# Destek botu: bağımlılıkları kurar ve klasörü VS Code'da açar.
cd "$(dirname "$0")"
source .venv/bin/activate
echo "Python: $(python --version)"
python -m pip install --upgrade pip -q
python -m pip install -r requirements.txt
echo ""
echo "Kurulum tamam. Kurulan paketler:"
python -m pip list --format=columns | grep -iE "google-genai|supabase|dotenv|fastapi|uvicorn|pypdf"
if command -v code >/dev/null; then code .; else open -a "Visual Studio Code" .; fi
echo ""
echo "Bu pencereyi kapatabilirsin."
