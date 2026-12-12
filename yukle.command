#!/bin/zsh
# Demo verilerini Supabase'e yükler
cd "$(dirname "$0")"
source .venv/bin/activate
python yukle.py
echo ""
echo "Bu pencereyi kapatabilirsin."
