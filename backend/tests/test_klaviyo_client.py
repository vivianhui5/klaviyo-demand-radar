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
def test_bulk_create_events_identifies_profiles_by_external_id(client):
    route = respx.post(f"{BASE}/event-bulk-create-jobs").mock(return_value=httpx.Response(202))
    when = datetime(2027, 1, 5, 12, 0, tzinfo=UTC)
    client.bulk_create_events(
        {"shopper0001": [{"metric": "Viewed Product", "properties": {"SKU": "A"}, "time": when}]}
    )
    body = json.loads(route.calls.last.request.content)
    (profile,) = body["data"]["attributes"]["events-bulk-create"]["data"]
    attrs = profile["attributes"]
    assert attrs["profile"]["data"]["attributes"] == {"external_id": "shopper0001"}
    (event,) = attrs["events"]["data"]
    assert event["attributes"]["metric"]["data"]["attributes"]["name"] == "Viewed Product"
    assert event["attributes"]["time"] == "2027-01-05T12:00:00Z"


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
    assert "fields[event]" not in params


@respx.mock
def test_metric_ids_prefer_the_store_integration_on_a_name_clash(client):
    def metric(mid, name, integration):
        return {"id": mid, "attributes": {"name": name, "integration": {"name": integration}}}

    data = [metric("API1", "Clicked Email", "API"), metric("KL1", "Clicked Email", "Klaviyo")]
    respx.get(f"{BASE}/metrics").mock(return_value=httpx.Response(200, json={"data": data}))
    assert client.metric_ids_by_name() == {"Clicked Email": "API1"}


@respx.mock
def test_iter_events_can_request_a_sparse_fieldset(client):
    route = respx.get(f"{BASE}/events").mock(return_value=httpx.Response(200, json={"data": []}))
    list(client.iter_events("M1", fields=("datetime", "event_properties")))
    assert route.calls.last.request.url.params["fields[event]"] == "datetime,event_properties"


ITEM = "$custom:::$default:::SKU-1"


@respx.mock
def test_merge_catalog_metadata_keeps_existing_fields(client):
    respx.get(f"{BASE}/catalog-items/{ITEM}").mock(
        return_value=httpx.Response(
            200,
            json={"data": {"id": ITEM, "attributes": {"custom_metadata": {"category": "Tops"}}}},
        )
    )
    patch = respx.patch(f"{BASE}/catalog-items/{ITEM}").mock(
        return_value=httpx.Response(200, json={"data": {}})
    )
    merged = client.merge_catalog_metadata("SKU-1", {"radar_promote": False})
    assert merged == {"category": "Tops", "radar_promote": False}
    sent = json.loads(patch.calls.last.request.content)
    assert sent["data"]["attributes"] == {"custom_metadata": merged}


@respx.mock
def test_merge_catalog_metadata_raises_for_unknown_item(client):
    respx.get(f"{BASE}/catalog-items/{ITEM}").mock(return_value=httpx.Response(404, json={}))
    with pytest.raises(KlaviyoError) as err:
        client.merge_catalog_metadata("SKU-1", {"radar_promote": False})
    assert err.value.status_code == 404


@respx.mock
def test_ensure_list_reuses_a_list_with_the_same_name(client):
    respx.get(f"{BASE}/lists").mock(
        return_value=httpx.Response(200, json={"data": [{"id": "L1"}], "links": {}})
    )
    create = respx.post(f"{BASE}/lists")
    assert client.ensure_list('k:inventory | "SKU-1"') == "L1"
    assert not create.called


@respx.mock
def test_ensure_list_creates_when_missing(client):
    respx.get(f"{BASE}/lists").mock(return_value=httpx.Response(200, json={"data": []}))
    create = respx.post(f"{BASE}/lists").mock(
        return_value=httpx.Response(201, json={"data": {"id": "L2"}})
    )
    assert client.ensure_list("k:inventory | SKU-1") == "L2"
    assert json.loads(create.calls.last.request.content)["data"]["attributes"] == {
        "name": "k:inventory | SKU-1"
    }


@respx.mock
def test_add_profiles_to_list_batches_by_api_limit(client):
    route = respx.post(f"{BASE}/lists/L1/relationships/profiles").mock(
        return_value=httpx.Response(204)
    )
    assert client.add_profiles_to_list("L1", [f"p{i}" for i in range(2500)]) == 2500
    sizes = [len(json.loads(c.request.content)["data"]) for c in route.calls]
    assert sizes == [1000, 1000, 500]


@respx.mock
def test_create_template_sends_coded_html(client):
    route = respx.post(f"{BASE}/templates").mock(
        return_value=httpx.Response(201, json={"data": {"id": "T1"}})
    )
    assert client.create_template("Pre-order", "<p>hi</p>") == "T1"
    attrs = json.loads(route.calls.last.request.content)["data"]["attributes"]
    assert attrs == {"name": "Pre-order", "editor_type": "CODE", "html": "<p>hi</p>"}


@respx.mock
def test_create_flow_posts_the_definition(client):
    route = respx.post(f"{BASE}/flows").mock(
        return_value=httpx.Response(201, json={"data": {"id": "F1"}})
    )
    definition = {"triggers": [{"type": "list", "id": "L1"}], "actions": [], "entry_action_id": "x"}
    assert client.create_flow("k:inventory | SKU-1", definition) == "F1"
    data = json.loads(route.calls.last.request.content)["data"]
    assert data["type"] == "flow"
    assert data["attributes"] == {"name": "k:inventory | SKU-1", "definition": definition}


@respx.mock
def test_find_flow_filters_by_name(client):
    route = respx.get(f"{BASE}/flows").mock(
        return_value=httpx.Response(200, json={"data": [{"id": "F9"}], "links": {}})
    )
    assert client.find_flow("k:inventory | SKU-1") == "F9"
    assert route.calls.last.request.url.params["filter"] == 'equals(name,"k:inventory | SKU-1")'
