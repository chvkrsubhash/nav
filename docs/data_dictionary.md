# Data Dictionary

## Source CSV (`amfi_nav_master.csv`)
| Column | Type | Description |
|---|---|---|
| `scheme_code` | BIGINT | Primary unique AMFI scheme identifier |
| `date` | DATE | Historical NAV observation date |
| `nav` | DOUBLE | Original reported Net Asset Value |
| `scheme_name` | VARCHAR | Mutual fund scheme name |
| `isin` | VARCHAR | ISIN identifier (nullable) |
| `source` | VARCHAR | Original data source tag |

## Processed Parquet (`data/processed/nav_history.parquet`)
Includes `scheme_code`, `date`, `nav` (original), `adjusted_nav` (analytical), `scheme_name`, `isin`, `source`. Sorted by `(scheme_code, date)` with ZSTD compression.

## Precomputed Summary (`data/processed/scheme_summary.parquet`)
Stores one row per `scheme_code` with `fund_house`, `plan_type` (`Direct`/`Regular`/`Unknown`), `investment_option` (`Growth`/`IDCW`/`Unknown`), `reference_type`, `reference_category`, `first_nav_date`, `latest_nav_date`, `latest_nav`, `total_observations`, `history_years`, `is_stale`, `ret_1m`, `ret_3m`, `ret_6m`, `ret_1y`, `cagr_3y`, `cagr_5y`, `cagr_10y`, `ann_volatility`, and `max_drawdown`.

