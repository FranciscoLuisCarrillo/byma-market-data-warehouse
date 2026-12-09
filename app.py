import os
import duckdb
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots

GOLD_DB_PATH = "data/gold/byma_dw.duckdb"

st.set_page_config(
    page_title="BYMA Market Data Warehouse & SQL Analytics",
    page_icon="🏛️",
    layout="wide",
)

st.title("🏛️ BYMA Market Data Warehouse (Medallion + DuckDB)")
st.caption(
    "Arquitectura Medallion (Bronze → Silver Parquet → Gold DuckDB) con backfill histórico y actualización diaria automatizada desde BYMA Data APIs."
)

if not os.path.exists(GOLD_DB_PATH):
    st.error("No se encontró `data/gold/byma_dw.duckdb`. Ejecutá primero `python -m pipeline.build_gold_sql`.")
    st.stop()


@st.cache_data(ttl=60)
def query_dw(sql: str) -> pd.DataFrame:
    con = duckdb.connect(GOLD_DB_PATH, read_only=True)
    df = con.execute(sql).df()
    con.close()
    return df


# --- MÉTRICAS DEL DATA WAREHOUSE ---
stats = query_dw("""
    SELECT
        COUNT(*) AS total_rows,
        COUNT(DISTINCT symbol) AS total_symbols,
        MIN(trade_date) AS min_date,
        MAX(trade_date) AS max_date,
        SUM(CASE WHEN source = 'BYMA_DAILY_API' THEN 1 ELSE 0 END) AS api_rows
    FROM gold_technical_indicators
""").iloc[0]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Registros en Gold (DuckDB)", f"{int(stats['total_rows']):,}")
c2.metric("Activos Monitoreados", int(stats["total_symbols"]))
c3.metric("Ventana Histórica", f"{stats['min_date']} → {stats['max_date']}")
c4.metric("Ingestas BYMA API en Vivo", int(stats["api_rows"]))

st.divider()

tab1, tab2, tab3 = st.tabs([
    "📊 Snapshot Técnico & Señales",
    "📈 Análisis Técnico por Activo (Bollinger + RSI)",
    "💻 Consola SQL (DuckDB)",
])

with tab1:
    snapshot_df = query_dw("SELECT * FROM gold_latest_snapshot")
    col_f1, col_f2 = st.columns([1, 2])
    with col_f1:
        asset_filter = st.multiselect(
            "Clase de Activo",
            options=snapshot_df["asset_class"].unique().tolist(),
            default=snapshot_df["asset_class"].unique().tolist(),
        )
    with col_f2:
        sig_filter = st.multiselect(
            "Filtrar por Señal Técnica",
            options=snapshot_df["technical_signal"].unique().tolist(),
            default=[],
            placeholder="Todas las señales",
        )

    view_df = snapshot_df[snapshot_df["asset_class"].isin(asset_filter)].copy()
    if sig_filter:
        view_df = view_df[view_df["technical_signal"].isin(sig_filter)]

    st.dataframe(
        view_df.rename(columns={
            "trade_date": "Fecha",
            "symbol": "Ticker",
            "asset_class": "Clase",
            "close": "Cierre ($)",
            "daily_return_pct": "Var %",
            "sma_20": "SMA 20",
            "sma_50": "SMA 50",
            "bb_upper": "BB Sup",
            "bb_lower": "BB Inf",
            "rsi_14": "RSI (14)",
            "annualized_vol_20d_pct": "Volatilidad 20d (%)",
            "volume": "Volumen",
            "source": "Origen",
            "technical_signal": "Señal SQL",
        }),
        use_container_width=True,
        hide_index=True,
    )

with tab2:
    symbols = query_dw("SELECT DISTINCT symbol FROM gold_technical_indicators ORDER BY symbol")["symbol"].tolist()
    default_idx = symbols.index("GGAL") if "GGAL" in symbols else 0
    selected_sym = st.selectbox("Seleccionar Instrumento", symbols, index=default_idx)

    hist_df = query_dw(f"""
        SELECT *
        FROM gold_technical_indicators
        WHERE symbol = '{selected_sym}'
        ORDER BY trade_date
    """)

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True,
        vertical_spacing=0.08, row_heights=[0.7, 0.3],
        subplot_titles=(f"{selected_sym} — Precio, SMA 20/50 y Bandas de Bollinger", "RSI (14 ruedas)"),
    )

    fig.add_trace(go.Scatter(x=hist_df["trade_date"], y=hist_df["bb_upper"], name="BB Superior", line=dict(color="rgba(148,163,184,0.4)", dash="dot")), row=1, col=1)
    fig.add_trace(go.Scatter(x=hist_df["trade_date"], y=hist_df["bb_lower"], name="BB Inferior", line=dict(color="rgba(148,163,184,0.4)", dash="dot"), fill="tonexty", fillcolor="rgba(148,163,184,0.08)"), row=1, col=1)
    fig.add_trace(go.Scatter(x=hist_df["trade_date"], y=hist_df["close"], name="Cierre", line=dict(color="#38bdf8", width=2.5)), row=1, col=1)
    fig.add_trace(go.Scatter(x=hist_df["trade_date"], y=hist_df["sma_20"], name="SMA 20", line=dict(color="#facc15", width=1.5)), row=1, col=1)
    fig.add_trace(go.Scatter(x=hist_df["trade_date"], y=hist_df["sma_50"], name="SMA 50", line=dict(color="#f472b6", width=1.5)), row=1, col=1)

    fig.add_trace(go.Scatter(x=hist_df["trade_date"], y=hist_df["rsi_14"], name="RSI 14", line=dict(color="#a78bfa", width=2)), row=2, col=1)
    fig.add_hline(y=70, line_dash="dash", line_color="red", row=2, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="green", row=2, col=1)

    fig.update_layout(height=620, template="plotly_dark", hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)

with tab3:
    st.markdown("Ejecutá consultas SQL directas sobre el Data Warehouse (`gold_technical_indicators`, `gold_latest_snapshot`, `silver_prices`):")
    default_query = """SELECT
    symbol,
    trade_date,
    close,
    sma_20,
    rsi_14,
    annualized_vol_20d_pct,
    technical_signal
FROM gold_latest_snapshot
WHERE asset_class = 'EQUITY'
ORDER BY rsi_14 DESC
LIMIT 10;"""
    user_sql = st.text_area("Consulta SQL DuckDB", value=default_query, height=160)
    if st.button("▶️ Ejecutar Query", type="primary"):
        try:
            res_df = query_dw(user_sql)
            st.dataframe(res_df, use_container_width=True, hide_index=True)
        except Exception as e:
            st.error(f"Error de sintaxis SQL: {e}")