"""Supabase bağlantı testi: .env'deki URL ve gizli anahtarla bağlanır. Anahtar ekrana yazılmaz."""
import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
url = os.getenv("SUPABASE_URL", "").strip()
key = os.getenv("SUPABASE_KEY", "").strip()
if not url or not key:
    raise SystemExit("SUPABASE_URL veya SUPABASE_KEY boş. .env dosyasını kontrol et.")

db = create_client(url, key)
# Sadece gizli anahtarla çalışan bir yönetici çağrısı: depolama kovalarını listele
kovalar = db.storage.list_buckets()
print(f"Supabase'e bağlanıldı. Depolama kovası sayısı: {len(kovalar)}")
print("\nSUPABASE BAĞLANTISI ÇALIŞIYOR")
