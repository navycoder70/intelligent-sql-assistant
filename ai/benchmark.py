"""Use integer aggregates from independent Python grouping as a result oracle."""
import json
import os
from pathlib import Path
from time import perf_counter
import tempfile
from fastapi.testclient import TestClient

with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(DATA_ROLE="turkey",OLLAMA_MODEL="",SQL_SERVER="",SAMPLE_DB=str(Path(tmp)/"test.db"))
    from main import app, facts, STORES
    client = TestClient(app)
    rows = list(facts())
    traces = []
    for col,metric in enumerate(["kapasite","satış","stok"],3):
        for period in (2,4,8,12,24,52):
            for dimension in ("kategori","mağaza"):
                for outlet in (False,True):
                    query = f"Türkiye {'outlet' if outlet else ''} son {period} hafta {dimension} bazında {metric}"
                    expected = {}
                    for row in rows:
                        store,week,cat = row[:3]
                        _,name,country,fmt = STORES[store-1]
                        if country!="Türkiye" or week<53-period or (outlet and fmt!="Outlet"):
                            continue
                        label = name if dimension=="mağaza" else cat
                        result = expected.setdefault(label,[0,0,0])
                        result[0] += row[col]*(week==53-period)
                        result[1] += row[col]*(week==52)
                        result[2] += row[col]
                    oracle = sorted([[k,a,b,b-a]+([total] if col==4 else []) for k,(a,b,total) in expected.items()])
                    start = perf_counter()
                    reply = client.post("/api/report",json={"question":query})
                    ms = (perf_counter()-start)*1000
                    result = reply.json()
                    traces.append(dict(question=query,ms=round(ms,3),correct=sorted(result["rows"])==oracle,
                                       sql=result["sql"],params=result["params"],rows=result["rows"]))
    out=dict(total=len(traces),passed=sum(r["correct"] for r in traces),
             p95=sorted(r["ms"] for r in traces)[68])
    print(out)
    Path("sql-results.json").write_text(json.dumps({**out,"traces":traces},ensure_ascii=False,indent=2),encoding="utf8")
    assert out["passed"]==72
