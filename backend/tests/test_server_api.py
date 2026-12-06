from fastapi.testclient import TestClient

from prices_analyzer.server.api import create_app
from prices_analyzer.server.settings import Settings
from prices_analyzer.server.normalization import normalize_card
from prices_analyzer.server.schemas import Card


def test_api_lifecycle_and_openapi(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "api.sqlite3", allowed_hosts=["example.com"]))
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/openapi.json").status_code == 200
        source = client.post("/api/sources", json={"name": "Test", "url": "https://example.com/"})
        assert source.status_code == 201
        assert (
            client.post("/api/sources", json={"name": "Test", "url": "https://example.com/"}).status_code
            == 409
        )
        assert (
            client.post("/api/sources", json={"name": "Test", "url": "https://forbidden.com/"}).status_code
            == 422
        )
        assert client.get("/api/offers/missing").status_code == 404
        item = normalize_card(
            Card(name="Paper", price="100 RUB", price_unit="pcs"), "https://example.com/paper"
        )
        offer = app.state.store.save_observation(source.json()["id"], None, item)
        assert client.get(f"/api/offers/{offer['id']}/analytics").json()["current_price"] == "100"
        assert client.get(f"/api/offers/{offer['id']}/forecast").json()["forecast"] == []
        watch = client.post("/api/watchlist", json={"offer_id": offer["id"], "monitoring_interval": 3600})
        assert watch.status_code == 201
        assert client.delete(f"/api/watchlist/{watch.json()['id']}").status_code == 204
        assert client.delete(f"/api/sources/{source.json()['id']}").status_code == 204
        assert len(client.get("/api/offers").json()) == 1
        assert client.get("/api/overview").json()["sources"] == 0
