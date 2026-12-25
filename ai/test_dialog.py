from fastapi.testclient import TestClient
from main import app


def test_context():
    turns=["Son 12 haftada kapasitesi artmasına rağmen satışları düşen mağazaları getir.",
           "Sadece outlet mağazalarını göster.","Bunları geçen yılın aynı dönemiyle karşılaştır."]
    client=TestClient(app)
    for i in range(1,4):
        out=client.post("/api/dialog",json={"messages":turns[:i]}).json()
        assert len(out["rows"])==(2 if i==1 else 1)
        assert out["rows"][0]==["Ankara",11,-22,1404,1284 if i==3 else None]
    assert client.post("/api/dialog",json={"messages":["test"]}).status_code==422
