import os
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta

SILVER_PATH = "data/silver/market_prices.parquet"

LEADING_TICKERS = [
    "GGAL", "YPFD", "PAMP", "BMA", "TGSU2", "CEPU",
    "EDN", "TXAR", "ALUA", "SUPV", "COME", "LOMA",
    "BBAR", "CRES", "MIRG", "TECO2", "TRAN", "VALO"
]


def run_backfill(days: int = 95) -> None:
    os.makedirs("data/silver", exist_ok=True)
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days)

    ba_symbols = [f"{t}.BA" for t in LEADING_TICKERS]
    print(f"Descargando histórico de {len(ba_symbols)} activos desde {start_date.date()}...")

    raw = yf.download(
        tickers=ba_symbols,
        start=start_date.strftime("%Y-%m-%d"),
        end=end_date.strftime("%Y-%m-%d"),
        group_by="ticker",
        auto_adjust=False,
        progress=False,
    )

    records = []
    for ticker in LEADING_TICKERS:
        ba_sym = f"{ticker}.BA"
        if ba_sym not in raw.columns.get_level_values(0):
            continue
        df_t = raw[ba_sym].dropna(subset=["Close"]).reset_index()
        for _, row in df_t.iterrows():
            trade_dt = pd.to_datetime(row["Date"]).strftime("%Y-%m-%d")
            close_px = float(row["Close"])
            if close_px <= 0:
                continue
            records.append({
                "trade_date": trade_dt,
                "symbol": ticker,
                "asset_class": "EQUITY",
                "open": round(float(row["Open"]), 2) if pd.notna(row["Open"]) else close_px,
                "high": round(float(row["High"]), 2) if pd.notna(row["High"]) else close_px,
                "low": round(float(row["Low"]), 2) if pd.notna(row["Low"]) else close_px,
                "close": round(close_px, 2),
                "volume": float(row["Volume"]) if pd.notna(row["Volume"]) else 0.0,
                "source": "BACKFILL_HIST",
            })

    new_df = pd.DataFrame(records)
    if new_df.empty:
        raise RuntimeError("No se pudieron descargar datos históricos desde Yahoo Finance.")

    # Si ya existe Silver, combinamos con idempotencia (priorizando BYMA_DAILY_API si ya existe esa fecha)
    if os.path.exists(SILVER_PATH):
        existing_df = pd.read_parquet(SILVER_PATH)
        combined = pd.concat([new_df, existing_df], ignore_index=True)
        combined = combined.drop_duplicates(subset=["trade_date", "symbol"], keep="last")
    else:
        combined = new_df.drop_duplicates(subset=["trade_date", "symbol"], keep="last")

    combined = combined.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
    combined.to_parquet(SILVER_PATH, index=False)
    print(f"Backfill completado: {len(combined)} registros totales guardados en {SILVER_PATH}.")


if __name__ == "__main__":
    run_backfill()