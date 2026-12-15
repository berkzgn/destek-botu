"""Shopify ürün CSV'sini products.json formatına çevirir.
Kullanım: python import_shopify.py products_export.csv musteriler/magaza-adi
"""
import csv, html, json, os, re, sys
from collections import OrderedDict

def temiz(h: str) -> str:
    t = re.sub(r"<(br|/p|/li)\s*/?>", "\n", h or "", flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(t)).strip()

def main(csv_yolu: str, cikis: str):
    urunler: "OrderedDict[str, dict]" = OrderedDict()
    with open(csv_yolu, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            h = r.get("Handle", "").strip()
            if not h:
                continue
            u = urunler.get(h)
            if u is None:
                if r.get("Status", "active").lower() not in ("active", ""):
                    continue
                u = urunler[h] = {
                    "sku": h, "name": r.get("Title", "").strip(),
                    "category": r.get("Type") or r.get("Product Category") or "General",
                    "price_usd": float(r.get("Variant Price") or 0),
                    "material": None, "colors": [], "sizes": [], "stock_by_size": {},
                    "fit_notes": temiz(r.get("Body (HTML)", ""))[:1500] or None,
                    "care": None, "image_url": (r.get("Image Src") or "").strip() or None,
                    "returnable": True, "_opts": {},
                }
                for i in (1, 2, 3):
                    ad = (r.get(f"Option{i} Name") or "").strip().lower()
                    if ad:
                        u["_opts"][i] = ad
            for i, ad in u["_opts"].items():
                deger = (r.get(f"Option{i} Value") or "").strip()
                if not deger:
                    continue
                if ad in ("size", "beden"):
                    if deger not in u["sizes"]:
                        u["sizes"].append(deger)
                    try:
                        stok = int(float(r.get("Variant Inventory Qty") or 0))
                    except ValueError:
                        stok = 0
                    u["stock_by_size"][deger] = u["stock_by_size"].get(deger, 0) + max(stok, 0)
                elif ad in ("color", "colour", "renk") and deger not in u["colors"]:
                    u["colors"].append(deger)
            if r.get("Variant Price"):
                u["price_usd"] = min(u["price_usd"] or 1e9, float(r["Variant Price"]))
    for u in urunler.values():
        u.pop("_opts")
    os.makedirs(cikis, exist_ok=True)
    with open(f"{cikis}/products.json", "w", encoding="utf-8") as f:
        json.dump(list(urunler.values()), f, ensure_ascii=False, indent=1)
    print(f"{len(urunler)} ürün → {cikis}/products.json")

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
