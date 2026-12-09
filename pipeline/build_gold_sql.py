import os
import duckdb

SILVER_PATH = "data/silver/market_prices.parquet"
GOLD_DB_PATH = "data/gold/byma_dw.duckdb"


def build_gold_layer() -> None:
    if not os.path.exists(SILVER_PATH):
        raise FileNotFoundError(f"No existe la capa Silver en {SILVER_PATH}")

    os.makedirs("data/gold", exist_ok=True)
    con = duckdb.connect(GOLD_DB_PATH)

    # 1. Cargar capa Silver como tabla base limpia en DuckDB
    con.execute(f"""
        CREATE OR REPLACE TABLE silver_prices AS
        SELECT
            CAST(trade_date AS DATE) AS trade_date,
            symbol,
            asset_class,
            open,
            high,
            low,
            close,
            volume,
            source
        FROM read_parquet('{SILVER_PATH}')
        ORDER BY symbol, trade_date;
    """)

    # 2. Capa Gold: Indicadores Técnicos mediante CTEs y Window Functions en SQL
    con.execute("""
        CREATE OR REPLACE TABLE gold_technical_indicators AS
        WITH price_lags AS (
            SELECT
                *,
                LAG(close) OVER (PARTITION BY symbol ORDER BY trade_date) AS prev_close,
                ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date) AS rn
            FROM silver_prices
        ),
        returns_and_gains AS (
            SELECT
                *,
                CASE
                    WHEN prev_close > 0 THEN ROUND(((close / prev_close) - 1) * 100, 2)
                    ELSE 0.0
                END AS daily_return_pct,
                CASE
                    WHEN prev_close > 0 AND close > 0 THEN LN(close / prev_close)
                    ELSE 0.0
                END AS log_return,
                CASE WHEN close > prev_close THEN close - prev_close ELSE 0.0 END AS gain,
                CASE WHEN close < prev_close THEN prev_close - close ELSE 0.0 END AS loss
            FROM price_lags
        ),
        window_metrics AS (
            SELECT
                trade_date,
                symbol,
                asset_class,
                open,
                high,
                low,
                close,
                volume,
                source,
                daily_return_pct,
                ROUND(AVG(close) OVER (
                    PARTITION BY symbol ORDER BY trade_date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                ), 2) AS sma_20,
                ROUND(AVG(close) OVER (
                    PARTITION BY symbol ORDER BY trade_date ROWS BETWEEN 49 PRECEDING AND CURRENT ROW
                ), 2) AS sma_50,
                ROUND(STDDEV_SAMP(close) OVER (
                    PARTITION BY symbol ORDER BY trade_date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                ), 2) AS std_20,
                ROUND(STDDEV_SAMP(log_return) OVER (
                    PARTITION BY symbol ORDER BY trade_date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                ) * SQRT(252) * 100, 2) AS annualized_vol_20d_pct,
                AVG(gain) OVER (
                    PARTITION BY symbol ORDER BY trade_date ROWS BETWEEN 13 PRECEDING AND CURRENT ROW
                ) AS avg_gain_14,
                AVG(loss) OVER (
                    PARTITION BY symbol ORDER BY trade_date ROWS BETWEEN 13 PRECEDING AND CURRENT ROW
                ) AS avg_loss_14
            FROM returns_and_gains
        )
        SELECT
            trade_date,
            symbol,
            asset_class,
            open,
            high,
            low,
            close,
            volume,
            source,
            daily_return_pct,
            sma_20,
            sma_50,
            ROUND(sma_20 + (2 * COALESCE(std_20, 0)), 2) AS bb_upper,
            ROUND(sma_20 - (2 * COALESCE(std_20, 0)), 2) AS bb_lower,
            annualized_vol_20d_pct,
            CASE
                WHEN avg_loss_14 = 0 AND avg_gain_14 = 0 THEN 50.0
                WHEN avg_loss_14 = 0 THEN 100.0
                ELSE ROUND(100.0 - (100.0 / (1.0 + (avg_gain_14 / avg_loss_14))), 2)
            END AS rsi_14
        FROM window_metrics
        ORDER BY symbol, trade_date;
    """)

    # 3. Vista / Tabla Snapshot del último cierre por activo con señales técnicas
    con.execute("""
        CREATE OR REPLACE TABLE gold_latest_snapshot AS
        WITH ranked AS (
            SELECT
                *,
                ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS recency_rank
            FROM gold_technical_indicators
        )
        SELECT
            trade_date,
            symbol,
            asset_class,
            close,
            daily_return_pct,
            sma_20,
            sma_50,
            bb_upper,
            bb_lower,
            rsi_14,
            annualized_vol_20d_pct,
            volume,
            source,
            CASE
                WHEN rsi_14 >= 70 THEN '🔴 Sobrecompra (RSI >= 70)'
                WHEN rsi_14 <= 30 THEN '🟢 Sobreventa (RSI <= 30)'
                WHEN close > sma_20 AND sma_20 > sma_50 THEN '📈 Tendencia Alcista (Precio > SMA20 > SMA50)'
                WHEN close < sma_20 AND sma_20 < sma_50 THEN '📉 Tendencia Bajista (Precio < SMA20 < SMA50)'
                ELSE '⚪ Rango / Consolidación'
            END AS technical_signal
        FROM ranked
        WHERE recency_rank = 1
        ORDER BY volume DESC;
    """)

    total_rows = con.execute("SELECT COUNT(*) FROM gold_technical_indicators").fetchone()[0]
    latest_dt = con.execute("SELECT MAX(trade_date) FROM gold_latest_snapshot").fetchone()[0]
    con.close()
    print(f"[GOLD] Data Warehouse DuckDB actualizado en {GOLD_DB_PATH}: {total_rows} filas | Última rueda: {latest_dt}.")


if __name__ == "__main__":
    build_gold_layer()