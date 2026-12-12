"""Gemini bağlantı testi: anahtarı .env'den okur, ücretsiz bir modelle kısa bir soru sorar."""
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
anahtar = os.getenv("GEMINI_API_KEY", "").strip()
if not anahtar:
    raise SystemExit("GEMINI_API_KEY boş. .env dosyasını kontrol et.")

istemci = genai.Client(api_key=anahtar)

# Ücretsiz katmanda yeni kullanıcılara açık model
model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
print(f"Kullanılan model: {model}")

cevap = istemci.models.generate_content(
    model=model,
    contents="Bir e-ticaret mağazasının müşteri destek botusun. Tek cümleyle kendini Türkçe tanıt.",
)
print("Cevap:", cevap.text.strip())
print("\nGEMINI BAĞLANTISI ÇALIŞIYOR")
