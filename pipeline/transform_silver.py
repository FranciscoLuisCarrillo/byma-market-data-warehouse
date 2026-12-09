import os
import json
import glob
import pandas as pd

SILVER_PATH = "data/silver/market_prices.parquet"


def _parse_bronze_file(filepath: str, trade_date: str, asset_class: str) -> pd.DataFrame:
    if not os.path.exists(filepath):
        return pd.DataFrame()
    with open(filepath, "r", encoding="utf-8") as f:
        records = json.load(f)
    if not records:
        return pd.DataFrame()

    df = pd.DataFrame(records)
    rows = []
    for _, r in df.iterrows():
        sym = str(r.get("symbol", "")).strip()
        # Filtramos liquidación estándar T+1 (o sin especificar) y tickers base sin sufijo D/C para acciones
        sett = str(r.get("settlement", "T+1")).strip()
        if not sym or sett not in ["T+1", "None", ""]:
            continue
        if asset_class == "BOND" and (sym.endswith("D") or sym.endswith("C")):
            continue

        close_px = pd.to_numeric(r.get("trade") or r.get("closingPrice"), errors="coerce")
        if pd.isna(close_px) or close_px <= 0:
            continue

        open_px = pd.to_numeric(r.get("openingPrice"), errors="coerce")
        high_px = pd.to_numeric(r.get("maxPrice"), errors="coerce")
        low_px = pd.to_numeric(r.get("minPrice"), errors="coerce")
        vol = pd.to_numeric(r.get("volume"), errors="coerce")

        rows.append({
            "trade_date": trade_date,
            "symbol": sym,
            "asset_class": asset_class,
            "open": round(float(open_px), 2) if pd.notna(open_px) and open_px > 0 else round(float(close_px), 2),
            "high": round(float(high_px), 2) if pd.notna(high_px) and high_px > 0 else round(float(close_px), 2),
            "low": round(float(low_px), 2) if pd.notna(low_px) and low_px > 0 else round(float(close_px), 2),
            "close": round(float(close_px), 2),
            "volume": float(vol) if pd.notna(vol) else 0.0,
            "source": "BYMA_DAILY_API",
        })
    return pd.DataFrame(rows)


def transform_latest_to_silver() -> None:
    os.makedirs("data/silver", exist_ok=True)
    partitions = sorted(glob.glob(os.path.join("data", "bronze", "*")))
    if not partitions:
        print("[SILVER] No hay particiones Bronze para procesar.")
        return

    latest_dir = partitions[-1]
    trade_date = os.path.basename(latest_dir)

    eq_df = _parse_bronze_file(os.path.join(latest_dir, "leading_equity.json"), trade_date, "EQUITY")
    bond_df = _parse_bronze_file(os.path.join(latest_dir, "public_bonds.json"), trade_date, "BOND")
    daily_df = pd.concat([eq_df, bond_df], ignore_index=True)

    if daily_df.empty:
        print(f"[SILVER] Rueda sin datos nuevos para {trade_date} (fin de semana / feriado). Silver intacto.")
        return

    if os.path.exists(SILVER_PATH):
        existing_df = pd.read_parquet(SILVER_PATH)
        combined = pd.concat([existing_df, daily_df], ignore_index=True)
        # Idempotencia: si la fecha ya existía, prevalece el registro más reciente
        combined = combined.drop_duplicates(subset=["trade_date", "symbol"], keep="last")
    else:
        combined = daily_df.drop_duplicates(subset=["trade_date", "symbol"], keep="last")

    combined = combined.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
    combined.to_parquet(SILVER_PATH, index=False)
    print(f"[SILVER] Actualizado con {len(daily_df)} filas de {trade_date}. Total acumulado: {len(combined)} filas.")


if __name__ == "__main__":
    transform_latest_to_silver()