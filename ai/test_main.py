from io import BytesIO
import os
import sqlite3

os.environ.update(DATA_ROLE="turkey", OLLAMA_MODEL="", SQL_SERVER="")
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest
from main import app, connect

client = TestClient(app)
example = {
    "question": "Türkiye outlet mağazalarının son 12 haftalık kapasite değişimini ülke ve kategori bazında karşılaştır"
}


def test_change():
    result = client.post("/api/report", json=example).json()
    assert len(result["rows"]) == 3
    assert result["params"] == [41, "Türkiye", "Outlet"]
    assert result["rows"][0] == ["Türkiye · Basic", 626, 635, 9]
    assert result["rows"][1] == ["Türkiye · Denim", 426, 423, -3]


def test_readonly():
    with connect() as db, pytest.raises(sqlite3.OperationalError):
        db.execute("DELETE FROM stores")


def test_scope():
    for q, code in [("Bulgaristan satış", 403), ("53 hafta stok", 422), ("sil", 422)]:
        assert client.post("/api/report", json={"question": q}).status_code == code


def test_excel():
    output = client.post("/api/excel", json=example)
    assert load_workbook(BytesIO(output.content)).active["D3"].value == 9


def test_series():
    data = client.post("/api/report", json={"question": "Son 6 hafta satış"}).json()
    assert len(data["rows"]) == 6 and data["chart"] == "line"
