import os
import json
import httpx
from datetime import datetime

BYMA_BASE_URL = "https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
    "Origin": "https://open.bymadata.com.ar",
    "Referer": "https://open.bymadata.com.ar/",
}
PAYLOAD = {"excludeZeroPxAndQty": False, "T2": False, "T1": True, "T0": True}


def extract_daily_bronze(trade_date: str | None = None) -> str:
    target_date = trade_date or datetime.now().strftime("%Y-%m-%d")
    bronze_dir = os.path.join("data", "bronze", target_date)
    os.makedirs(bronze_dir, exist_ok=True)

    endpoints = {
        "leading_equity": "leading-equity",
        "public_bonds": "public-bonds",
    }

    with httpx.Client(verify=False, timeout=10.0, headers=HEADERS) as client:
        for name, ep in endpoints.items():
            url = f"{BYMA_BASE_URL}/{ep}"
            try:
                resp = client.post(url, json=PAYLOAD)
                resp.raise_for_status()
                raw_json = resp.json()
                data = raw_json.get("data", raw_json) if isinstance(raw_json, dict) else raw_json
            except Exception as exc:
                print(f"[WARN] No se pudo extraer {ep}: {exc}")
                data = []

            out_file = os.path.join(bronze_dir, f"{name}.json")
            with open(out_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"[BRONZE] {out_file} -> {len(data)} registros.")

    return bronze_dir


if __name__ == "__main__":
    extract_daily_bronze()