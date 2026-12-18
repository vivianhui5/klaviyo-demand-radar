from datetime import UTC, datetime, timedelta

from demand_radar.data.event_cache import EventCache, cache_key
from demand_radar.data.klaviyo_ingest import DEFAULT_MAPPINGS

START = datetime(2026, 1, 1, tzinfo=UTC)


class FakeClient:
    """One Viewed Product event every 6 hours; records each window it serves."""

    def __init__(self, metric_ids=None, days=60):
        self.metric_ids = metric_ids or {"Viewed Product": "V"}
        self.stamps = [START + timedelta(hours=6 * i) for i in range(days * 4)]
        self.windows: list[tuple[datetime, datetime]] = []

    def metric_ids_by_name(self):
        return self.metric_ids

    def iter_events(self, metric_id, *, since, until, fields=None):
        self.windows.append((since, until))
        for t in self.stamps:
            if since <= t < until:
                yield {
                    "attributes": {"datetime": t.isoformat(), "event_properties": {"SKU": "A"}},
                    "relationships": {"profile": {"data": {"id": "p1"}}},
                }

    def fetched_from(self):
        return min(a for a, _ in self.windows)


def expected(since, until):
    return [t.isoformat() for t in FakeClient().stamps if since <= t < until]


def test_second_load_fetches_only_new_days(tmp_path):
    cache = EventCache(tmp_path, overlap=timedelta(days=1))
    first = FakeClient()
    frame, report = cache.load(first, since=START, until=START + timedelta(days=30))
    assert not report.hit and len(frame) == 120

    second = FakeClient()
    since, until = START + timedelta(days=5), START + timedelta(days=40)
    frame, report = cache.load(second, since=since, until=until)
    # Only the overlap day and the ten new days were read from Klaviyo.
    assert second.fetched_from() == START + timedelta(days=29)
    assert report.cached_rows == 24 * 4
    assert sorted(frame["timestamp"]) == expected(since, until)


def test_late_events_inside_the_overlap_are_picked_up(tmp_path):
    cache = EventCache(tmp_path, overlap=timedelta(days=1))
    client = FakeClient()
    cache.load(client, since=START, until=START + timedelta(days=10))
    late = START + timedelta(days=9, hours=1)  # arrives after the first load
    client.stamps.append(late)
    frame, _ = cache.load(client, since=START, until=START + timedelta(days=10))
    assert late.isoformat() in set(frame["timestamp"])
    assert frame["timestamp"].is_unique


def test_older_window_fetches_the_gap_before_the_cache(tmp_path):
    cache = EventCache(tmp_path, overlap=timedelta(days=1))
    cache.load(FakeClient(), since=START + timedelta(days=20), until=START + timedelta(days=30))
    client = FakeClient()
    since, until = START + timedelta(days=10), START + timedelta(days=30)
    frame, _ = cache.load(client, since=since, until=until)
    gap = (START + timedelta(days=10), START + timedelta(days=20))
    tail = (START + timedelta(days=29), until)
    assert all(gap[0] <= a < b <= gap[1] or tail[0] <= a < b <= tail[1] for a, b in client.windows)
    assert sorted(frame["timestamp"]) == expected(since, until)


def test_another_account_or_mapping_gets_its_own_cache(tmp_path):
    assert cache_key({"Viewed Product": "V"}, DEFAULT_MAPPINGS) != cache_key(
        {"Viewed Product": "W"}, DEFAULT_MAPPINGS
    )
    assert cache_key({"Viewed Product": "V"}, DEFAULT_MAPPINGS) != cache_key(
        {"Viewed Product": "V"}, DEFAULT_MAPPINGS[:1]
    )
    cache = EventCache(tmp_path)
    cache.load(FakeClient(), since=START, until=START + timedelta(days=10))
    other = FakeClient({"Viewed Product": "W"})
    _, report = cache.load(other, since=START, until=START + timedelta(days=10))
    assert not report.hit and other.fetched_from() == START


def test_corrupt_cache_is_ignored_and_clear_removes_it(tmp_path):
    cache = EventCache(tmp_path)
    cache.load(FakeClient(), since=START, until=START + timedelta(days=10))
    for path in tmp_path.glob("events-*.json"):
        path.write_text("{not json")
    client = FakeClient()
    frame, report = cache.load(client, since=START, until=START + timedelta(days=10))
    assert not report.hit and len(frame) == 40
    assert cache.clear() == 2 and not list(tmp_path.iterdir())


def test_a_newly_chosen_metric_is_fetched_without_refetching_the_others(tmp_path):
    from demand_radar.data.klaviyo_ingest import SignalMapping

    ids = {"Viewed Product": "V", "Added to Wishlist": "W"}
    viewed = [m for m in DEFAULT_MAPPINGS if m.metric == "Viewed Product"]
    wishlist = SignalMapping("Added to Wishlist", "metric_added_to_wishlist")
    window = {"since": START, "until": START + timedelta(days=10)}
    cache = EventCache(tmp_path)
    cache.load(FakeClient(ids), mappings=viewed, metric_ids=ids, **window)

    client = FakeClient(ids)
    fetched = []
    original = client.iter_events

    def record(metric_id, **kw):
        fetched.append(metric_id)
        return original(metric_id, **kw)

    client.iter_events = record
    frame, _ = cache.load(client, mappings=[*viewed, wishlist], metric_ids=ids, **window)
    # Views come from the cache apart from the overlap; the new metric is read in full.
    assert set(fetched) == {"V", "W"}
    assert min(a for a, _ in client.windows) == START
    assert set(frame["signal"]) == {"views", "metric_added_to_wishlist"}
