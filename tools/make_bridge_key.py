"""Ko'prik uchun tasodifiy kalit yaratadi. Natijani ekranda ko'rsatadi, hech qayerga YOZMAYDI.
Bir xil kalitni: FURQON .env (FURQON_BRIDGE_KEY), AIOS va Discipline Render muhit o'zgaruvchilariga qo'ying."""
import secrets

print("FURQON_BRIDGE_KEY=" + secrets.token_urlsafe(36))
print("\nBu kalitni hech kimga yubormang va GitHub'ga yuklamang.")
