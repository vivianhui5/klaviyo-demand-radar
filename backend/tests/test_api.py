import pandas as pd
from fastapi.testclient import TestClient

from demand_radar.api.app import app
from demand_radar.config import Settings, get_settings


def test_health_reports_whether_klaviyo_is_configured():
    get_settings.cache_clear()
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert isinstance(response.json()["klaviyo_configured"], bool)


def test_settings_read_prefixed_env_and_hide_secret(monkeypatch):
    monkeypatch.setenv("DEMAND_RADAR_KLAVIYO_API_KEY", "pk_live_secret")
    settings = Settings(_env_file=None)
    assert settings.klaviyo_api_key is not None
    assert settings.klaviyo_api_key.get_secret_value() == "pk_live_secret"
    assert "pk_live_secret" not in repr(settings)


# ---------- store endpoints ----------

import pytest  # noqa: E402

from demand_radar.api.app import create_app  # noqa: E402
from demand_radar.api.store import StoreService, load_demo  # noqa: E402
from demand_radar.execution import AuditLog, DryRunWriter  # noqa: E402


@pytest.fixture(scope="module")
def demo_data():
    return load_demo(seed=7, n_skus=12, days=200)


@pytest.fixture
def api(demo_data):
    return TestClient(create_app(StoreService(demo_data, AuditLog())))


def test_products_carry_their_illustration(api):
    products = api.get("/api/overview").json()["products"]
    assert all(p["image_url"] == f"/products/{p['sku'].lower()}.svg" for p in products)


def test_overview_ranks_products_by_money_at_stake(api):
    body = api.get("/api/overview").json()
    assert body["source"] == "demo" and body["live_enabled"] is False
    products = body["products"]
    assert len(products) == body["summary"]["products"] == 12
    stakes = [p["revenue_at_risk"] + p["excess_capital"] for p in products]
    assert stakes == sorted(stakes, reverse=True)
    assert sum(p["status"] == "short" for p in products) == body["summary"]["short"]


def test_product_detail_has_history_forecast_and_explanation(api):
    sku = api.get("/api/overview").json()["products"][0]["sku"]
    body = api.get(f"/api/products/{sku}").json()
    assert len(body["history"]["dates"]) == 120
    assert len(body["forecast"]["radar"]) == len(body["forecast"]["dates"]) >= 30
    assert body["product"]["sku"] == sku
    if body["model"]:
        assert all(0 <= s["strength"] <= 1 for s in body["model"]["signals"])
    assert api.get("/api/products/NOPE").status_code == 404


def test_actions_filter_by_mode(api):
    calm = api.get("/api/actions", params={"mode": "calm"}).json()
    assert calm and {a["mode"] for a in calm} == {"calm"}


def test_dry_run_is_logged_and_shown_on_the_action(api):
    key = api.get("/api/actions").json()[0]["key"]
    (run,) = api.post("/api/actions/run", json={"keys": [key]}).json()
    assert run["status"] == "succeeded" and run["dry_run"] is True
    assert api.get("/api/activity").json()[0]["action_key"] == key
    action = next(a for a in api.get("/api/actions").json() if a["key"] == key)
    assert action["last_status"] == "dry_run"


def test_live_runs_need_a_connected_account(api):
    key = api.get("/api/actions").json()[0]["key"]
    response = api.post("/api/actions/run", json={"keys": [key], "dry_run": False})
    assert response.status_code == 409
    assert api.post("/api/actions/run", json={"keys": ["nope"]}).status_code == 404


def test_live_runs_are_idempotent_when_connected(demo_data):
    api = TestClient(create_app(StoreService(demo_data, AuditLog(), writer=DryRunWriter())))
    key = api.get("/api/actions").json()[0]["key"]
    first = api.post("/api/actions/run", json={"keys": [key], "dry_run": False}).json()
    again = api.post("/api/actions/run", json={"keys": [key], "dry_run": False}).json()
    assert first[0]["status"] == "succeeded" and again[0]["status"] == "skipped"


def test_actions_carry_a_plain_language_brief(api, demo_data):
    actions = api.get("/api/actions").json()
    names = dict(zip(demo_data.catalog["sku"], demo_data.catalog["name"], strict=True))
    for a in actions:
        brief = a["brief"]
        assert brief["headline"] and brief["why"] and brief["steps"]
        assert names[a["sku"]] in brief["headline"]  # names the product, not the SKU
        if brief["audience_size"]:
            assert f"{brief['audience_size']:,}" in brief["headline"]
            assert "Flow (draft)" in brief["creates"] and brief["email_subject"]


def test_skip_sets_an_action_aside_until_restored(api):
    key = api.get("/api/actions").json()[0]["key"]
    (skipped,) = api.post("/api/actions/skip", json={"keys": [key]}).json()
    assert skipped["skipped_at"]
    listed = next(a for a in api.get("/api/actions").json() if a["key"] == key)
    assert listed["skipped_at"] == skipped["skipped_at"]
    (restored,) = api.post("/api/actions/skip", json={"keys": [key], "skip": False}).json()
    assert restored["skipped_at"] is None
    assert api.post("/api/actions/skip", json={"keys": ["nope"]}).status_code == 404


def test_overview_names_the_store(api):
    assert api.get("/api/overview").json()["store_name"] == "Monday's Best"


def test_purchase_orders_group_reorders_by_supplier(api, demo_data):
    orders = api.get("/api/purchase-orders").json()
    assert orders
    supplier = dict(zip(demo_data.catalog["sku"], demo_data.catalog["supplier"], strict=True))
    for po in orders:
        assert {supplier[line["sku"]] for line in po["lines"]} == {po["supplier"]}
    for po in orders:
        assert po["total"] == pytest.approx(sum(line["total"] for line in po["lines"]), abs=0.05)
        assert all(line["quantity"] > 0 for line in po["lines"])


def test_backtest_scores_against_true_demand(api):
    body = api.get("/api/backtest").json()
    assert body["scored_against"] == "true demand"
    assert body["overall"]["radar"] < body["overall"]["baseline"]
    assert {"views", "carts"} <= set(body["leads"])


def test_cors_allows_only_the_local_frontend(api):
    ok = api.options(
        "/api/overview",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    bad = api.options(
        "/api/overview",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad.headers


def test_impact_compares_policies_on_the_demo_store(api):
    body = api.get("/api/impact").json()
    assert [p["policy"] for p in body["policies"]] == ["naive", "baseline", "radar"]
    assert body["lost_revenue_saved"] > 0
    assert body["stockout_days_avoided"] > 0


def test_impact_needs_known_demand(demo_data):
    from dataclasses import replace

    live_like = replace(demo_data, source="klaviyo", true_demand=None)
    api = TestClient(create_app(StoreService(live_like, AuditLog())))
    assert api.get("/api/impact").status_code == 422


def test_backtest_says_how_much_history_it_needs(demo_data):
    from dataclasses import replace

    recent = demo_data.panel[
        demo_data.panel["date"] >= demo_data.panel["date"].max() - pd.Timedelta(days=51)
    ]
    short = replace(demo_data, panel=recent, true_demand=None)
    res = TestClient(create_app(StoreService(short, AuditLog()))).get("/api/backtest")
    assert res.status_code == 422
    assert "needs 120 days" in res.json()["detail"]
    assert "has 52" in res.json()["detail"]


def test_slow_replay_does_not_block_other_results(demo_data):
    import threading
    import time

    svc = StoreService(demo_data, AuditLog())
    started = threading.Event()

    def slow_impact():
        with svc._impact_lock:
            started.set()
            time.sleep(1.0)

    worker = threading.Thread(target=slow_impact)
    worker.start()
    started.wait()
    t0 = time.monotonic()
    _ = svc.analysis
    assert time.monotonic() - t0 < 1.0
    worker.join()


def test_concurrent_first_requests_load_the_store_once(demo_data, monkeypatch):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    calls = []
    started = threading.Event()

    def slow_load(settings, connected=None):
        calls.append(1)
        started.set()
        time.sleep(0.2)  # a live load takes minutes; requests pile up meanwhile
        return StoreService(demo_data, AuditLog())

    monkeypatch.setattr(StoreService, "from_settings", staticmethod(slow_load))
    client = TestClient(create_app())
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda path: client.get(path).status_code, ["/api/overview"] * 4))
    assert codes == [200] * 4
    assert len(calls) == 1
