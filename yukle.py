"""Demo verilerini (veri/ klasörü) Supabase tablolarına yükler.

Çalıştırma: python yukle.py
Tekrar çalıştırmak güvenlidir: ürünler ve siparişler güncellenir, bilgi tabanı yeniden yazılır.
"""
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

KLASOR = Path(__file__).parent
VERI = KLASOR / "veri"
BILGI_DOSYALARI = ["policies.md", "size_guide.md", "faq.md"]


def baglan():
    load_dotenv(KLASOR / ".env")
    url, key = os.getenv("SUPABASE_URL", "").strip(), os.getenv("SUPABASE_KEY", "").strip()
    if not url or not key:
        raise SystemExit("SUPABASE_URL veya SUPABASE_KEY boş. .env dosyasını kontrol et.")
    return create_client(url, key)


def parcala(metin: str, kaynak: str):
    """Markdown dosyasını '## ' başlıklarından bölümlere ayırır."""
    parcalar = []
    for blok in re.split(r"\n(?=## )", metin):
        satirlar = blok.strip().splitlines()
        if not satirlar:
            continue
        baslik = satirlar[0].lstrip("#").strip()
        icerik = "\n".join(satirlar[1:]).strip()
        if icerik:
            parcalar.append({"source": kaynak, "heading": baslik, "content": icerik})
    return parcalar


def main():
    db = baglan()

    urunler = json.loads((VERI / "products.json").read_text(encoding="utf-8"))
    db.table("products").upsert(urunler).execute()
    print(f"Ürünler yüklendi: {len(urunler)}")

    siparisler = json.loads((VERI / "orders.json").read_text(encoding="utf-8"))
    db.table("orders").upsert(siparisler).execute()
    print(f"Siparişler yüklendi: {len(siparisler)}")

    parcalar = []
    for ad in BILGI_DOSYALARI:
        parcalar += parcala((VERI / ad).read_text(encoding="utf-8"), ad)
    db.table("kb_chunks").delete().gte("id", 0).execute()
    db.table("kb_chunks").insert(parcalar).execute()
    print(f"Bilgi tabanı bölümleri yüklendi: {len(parcalar)}")

    deneme = db.rpc("search_kb", {"query": "return refund", "match_count": 2}).execute()
    basliklar = [r["heading"] for r in deneme.data]
    print(f"Arama testi ('return refund'): {basliklar}")
    print("\nVERİLER YÜKLENDİ")


if __name__ == "__main__":
    main()
