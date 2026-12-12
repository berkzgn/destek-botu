#!/bin/zsh
cd "$(dirname "$0")"
source .venv/bin/activate
echo "=== Gemini ==="
python test_gemini.py
echo ""
echo "=== Supabase ==="
python test_supabase.py
echo ""
echo "Bu pencereyi kapatabilirsin."
