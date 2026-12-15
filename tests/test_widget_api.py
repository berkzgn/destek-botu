"""Backend ve widget API uç noktaları için birim ve entegrasyon testleri."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import bot, server
import import_shopify


SAMPLE_PRODUCTS = [
    {
        "sku": "HP-HD-01",
        "name": "Fleece Pullover Hoodie",
        "category": "Hoodies & Sweatshirts",
        "price_usd": 72,
        "material": "80% cotton, 20% recycled polyester fleece",
        "colors": ["Black", "Forest Green"],
        "sizes": ["S", "M", "L"],
        "stock_by_size": {"S": 5, "M": 12, "L": 0},
        "fit_notes": "Regular fit.",
        "care": "Machine wash cold.",
        "returnable": True,
    },
    {
        "sku": "HP-TS-01",
        "name": "Everyday Organic Tee",
        "category": "T-Shirts",
        "price_usd": 28,
        "material": "100% organic cotton",
        "colors": ["White", "Black"],
        "sizes": ["S", "M"],
        "stock_by_size": {"S": 2, "M": 8},
        "fit_notes": "True to size.",
        "care": "Machine wash cold.",
        "returnable": True,
    },
]

SAMPLE_ORDER = {
    "order_number": "HP10412",
    "customer_email": "lucas.garcia@example.com",
    "order_date": "2026-12-05",
    "status": "shipped",
    "shipping_method": "standard",
    "carrier": "USPS",
    "tracking_number": "9400 1000 0000 0000 1412 44",
    "estimated_delivery": "2020-01-01",
    "items": [{"sku": "HP-LS-01", "name": "Waffle Knit Long Sleeve", "color": "Charcoal", "size": "M", "qty": 1}],
    "total_usd": 51,
    "note": "Delayed",
}


class _FakeResult:
    def __init__(self, data):
        self.data = data


class _FakeQuery:
    def __init__(self, table, data):
        self._table = table
        self._data = list(data)

    def select(self, *_args):
        return self

    def eq(self, col, val):
        if col == "store_id":
            return self
        self._data = [r for r in self._data if r.get(col) == val]
        return self

    def insert(self, *_args):
        return self

    def execute(self):
        return _FakeResult(self._data)


class _FakeDB:
    def __init__(self, products=None, orders=None):
        self.tables = {
            "stores": [{"id": "harbor-pine", "name": "Harbor & Pine", "support_email": "support@example.com",
                        "active": True, "allowed_origins": [], "brand_color": "#34483a",
                        "greeting": "Hi!", "chips": []}],
            "products": products or SAMPLE_PRODUCTS,
            "orders": orders or [SAMPLE_ORDER],
            "chat_logs": [],
        }

    def table(self, name):
        return _FakeQuery(name, self.tables.get(name, []))


class _FakeResponse:
    def __init__(self, text):
        self.text = text


class RichWidgetTests(unittest.TestCase):
    def setUp(self):
        bot._store_cache.clear()
        server._hits.clear()
        server._global.clear()

    def test_product_cards_filtered_by_answer_and_lang_tr(self):
        fake_db = _FakeDB()

        def fake_generate(model, contents, config):
            # Araç çağrısını simüle et
            bot.search_products("")
            return _FakeResponse("Soğuk havalar için **Fleece Pullover Hoodie** ($72) harika bir seçenek.")

        with patch.object(bot, "_db", fake_db), patch.object(bot._gemini.models, "generate_content", side_effect=fake_generate):
            res = bot.reply_rich("harbor-pine", "sess-1", "Kapüşonlu önerir misin?")

        self.assertEqual(res["lang"], "tr")
        self.assertIsNone(res["order"])
        self.assertEqual(len(res["cards"]), 1)
        self.assertEqual(res["cards"][0]["sku"], "HP-HD-01")
        self.assertEqual(res["cards"][0]["image_url"], "/static/products/HP-HD-01.svg")
        self.assertEqual(res["cards"][0]["sizes_in_stock"], ["S", "M"])

    def test_order_lookup_requires_matching_email(self):
        fake_db = _FakeDB()

        def fake_wrong_email(model, contents, config):
            bot.lookup_order("HP10412", "wrong@example.com")
            return _FakeResponse("No matching order found.")

        with patch.object(bot, "_db", fake_db), patch.object(bot._gemini.models, "generate_content", side_effect=fake_wrong_email):
            res_bad = bot.reply_rich("harbor-pine", "sess-2", "Where is HP10412?")

        self.assertIsNone(res_bad["order"])
        self.assertEqual(res_bad["lang"], "en")

        def fake_valid_email(model, contents, config):
            bot.lookup_order("HP10412", "lucas.garcia@example.com")
            return _FakeResponse("Order #HP10412 is shipped via USPS.")

        with patch.object(bot, "_db", fake_db), patch.object(bot._gemini.models, "generate_content", side_effect=fake_valid_email):
            res_ok = bot.reply_rich("harbor-pine", "sess-2", "Order HP10412 lucas.garcia@example.com")

        self.assertIsNotNone(res_ok["order"])
        self.assertEqual(res_ok["order"]["order_number"], "HP10412")
        self.assertEqual(res_ok["order"]["status"], "shipped")
        self.assertTrue(res_ok["order"]["delayed"])

    def test_server_endpoints_and_static_svg(self):
        fake_db = _FakeDB()

        def fake_generate(model, contents, config):
            bot.search_products("hoodie")
            bot.lookup_order("HP10412", "lucas.garcia@example.com")
            return _FakeResponse("Here is the Fleece Pullover Hoodie and your order HP10412.")

        client = TestClient(server.app)
        with patch.object(bot, "_db", fake_db), patch.object(bot._gemini.models, "generate_content", side_effect=fake_generate):
            r_chat = client.post("/api/chat", json={"store_id": "harbor-pine", "message": "Check hoodie and HP10412"})
            self.assertEqual(r_chat.status_code, 200)
            body = r_chat.json()
            self.assertEqual(len(body["cards"]), 1)
            self.assertEqual(body["order"]["order_number"], "HP10412")

        r_index = client.get("/")
        self.assertEqual(r_index.status_code, 200)
        self.assertIn('src="/widget.js"', r_index.text)
        self.assertIn("Where is my order?", r_index.text)
        self.assertIn('class="hero"', r_index.text)
        self.assertNotIn('id="launcher"', r_index.text)

        r_widget = client.get("/widget.js")
        self.assertEqual(r_widget.status_code, 200)
        self.assertIn("destekbot:add-to-cart", r_widget.text)
        self.assertIn("Sipariş Alındı", r_widget.text)

        r_svg = client.get("/static/products/HP-HD-01.svg")
        self.assertEqual(r_svg.status_code, 200)
        self.assertIn("<svg", r_svg.text)

    def test_shopify_importer_extracts_image_src(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "export.csv"
            out_dir = Path(tmp) / "out"
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=[
                    "Handle", "Title", "Status", "Type", "Variant Price",
                    "Option1 Name", "Option1 Value", "Variant Inventory Qty", "Image Src"
                ])
                w.writeheader()
                w.writerow({
                    "Handle": "test-tee", "Title": "Test Tee", "Status": "active",
                    "Type": "T-Shirts", "Variant Price": "25", "Option1 Name": "Size",
                    "Option1 Value": "M", "Variant Inventory Qty": "4",
                    "Image Src": "https://cdn.example.com/tee.jpg"
                })
            import_shopify.main(str(csv_path), str(out_dir))
            data = json.loads((out_dir / "products.json").read_text(encoding="utf-8"))
            self.assertEqual(data[0]["image_url"], "https://cdn.example.com/tee.jpg")


if __name__ == "__main__":
    unittest.main()
