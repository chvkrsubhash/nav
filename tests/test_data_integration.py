"""Automated tests for Data Integration, Index Quarantine, Category Aggregation & PDF Exports."""

import duckdb
from app import app
from config import (
    BENCHMARK_MAPPING_PARQUET_PATH,
    CATEGORY_RETURNS_PARQUET_PATH,
    INDEX_MASTER_PARQUET_PATH,
    QUARANTINE_DIR,
    SCHEME_METADATA_PARQUET_PATH,
    SCHEME_SUMMARY_PARQUET_PATH,
)
from database.metadata_queries import get_enriched_scheme_metadata, list_validated_indices
from services.market_analytics import compute_actual_category_heatmap, compute_validated_indices_overview


def test_index_quarantine_and_pri_classification():
    assert INDEX_MASTER_PARQUET_PATH.exists()
    indices = list_validated_indices()
    ids = {i["index_id"] for i in indices}
    names = {i["index_name"] for i in indices}
    assert len(indices) == 18
    assert "^NSMIDCP" not in ids  # Nifty Next 50 unverified ticker quarantined
    assert "^CNXMEDIA" not in ids  # Nifty Media insufficient observations quarantined
    assert "Nifty Next 50" not in names
    assert "Nifty Media" not in names
    assert all(i["index_type"] == "PRI" for i in indices)

    q_pq = QUARANTINE_DIR / "quarantined_indices.parquet"
    assert q_pq.exists()
    c = duckdb.connect(":memory:")
    q_ids = {r[0] for r in c.execute(f"SELECT DISTINCT index_id FROM read_parquet('{str(q_pq).replace(chr(92), '/')}')").fetchall()}
    assert "^NSMIDCP" in q_ids and "^CNXMEDIA" in q_ids


def test_metadata_join_does_not_multiply_rows():
    c = duckdb.connect(":memory:")
    sum_cnt = c.execute(f"SELECT COUNT(*) FROM read_parquet('{str(SCHEME_SUMMARY_PARQUET_PATH).replace(chr(92), '/')}')").fetchone()[0]
    meta_cnt = c.execute(f"SELECT COUNT(*) FROM read_parquet('{str(SCHEME_METADATA_PARQUET_PATH).replace(chr(92), '/')}')").fetchone()[0]
    assert meta_cnt == sum_cnt

    enr = get_enriched_scheme_metadata(101314)
    assert enr is not None
    assert "benchmark_availability_note" in enr


def test_actual_category_aggregation_and_plan_separation():
    assert CATEGORY_RETURNS_PARQUET_PATH.exists()
    assert BENCHMARK_MAPPING_PARQUET_PATH.exists()

    direct_hm = compute_actual_category_heatmap(plan_mode="Direct", metric="equal_weighted", start_year=2022, end_year=2025)
    reg_hm = compute_actual_category_heatmap(plan_mode="Regular", metric="median", start_year=2022, end_year=2025)
    assert direct_hm["mode"] == "actual_category"
    assert direct_hm["plan_mode"] == "Direct"
    assert reg_hm["plan_mode"] == "Regular"
    assert len(direct_hm["categories"]) > 10
    assert "Historical category changes may not be fully represented" in direct_hm["methodology_note"]


def test_upgraded_apis_and_pdf_exports():
    client = app.test_client()

    # Market overview with validated PRI indices
    rm = client.get("/api/market?duration=1Y")
    assert rm.status_code == 200
    vi = rm.get_json().get("validated_indices", {})
    assert vi.get("available") is True
    assert len(vi.get("indices", [])) == 18

    # Heatmap in actual_category mode
    rh = client.post("/api/heatmap", json={"mode": "actual_category", "plan_mode": "Direct", "metric": "equal_weighted", "start_year": 2023})
    assert rh.status_code == 200
    assert rh.get_json()["mode"] == "actual_category"

    # Comparison with PRI index + PDF export
    rc = client.post("/api/compare", json={"scheme_codes": [101209, 100476], "index_id": "^NSEI", "duration": "3Y"})
    assert rc.status_code == 200
    cdata = rc.get_json()
    assert cdata["pri_warning"] is True
    rpdf = client.post("/api/compare/export/pdf", json=cdata)
    assert rpdf.status_code == 200
    assert rpdf.data[:4] == b"%PDF"

    # Monte Carlo PDF export without rerunning
    rmc = client.post("/api/monte-carlo", json={"scheme_code": 101314, "initial_investment": 100000, "years": 5, "num_paths": 1000, "seed": 42})
    assert rmc.status_code == 200
    rmcpdf = client.post("/api/monte-carlo/export/pdf", json=rmc.get_json())
    assert rmcpdf.status_code == 200
    assert rmcpdf.data[:4] == b"%PDF"

