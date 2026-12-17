import json
from datetime import UTC, datetime

import httpx
import pytest
import respx
from pydantic import SecretStr

from demand_radar.klaviyo import ApiKeyAuth, KlaviyoClient, KlaviyoError, OAuthTokenAuth

BASE = "https://a.klaviyo.com/api"


@pytest.fixture
def sleeps():
    return []


@pytest.fixture
def client(sleeps):
    c = KlaviyoClient(ApiKeyAuth(SecretStr("pk_test_123")), max_retries=2, sleep=sleeps.append)
    yield c
    c.close()


@respx.mock
def test_sends_auth_revision_and_jsonapi_headers(client):
    route = respx.get(f"{BASE}/metrics").mock(return_value=httpx.Response(200, json={"data": []}))
    client.get("metrics")
    req = route.calls.last.request
    assert req.headers["Authorization"] == "Klaviyo-API-Key pk_test_123"
    assert req.headers["revision"] == "2025-07-15"
    assert req.headers["accept"] == "application/vnd.api+json"


def test_oauth_auth_uses_bearer_token():
    assert OAuthTokenAuth(SecretStr("tok")).headers() == {"Authorization": "Bearer tok"}


def test_api_key_is_not_leaked_in_repr():
    assert "pk_test_123" not in repr(ApiKeyAuth(SecretStr("pk_test_123")).__dict__)


@respx.mock
def test_paginates_by_following_next_links(client):
    # Register the cursor route first: respx matches routes in order, and a
    # route without params matches any query string.
    respx.get(f"{BASE}/metrics", params={"page[cursor]": "2"}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": "b"}], "links": {"next": None}})
    )
    respx.get(f"{BASE}/metrics").mock(
        return_value=httpx.Response(
            200,
            json={"data": [{"id": "a"}], "links": {"next": f"{BASE}/metrics?page%5Bcursor%5D=2"}},
        )
    )
    assert [m["id"] for m in client.list_metrics()] == ["a", "b"]


@respx.mock
def test_pagination_stops_when_a_cursor_repeats(client):
    looping = {"data": [{"id": "a"}], "links": {"next": f"{BASE}/metrics?page%5Bcursor%5D=x"}}
    route = respx.get(f"{BASE}/metrics").mock(return_value=httpx.Response(200, json=looping))
    assert len(client.list_metrics()) == 2
    assert route.call_count == 2


@respx.mock
def test_retries_rate_limit_using_retry_after(client, sleeps):
    route = respx.get(f"{BASE}/metrics").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "3"}),
            httpx.Response(200, json={"data": [{"id": "a"}]}),
        ]
    )
    assert client.list_metrics() == [{"id": "a"}]
    assert route.call_count == 2
    assert sleeps == [3.0]


@respx.mock
def test_retries_server_errors_with_exponential_backoff_then_raises(client, sleeps):
    respx.get(f"{BASE}/metrics").mock(return_value=httpx.Response(503))
    with pytest.raises(KlaviyoError) as exc:
        client.get("metrics")
    assert exc.value.status_code == 503
    assert sleeps == [1.0, 2.0]


@respx.mock
def test_client_errors_are_not_retried_and_carry_detail(client, sleeps):
    respx.post(f"{BASE}/events").mock(
        return_value=httpx.Response(400, json={"errors": [{"detail": "Invalid profile"}]})
    )
    with pytest.raises(KlaviyoError, match="Invalid profile"):
        client.create_event("Viewed Product", {"email": "a@example.com"})
    assert sleeps == []


@respx.mock
def test_create_event_builds_jsonapi_payload(client):
    route = respx.post(f"{BASE}/events").mock(return_value=httpx.Response(202))
    client.create_event(
        "Radar Substitute Suggested",
        {"email": "a@example.com"},
        {"unavailable_sku": "SKU-4471"},
        time=datetime(2027, 1, 5, 12, 0, tzinfo=UTC),
        value=148.0,
        unique_id="radar-sub-1",
    )
    body = json.loads(route.calls.last.request.content)
    attrs = body["data"]["attributes"]
    assert body["data"]["type"] == "event"
    assert attrs["metric"]["data"]["attributes"]["name"] == "Radar Substitute Suggested"
    assert attrs["profile"]["data"]["attributes"] == {"email": "a@example.com"}
    assert attrs["properties"] == {"unavailable_sku": "SKU-4471"}
    assert attrs["time"] == "2027-01-05T12:00:00Z"
    assert attrs["value"] == 148.0
    assert attrs["unique_id"] == "radar-sub-1"


@respx.mock
def test_iter_events_filters_by_metric_and_window(client):
    route = respx.get(f"{BASE}/events").mock(return_value=httpx.Response(200, json={"data": []}))
    list(
        client.iter_events(
            "M1", since=datetime(2026, 1, 1, tzinfo=UTC), until=datetime(2026, 2, 1, tzinfo=UTC)
        )
    )
    params = route.calls.last.request.url.params
    assert params["filter"] == (
        'and(equals(metric_id,"M1"),greater-or-equal(datetime,2026-01-01T00:00:00Z),'
        "less-than(datetime,2026-02-01T00:00:00Z))"
    )
    assert params["sort"] == "datetime"
