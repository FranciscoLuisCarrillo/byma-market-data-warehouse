# 🏛️ BYMA Market Data Warehouse & Automated SQL Pipeline
[![Probar App en Vivo](https://img.shields.io/badge/🚀_Demo_en_Vivo-Streamlit_Cloud-FF4B4B?style=for-the-badge)](https://byma-data-warehouse.streamlit.app)

Data Warehouse financiero automatizado del mercado argentino construido bajo **Arquitectura Medallion (`Bronze` → `Silver` → `Gold`)**, con orquestación diaria en **GitHub Actions**, almacenamiento columnar en **Parquet / DuckDB** e indicadores técnicos calculados mediante **SQL analítico avanzado**.

<code>Python 3.11+</code> <code>DuckDB & SQL</code> <code>Apache Parquet</code> <code>GitHub Actions</code> <code>Pandas</code> <code>Streamlit</code>

![Warehouse Preview](docs/warehouse_preview.png)

## 🏗️ Arquitectura Medallion & Flujo de Datos

![Arquitectura Medallion y Pipeline Automatizado](docs/architecture_flow.png)

1. **Historical Backfill (`pipeline/backfill_history.py`):** Ingesta inicial de 90 días de historia real del Panel Líder argentino (`yfinance`), normalizada al esquema estándar de BYMA (`source = 'BACKFILL_HIST'`).
2. **Bronze Layer (`data/bronze/YYYY-MM-DD/`):** Extracción diaria automatizada vía `POST` contra los endpoints públicos de **BYMA Data**, almacenando payloads JSON crudos particionados por fecha.
3. **Silver Layer (`data/silver/market_prices.parquet`):** Limpieza, tipado estricto, filtrado de liquidación `T+1` y carga idempotente (*Upsert* por clave compuesta `trade_date + symbol`) para evitar duplicados ante re-ejecuciones.
4. **Gold Layer (`data/gold/byma_dw.duckdb`):** Motor analítico en **DuckDB** que calcula mediante *CTEs* y *Window Functions* en SQL:
   * Retorno diario (%) y retorno logarítmico (`LN(close / prev_close)`).
   * **SMA 20**, **SMA 50** y **Bandas de Bollinger** (`SMA 20 ± 2σ`).
   * **Volatilidad Histórica Anualizada** (ventana móvil de 20 ruedas).
   * **RSI (14 ruedas)** y clasificación automática de señales técnicas.
5. **Orquestación (`daily_etl.yml`):** Workflow programado en GitHub Actions (`cron: 15 21 * * 1-5`, post-cierre de rueda BYMA) que ejecuta el pipeline completo y versiona los datos actualizados.

## 🔌 Fuentes de Datos & Endpoints Utilizados

El conector diario (`pipeline/extract_bronze.py`) consulta vía `POST` (JSON) la API pública de **BYMA Data** (`https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free`):

| Origen / Endpoint | Instrumentos | Rol en el Pipeline |
| :--- | :--- | :--- |
| **`POST /leading-equity`** *(BYMA Data)* | Acciones del Panel Líder (`GGAL`, `YPFD`, `PAMP`, `BMA`, `TGSU2`, etc.) | Ingesta incremental diaria (`T+1`) de precios OHLC y volumen operado al cierre de rueda. |
| **`POST /public-bonds`** *(BYMA Data)* | Bonos Soberanos en ARS (`AL30`, `GD30`, `AL29`, `GD35`, `AE38`) | Ingesta incremental diaria (`T+1`) de cierres y volumen de renta fija local. |
| **`yfinance` (`.BA`)** *(Backfill Inicial)* | 18 acciones líderes de BYMA (ventana histórica de 90 días) | Semilla histórica inicial (`BACKFILL_HIST`) para habilitar ventanas móviles de 20 y 50 ruedas desde el día 1. |

## 🚀 Ejecución Local
```bash
git clone [https://github.com/FranciscoLuisCarrillo/byma-market-data-warehouse.git](https://github.com/FranciscoLuisCarrillo/byma-market-data-warehouse.git)
cd byma-market-data-warehouse
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1. Seed histórico inicial (opcional, ya incluido en data/silver)
python -m pipeline.backfill_history

# 2. Ejecución incremental diaria (Bronze -> Silver -> Gold)
python -m pipeline.extract_bronze
python -m pipeline.transform_silver
python -m pipeline.build_gold_sql

# 3. Levantar explorador visual y consola SQL
streamlit run app.py
```
