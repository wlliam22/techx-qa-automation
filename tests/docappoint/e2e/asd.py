import os, requests

BASE_URL = os.getenv("DOCA_API_URL", "https://test-docappoint.techxmx.com")
EMAIL = os.getenv("TEST_USER_EMAIL", "williamparral93@gmail.com")
ADMIN_TOKEN = os.getenv("DOCA_ADMIN_TOKEN", "")

spoof_ips = [f"10.0.0.{i}" for i in range(1, 7)]
for idx, fake_ip in enumerate(spoof_ips, start=1):
    r = requests.post(
        f"{BASE_URL}/login",
        json={"email": EMAIL, "password": "ClaveIncorrecta123!"},
        headers={
            "X-Forwarded-For": fake_ip,
            "X-Real-IP": fake_ip,
        },
        timeout=15,
    )
    print(f"Intento {idx} ({fake_ip}) -> HTTP {r.status_code} | Retry-After={r.headers.get(\"Retry-After\")} | body={r.text[:160]}")

if ADMIN_TOKEN:
    counts = requests.get(
        f"{BASE_URL}/admin/rate-limit/ip-counts",
        params={"routeKey": "auth:login", "minutes": 15},
        headers={"Authorization": f"Bearer {ADMIN_TOKEN}"},
        timeout=15,
    )
    print("IP counts ->", counts.status_code, counts.text[:400])
'