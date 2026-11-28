"""Tests for Fund Not Found popup modal and Report to Admin page."""

from app import app


def test_report_page_and_submission():
    client = app.test_client()
    r = client.get("/report?type=Fund%20not%20found&q=XYZ%20Test%20Fund")
    assert r.status_code == 200
    html = r.data.decode("utf-8")
    assert "Fund not found" in html
    assert "Calculation are wrong" in html
    assert "New feature / Bug from website" in html
    assert "fundNotFoundModal" in html

    for rtype in ("Fund not found", "Calculation are wrong", "New feature / Bug from website"):
        res = client.post("/api/report", json={
            "report_type": rtype,
            "page": "Compare Funds",
            "fund_query": "XYZ Test Fund",
            "details": f"Automated test for {rtype}",
        })
        assert res.status_code == 200
        data = res.get_json()
        assert data["status"] == "ok"
        assert data["report_id"].startswith("VKR-")

