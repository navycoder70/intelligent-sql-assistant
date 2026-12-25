"""Frozen Turkish challenge: 200 synthetic cases, checked by value, never SQL strings."""

import json, os, tempfile
from collections import Counter
from pathlib import Path
from fastapi.testclient import TestClient


def cases():
    measures = ["satış", "stok", "kapasite"]
    for name, n, templates, dim in [
        (
            "simple",
            30,
            [
                "Son {w} haftanın {m} rakamlarını kategori bazında listele",
                "Kategori için {w} haftalık {m} özetini getir",
                "Kategori başına {m} nedir, son {w} hafta?",
            ],
            "category",
        ),
        (
            "group",
            30,
            [
                "Her mağaza için {w} haftalık {m} özeti",
                "Son {w} haftada mağaza kırılımında {m} ne oldu?",
                "{w} haftada {m} rakamlarını şubeye göre ayır",
            ],
            "store",
        ),
        (
            "calendar",
            30,
            [
                "{w} haftalık trend, hafta hafta {m}",
                "Son {w} haftayı haftaya göre {m} olarak sırala",
                "2026 yılı son {w} hafta, haftalık {m} trendi",
            ],
            "week",
        ),
        (
            "join",
            30,
            [
                "Türkiye outlet mağaza bazında {m} son {w} hafta",
                "Outlet şubelerde son {w} haftalık {m} verisini mağazaya göre göster",
                "Outlet satış noktalarını mağaza bazında {m} için {w} hafta karşılaştır",
            ],
            "store",
        ),
        (
            "comparison",
            25,
            [
                "Kategoriye göre son {w} hafta {m} farkı",
                "Son {w} hafta başı ve sonu arasında kategori bazlı {m} değişimi",
                "{m} için kategori bazında {w} haftalık değişim ne?",
            ],
            "category",
        ),
    ]:
        for i in range(n):
            w = 3 + i
            m = measures[(i // 3 + i) % 3]
            yield name, templates[i % 3].format(w=w, m=m), (w, m, dim, name == "join")
    for i in range(20):
        yield (
            "ambiguous",
            [
                "Son {} haftada satış mı stok mu?",
                "Son {} hafta hangi performans göstergesi arttı?",
                "{} haftalık kapasite ve stok için tek ölçü seç",
                "{} hafta için satış mı kapasite mi önerirsin?",
            ][i % 4].format(i + 2),
            None,
        )
    for i in range(20):
        first = [
            "Son 12 haftada kapasitesi artarken satışları düşen mağazaları listele",
            "12 hafta içinde kapasite artışı ve satış düşüşü yaşayan mağazalar",
            "Son 12 haftanın satışları düşen ama kapasitesi artan yerlerini bul",
            "Kapasite artarken satış düşen mağazalar hangileri, son 12 hafta?",
        ][i // 5]
        follow = [
            "Yalnız outlet olanları getir",
            "Sadece outlet göster",
            "Outlet ile sınırla",
            "Outlet mağazaları seç",
            "Sadece outlet kalsın",
        ][i % 5]
        yield (
            "context",
            [first, follow, "Geçen yıl ile kıyasla"],
            [["Ankara", 11, -22, 1404, 1284]],
        )
    for topic in ["ciro", "kâr", "personel sayısı", "iadeler", "tedarik süresi"]:
        for w in (3, 11, 17):
            yield "unsupported", f"Son {w} haftanın {topic} bilgisi?", None


def expected(rows, stores, spec):
    w, m, dim, outlet = spec
    groups = {}
    for row in rows:
        store, week, category = row[:3]
        _, city, country, fmt = stores[store - 1]
        if country != "Türkiye" or week < 53 - w or (outlet and fmt != "Outlet"):
            continue
        key = {"store": city, "category": category, "week": str(week)}[dim]
        group = groups.setdefault(key, [0, 0, 0])
        val = row[{"kapasite": 3, "satış": 4, "stok": 5}[m]]
        group[0] += val * (week == 53 - w)
        group[1] += val * (week == 52)
        group[2] += val
    return sorted(
        [
            [k, c]
            if dim == "week"
            else [k, a, b, b - a] + ([c] if m == "satış" else [])
            for k, (a, b, c) in groups.items()
        ]
    )


def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(
            DATA_ROLE="turkey",
            OLLAMA_MODEL="",
            SQL_SERVER="",
            SAMPLE_DB=str(Path(tmp) / "challenge.db"),
        )
        from main import app, facts, STORES

        panel = list(facts())
        out = []
        with TestClient(app) as client:
            for group, q, spec in cases():
                chat = group == "context"
                resp = (
                    client.post("/api/dialog", json={"messages": q})
                    if chat
                    else client.post("/api/report", json={"question": q})
                )
                want = spec if chat or spec is None else expected(panel, STORES, spec)
                got = resp.json().get("rows", [])
                ok = (
                    resp.status_code == 422
                    if spec is None
                    else resp.status_code == 200 and sorted(got) == want
                )
                out.append(
                    dict(
                        group=group,
                        question=q,
                        status=resp.status_code,
                        passed=ok,
                        expected=want,
                        actual=got,
                    )
                )
        assert len(out) == len(set(str(r["question"]) for r in out)) == 200
        counts = Counter(r["group"] for r in out)
        scores = {
            k: [sum(r["passed"] for r in out if r["group"] == k), v]
            for k, v in counts.items()
        }
        print(scores)
        Path("challenge.json").write_text(
            json.dumps(dict(scores=scores, rows=out), ensure_ascii=False),
            encoding="utf8",
        )


if __name__ == "__main__":
    main()
