import threading

import pytest

from demand_radar.api.store import Cached, StoreService, load_demo
from demand_radar.execution import AuditLog


@pytest.fixture(scope="module")
def demo_data():
    return load_demo(seed=7, n_skus=6, days=160)


@pytest.fixture
def svc(demo_data):
    return StoreService(demo_data, AuditLog())


def test_cached_computes_once_under_concurrent_first_use():
    calls = []
    release = threading.Event()

    def compute():
        calls.append(1)
        release.wait(1)
        return None  # a computed None still counts as computed

    cached = Cached(compute)
    threads = [threading.Thread(target=cached.get) for _ in range(4)]
    for t in threads:
        t.start()
    release.set()
    for t in threads:
        t.join()
    assert cached.get() is None
    assert len(calls) == 1
    cached.clear()
    cached.get()
    assert len(calls) == 2


def test_store_lookups_match_the_data_and_are_built_once(svc, demo_data):
    latest = demo_data.panel.sort_values("date").groupby("sku").tail(1).set_index("sku")
    assert svc.on_hand == latest["on_hand"].astype(float).to_dict()
    assert svc.catalog_by_sku.keys() == set(demo_data.catalog["sku"])
    sku = demo_data.catalog["sku"].iloc[0]
    assert svc.catalog_by_sku[sku]["name"] == demo_data.catalog.set_index("sku").at[sku, "name"]
    assert svc.products[sku].name == svc.catalog_by_sku[sku]["name"]
    for name in ("catalog_by_sku", "on_hand", "products", "audiences"):
        assert getattr(svc, name) is getattr(svc, name)


def test_changing_signals_drops_derived_results_but_keeps_store_lookups(svc):
    analysis, briefs, backtest = svc.analysis, svc.briefs, svc.backtest
    lookups = svc.catalog_by_sku, svc.on_hand, svc.products, svc.audiences
    other = next(k for k in svc.data.signals if (k,) != svc.active_signals)
    svc.set_signals([other])
    assert svc.analysis is not analysis
    assert svc.briefs is not briefs
    assert svc.backtest is not backtest
    assert (svc.catalog_by_sku, svc.on_hand, svc.products, svc.audiences) == lookups
    assert svc.audiences is lookups[3]


def test_evaluations_keep_only_the_most_recently_used(svc, monkeypatch):
    import demand_radar.api.store as store

    monkeypatch.setattr(store, "MAX_EVALUATIONS", 2)
    runs = []

    def run_backtest(chosen):
        runs.append(chosen)
        return object()

    monkeypatch.setattr(svc, "_run_backtest", run_backtest)
    a, b = svc.evaluate(["a"]), svc.evaluate(["b"])
    assert svc.evaluate(["a"]) is a  # a hit, and now the most recently used
    c = svc.evaluate(["c"])  # evicts b, the least recently used
    assert svc.evaluate(["c"]) is c and svc.evaluate(["a"]) is a
    assert svc.evaluate(["b"]) is not b
    assert runs == [("a",), ("b",), ("c",), ("b",)]
    assert len(svc._evaluations) == 2 and not svc._evaluating


def test_evaluations_of_different_signals_run_in_parallel(svc, monkeypatch):
    both_running = threading.Barrier(2, timeout=5)
    runs = []

    def run_backtest(chosen):
        runs.append(chosen)
        both_running.wait()  # breaks (and fails) if the two selections ran one after the other
        return object()

    monkeypatch.setattr(svc, "_run_backtest", run_backtest)
    threads = [threading.Thread(target=svc.evaluate, args=([k],)) for k in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(runs) == [("a",), ("b",)]
    assert not both_running.broken


def test_concurrent_evaluations_of_one_selection_compute_it_once(svc, monkeypatch):
    release = threading.Event()
    runs = []

    def run_backtest(chosen):
        runs.append(chosen)
        release.wait(5)
        return object()

    monkeypatch.setattr(svc, "_run_backtest", run_backtest)
    results = []
    threads = [
        threading.Thread(target=lambda: results.append(svc.evaluate(["b", "a"]))) for _ in range(4)
    ]
    for t in threads:
        t.start()
    while not runs:
        threading.Event().wait(0.01)
    release.set()
    for t in threads:
        t.join()
    assert runs == [("a", "b")]
    assert len(results) == 4 and all(r is results[0] for r in results)
