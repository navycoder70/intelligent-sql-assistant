"""Constrained Turkish analytics over a synthetic retail star schema."""

import io
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Literal

import httpx
import sqlglot
from conversation import router
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from openpyxl import Workbook
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlglot import exp

app = FastAPI(title="Mercek | Retail analytics", version="1.0")
app.include_router(router)
SERVER = os.getenv("SQL_SERVER")
ROLE = os.getenv("DATA_ROLE", "turkey")
DATABASE = Path(os.getenv("SAMPLE_DB", "retail.db"))
MODEL = os.getenv("OLLAMA_MODEL", "")
if ROLE not in ("turkey", "regional"):
    raise RuntimeError("Unknown data role")

STORES = [
    (1, "Ankara", "Türkiye", "Outlet"),
    (2, "İzmir", "Türkiye", "Outlet"),
    (3, "Bursa", "Türkiye", "Cadde"),
    (4, "Sofya", "Bulgaristan", "Outlet"),
    (5, "Varna", "Bulgaristan", "Cadde"),
]
CATEGORIES = ["Denim", "Outdoor", "Basic"]
METRICS = {"kapasite": "capacity", "satış": "sales", "stok": "stock"}
DIMENSIONS = {
    "mağaza": "s.store",
    "kategori": "f.category",
    "ülke": "s.country",
    "hafta": "f.week_no",
}
DDL = [
    "CREATE TABLE stores(id INT PRIMARY KEY, store NVARCHAR(40), country NVARCHAR(40), format NVARCHAR(20))",
    "CREATE TABLE weekly(store_id INT, week_no INT, category NVARCHAR(40), capacity INT, sales INT, stock INT, PRIMARY KEY (store_id,week_no,category))",
]


def facts():
    for store, *_ in STORES:
        for week in range(1, 53):
            for i, category in enumerate(CATEGORIES):
                cap = 200 + 40 * i + store * 12 + (week // 4) * (store + i - 2)
                sales = 80 + ((store * 7 + week * 3 + i * 11) % 47) + week // 3
                yield store, week, category, cap, sales, cap - sales + 30


def seed(conn, marker):
    cur = conn.cursor()
    for sql in DDL:
        cur.execute(sql)
    cur.executemany(
        "INSERT INTO stores VALUES (" + ",".join([marker] * 4) + ")", STORES
    )
    cur.executemany(
        "INSERT INTO weekly VALUES (" + ",".join([marker] * 6) + ")", list(facts())
    )
    conn.commit()


if not SERVER and not DATABASE.exists():
    with closing(sqlite3.connect(DATABASE)) as conn:
        seed(conn, "?")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=400)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: Literal["satış", "stok", "kapasite"]
    dimensions: list[Literal["ülke", "kategori", "mağaza", "hafta"]] = Field(
        min_length=1, max_length=2
    )
    weeks: int = Field(ge=1, le=52)
    country: Literal["Türkiye", "Bulgaristan"] | None = None
    outlet: bool = False


def parse(question):
    q = question.replace("İ", "i").lower()
    if MODEL:
        prompt = (
            "Soruyu perakende rapor planına çevir. stores: mağaza, ülke, format. weekly: hafta, kategori, kapasite, satış, stok. Varsayılan 12 hafta, kategori. "
            + question
        )
        try:
            result = httpx.post(
                os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/generate",
                json={
                    "model": MODEL,
                    "stream": False,
                    "prompt": prompt,
                    "format": Plan.model_json_schema(),
                },
                timeout=45,
            )
            result.raise_for_status()
            return Plan.model_validate_json(result.json()["response"])
        except (httpx.HTTPError, ValidationError, KeyError, ValueError) as exc:
            raise HTTPException(
                502, "Model geçerli bir rapor planı döndürmedi."
            ) from exc
    # Normalize point-of-sale and branch nouns before identifying measures.
    q = re.sub(r"\bsatış\s+nokta\w*", "mağaza", q)
    q = re.sub(r"\bşube\w*", "mağaza", q)
    metrics = [key for key in METRICS if key in q]
    weeks = re.search(r"(\d+)\s*haft", q)
    if len(metrics) != 1 or re.search(r"\b(ay|yıl|gün|ciro|kâr|ortalama|tahmin)\w*", q):
        raise HTTPException(
            422, "Tek ölçü seç: kapasite, satış veya stok. Dönemi hafta olarak belirt."
        )
    dims = [d for d in DIMENSIONS if d in q]
    if "kategori" in dims and "ülke" in dims:
        dims = ["ülke", "kategori"]
    elif (
        "hafta" in dims
        and len(dims) > 1
        and not re.search("hafta hafta|haftaya göre|haftalık trend", q)
    ):
        dims.remove("hafta")
    if len(dims) > 2:
        raise HTTPException(422, "En fazla iki kırılım seç.")
    try:
        return Plan(
            metric=metrics[0],
            weeks=int(weeks[1]) if weeks else 12,
            country="Türkiye"
            if "türkiye" in q
            else "Bulgaristan"
            if "bulgar" in q
            else None,
            outlet="outlet" in q,
            dimensions=dims or ["kategori"],
        )
    except ValidationError as exc:
        raise HTTPException(422, "1 ile 52 hafta arasında seçim yap.") from exc


def query(plan):
    if ROLE == "turkey" and plan.country == "Bulgaristan":
        raise HTTPException(403, "Bu çalışma alanı yalnızca Türkiye raporlarına açık.")
    country = "Türkiye" if ROLE == "turkey" else plan.country
    marker = "%s" if SERVER else "?"
    args = [53 - plan.weeks]
    filters = ["f.week_no >= " + marker]
    for col, value in [
        ("s.country", country),
        ("s.format", "Outlet" if plan.outlet else None),
    ]:
        if value:
            filters.append(col + " = " + marker)
            args.append(value)
    dimensions = ", ".join(dict.fromkeys(DIMENSIONS[d] for d in plan.dimensions))
    metric = "f." + METRICS[plan.metric]
    if "hafta" in plan.dimensions:
        first = last = f"SUM({metric})"
    else:
        first = f"SUM(CASE WHEN f.week_no={53 - plan.weeks} THEN {metric} ELSE 0 END)"
        last = f"SUM(CASE WHEN f.week_no=52 THEN {metric} ELSE 0 END)"
    sql = (
        f"SELECT {dimensions}, {first} AS initial_value, {last} AS final_value, SUM({metric}) AS period_sum "
        "FROM weekly f JOIN stores s ON f.store_id=s.id WHERE "
        + " AND ".join(filters)
        + f" GROUP BY {dimensions} ORDER BY {dimensions}"
    )
    parsed = sqlglot.parse(sql.replace(marker, "1"), read="tsql")
    if (
        len(parsed) != 1
        or not isinstance(parsed[0], exp.Select)
        or {t.name for t in parsed[0].find_all(exp.Table)} != {"weekly", "stores"}
    ):
        raise RuntimeError("Unexpected query shape")
    return sql, args, country


def connect():
    if SERVER:
        import pymssql

        return pymssql.connect(
            server=SERVER,
            database=os.environ["SQL_DATABASE"],
            user=os.environ["SQL_READER"],
            password=os.environ["SQL_PASSWORD"],
            timeout=5,
            login_timeout=5,
            read_only=True,
        )
    db = sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    deadline = time.monotonic() + 5
    db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
    return db


@app.post("/api/report")
def report(request: Question):
    start = time.perf_counter()
    plan = parse(request.question)
    sql, args, country = query(plan)
    with closing(connect()) as db:
        cur = db.cursor()
        cur.execute(sql, tuple(args))
        raw = cur.fetchmany(201)
    if len(raw) > 200:
        raise HTTPException(422, "200 satır sınırı aşıldı. Daha kısa bir dönem seç.")
    weekly = "hafta" in plan.dimensions
    rows = []
    for row in raw:
        initial, final, total = row[-3:]
        label = " · ".join(str(v) for v in row[:-3])
        if weekly:
            rows.append([label, final])
        else:
            values = [label, initial, final, final - initial]
            if plan.metric == "satış":
                values.append(total)
            rows.append(values)
    headings = (
        ["Kırılım", "Adet"] if weekly else ["Kırılım", "İlk hafta", "Son hafta", "Fark"]
    )
    if not weekly and plan.metric == "satış":
        headings.append("Dönem toplamı")
    value_index = len(headings) - 1
    note = "Eşleşen veri yok."
    if rows:
        top = max(rows, key=lambda r: r[value_index])
        note = f"{headings[value_index]} sütunundaki en yüksek değer {top[0]} için {top[value_index]} adet."
    scope = f"{country or 'Tüm ülkeler'} · {'Outlet' if plan.outlet else 'Tüm formatlar'} · {53 - plan.weeks}–52. haftalar"
    return dict(
        rows=rows,
        columns=headings,
        sql=sql,
        params=args,
        scope=scope,
        metric=plan.metric,
        description=note,
        chart="line" if weekly and len(plan.dimensions) == 1 else "bar",
        ms=round(1000 * (time.perf_counter() - start), 1),
        planner=MODEL or "Kural tabanlı",
        backend="SQL Server" if SERVER else "SQLite",
    )


@app.post("/api/excel")
def excel(request: Question):
    result = report(request)
    book = Workbook()
    sheet = book.active
    sheet.title = "Mercek"
    sheet.append([result["metric"], result["scope"]])
    sheet.append(result["columns"])
    for row in result["rows"]:
        sheet.append(row)
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = 32
    output = io.BytesIO()
    book.save(output)
    return Response(
        output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
