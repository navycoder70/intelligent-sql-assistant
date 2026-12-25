"""Stateless, bounded follow-up queries on a separate synthetic two-year panel."""
from contextlib import closing
import sqlite3
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter()


class Turns(BaseModel):
    messages: list[str] = Field(min_length=1,max_length=3)


def panel():
    for store,fmt,delta in [("Ankara","Outlet",-2),("İzmir","Outlet",2),("Bursa","Cadde",-3)]:
        for year in (2025,2026):
            for week in range(1,53):
                yield store,fmt,year,week,150+week+5*(year-2025),200+delta*week+10*(year-2025)


@router.post("/api/dialog")
def dialog(body:Turns):
    messages = [s.replace("İ","i").lower() for s in body.messages]
    if not all(x in messages[0] for x in ("kapasite","satış","12 hafta","art","düş")):
        raise HTTPException(422,"12 haftalık kapasite ve satış karşılaştırması bekleniyor.")
    outlet = history = False
    for text in messages[1:]:
        if "outlet" in text:
            outlet = True
        elif "geçen yıl" in text:
            history = True
        else:
            raise HTTPException(422,"Outlet veya geçen yıl filtresi bekleniyor.")
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE series(store,format,year,week,capacity,sales)")
        db.executemany("INSERT INTO series VALUES(?,?,?,?,?,?)",panel())
        sql = """WITH delta AS (
        SELECT store,year,
        SUM(CASE week WHEN 52 THEN capacity ELSE -capacity END) AS growth,
        SUM(CASE week WHEN 52 THEN sales ELSE -sales END) AS change,
        SUM(sales) AS endpoints
        FROM series WHERE week IN (41,52) AND (?=0 OR format='Outlet')
        GROUP BY store,year)
        SELECT d.store,d.growth,d.change,
        (SELECT SUM(sales) FROM series WHERE store=d.store AND year=2026 AND week>=41),
        CASE WHEN ? THEN (SELECT SUM(sales) FROM series WHERE store=d.store AND year=2025 AND week>=41) END
        FROM delta d WHERE d.year=2026 AND d.growth>0 AND d.change<0 ORDER BY d.store"""
        rows = db.execute(sql,(outlet, history)).fetchall()
    return dict(rows=rows,outlet=outlet,history=history,sql=sql,period=[41,52],chart="bar")
