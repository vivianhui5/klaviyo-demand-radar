"""A small, typed client for the Klaviyo REST API.

Klaviyo's API follows JSON:API: resources live under ``data``, pagination is
cursor-based through ``links.next``, and every request carries a dated
``revision`` header. This client handles auth, retries on rate limits and
transient server errors, and pagination, so the rest of the app works with
plain resource dicts.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx
from pydantic import SecretStr

from demand_radar.config import Settings

JSONAPI = "application/vnd.api+json"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class KlaviyoAuth(Protocol):
    def headers(self) -> dict[str, str]: ...


class ApiKeyAuth:
    """Private API key auth, for a single account during development."""

    def __init__(self, api_key: SecretStr) -> None:
        self._api_key = api_key

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Klaviyo-API-Key {self._api_key.get_secret_value()}"}


class OAuthTokenAuth:
    """OAuth access token auth, for accounts connected through the app."""

    def __init__(self, access_token: SecretStr) -> None:
        self._token = access_token

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token.get_secret_value()}"}


class KlaviyoError(Exception):
    """A non-retryable error response, or a retryable one that kept failing."""

    def __init__(self, status_code: int, errors: list[dict[str, Any]] | None = None) -> None:
        self.status_code = status_code
        self.errors = errors or []
        detail = (
            "; ".join(e.get("detail") or e.get("title", "") for e in self.errors) or "no detail"
        )
        super().__init__(f"Klaviyo API returned {status_code}: {detail}")


LIST_BATCH = 1000  # profiles per add-to-list call, the API's maximum


def catalog_item_id(external_id: str) -> str:
    """Klaviyo's compound id for an item in the custom default catalog."""
    return f"$custom:::$default:::{external_id}"


def _integration(metric: dict[str, Any]) -> str | None:
    return ((metric.get("attributes") or {}).get("integration") or {}).get("name")


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class KlaviyoClient:
    def __init__(
        self,
        auth: KlaviyoAuth,
        *,
        base_url: str = "https://a.klaviyo.com/api",
        revision: str = "2025-07-15",
        max_retries: int = 4,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._auth = auth
        self._max_retries = max_retries
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            timeout=timeout,
            transport=transport,
            headers={"accept": JSONAPI, "content-type": JSONAPI, "revision": revision},
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> KlaviyoClient:
        if settings.klaviyo_api_key is None:
            raise ValueError("DEMAND_RADAR_KLAVIYO_API_KEY is not set")
        return cls(
            ApiKeyAuth(settings.klaviyo_api_key),
            base_url=settings.klaviyo_base_url,
            revision=settings.klaviyo_revision,
            max_retries=settings.klaviyo_max_retries,
            timeout=settings.klaviyo_timeout_seconds,
        )

    # ---------- Low-level ----------

    def request(
        self,
        method: str,
        path_or_url: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send a request, retrying rate limits and transient errors with backoff."""
        url = path_or_url if path_or_url.startswith("http") else path_or_url.lstrip("/")
        for attempt in range(self._max_retries + 1):
            response = self._http.request(
                method, url, params=params, json=json, headers=self._auth.headers()
            )
            if response.status_code in RETRYABLE_STATUS and attempt < self._max_retries:
                self._sleep(self._backoff_seconds(response, attempt))
                continue
            if response.is_error:
                raise KlaviyoError(response.status_code, self._errors(response))
            if response.status_code == 204 or not response.content:
                return {}
            return response.json()
        raise AssertionError("unreachable")  # pragma: no cover

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self.request("GET", path, params=params)

    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("POST", path, json=payload)

    def patch(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("PATCH", path, json=payload)

    def paginate(self, path: str, params: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
        """Yield every resource across pages by following ``links.next``.

        Stops if a cursor repeats, so a misbehaving response can't loop forever.
        """
        page = self.get(path, params)
        seen: set[str] = set()
        while True:
            yield from page.get("data", [])
            next_url = (page.get("links") or {}).get("next")
            if not next_url or next_url in seen:
                return
            seen.add(next_url)
            page = self.request("GET", next_url)

    # ---------- Resources ----------

    def list_metrics(self) -> list[dict[str, Any]]:
        return list(self.paginate("metrics"))

    def metric_ids_by_name(self) -> dict[str, str]:
        """Metric id per name. Names aren't unique: Klaviyo's own "Clicked Email" can
        sit beside a store integration's. Product events come from integrations, so
        on a clash the integration's metric wins over Klaviyo's."""
        metrics = sorted(self.list_metrics(), key=lambda m: _integration(m) != "Klaviyo")
        return {m["attributes"]["name"]: m["id"] for m in metrics}

    def iter_events(
        self,
        metric_id: str,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        fields: Sequence[str] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield events for one metric, oldest first, optionally within a time window.

        ``fields`` limits the attributes returned (a sparse fieldset), which
        shrinks each page; the profile relationship is always included.
        """
        conditions = [f'equals(metric_id,"{metric_id}")']
        if since:
            conditions.append(f"greater-or-equal(datetime,{_iso(since)})")
        if until:
            conditions.append(f"less-than(datetime,{_iso(until)})")
        flt = conditions[0] if len(conditions) == 1 else f"and({','.join(conditions)})"
        params = {"filter": flt, "sort": "datetime"}
        if fields:
            params["fields[event]"] = ",".join(fields)
        yield from self.paginate("events", params)

    def create_event(
        self,
        metric_name: str,
        profile: dict[str, Any],
        properties: dict[str, Any] | None = None,
        *,
        time: datetime | None = None,
        value: float | None = None,
        unique_id: str | None = None,
    ) -> None:
        """Track an event on a profile. ``profile`` holds identifiers such as email or id.

        Pass ``unique_id`` to make retries idempotent: Klaviyo deduplicates on it.
        """
        attributes: dict[str, Any] = {
            "properties": properties or {},
            "metric": {"data": {"type": "metric", "attributes": {"name": metric_name}}},
            "profile": {"data": {"type": "profile", "attributes": profile}},
        }
        if time is not None:
            attributes["time"] = _iso(time)
        if value is not None:
            attributes["value"] = value
        if unique_id is not None:
            attributes["unique_id"] = unique_id
        self.post("events", {"data": {"type": "event", "attributes": attributes}})

    def bulk_create_events(self, events_by_profile: dict[str, list[dict[str, Any]]]) -> None:
        """Create many events in one async job instead of one request per event.

        ``events_by_profile`` maps a profile's external id to a list of dicts with ``metric``,
        ``properties``, ``time`` and optional ``value`` / ``unique_id``. Callers
        should keep each job to about 1,000 events (see ``chunk_events``).
        """
        profiles = []
        for external_id, events in events_by_profile.items():
            event_data = []
            for e in events:
                attrs: dict[str, Any] = {
                    "properties": e.get("properties", {}),
                    "time": _iso(e["time"]),
                    "metric": {"data": {"type": "metric", "attributes": {"name": e["metric"]}}},
                }
                if e.get("value") is not None:
                    attrs["value"] = e["value"]
                if e.get("unique_id"):
                    attrs["unique_id"] = e["unique_id"]
                event_data.append({"type": "event", "attributes": attrs})
            profiles.append(
                {
                    "type": "event-bulk-create",
                    "attributes": {
                        "profile": {
                            "data": {"type": "profile", "attributes": {"external_id": external_id}}
                        },
                        "events": {"data": event_data},
                    },
                }
            )
        self.post(
            "event-bulk-create-jobs",
            {
                "data": {
                    "type": "event-bulk-create-job",
                    "attributes": {"events-bulk-create": {"data": profiles}},
                }
            },
        )

    def iter_catalog_items(self) -> Iterator[dict[str, Any]]:
        yield from self.paginate("catalog-items")

    def iter_catalog_variants(self) -> Iterator[dict[str, Any]]:
        yield from self.paginate("catalog-variants")

    def upsert_catalog_item(
        self,
        external_id: str,
        *,
        title: str,
        description: str,
        url: str,
        price: float,
        inventory_quantity: int,
        custom_metadata: dict[str, Any] | None = None,
        image_url: str | None = None,
    ) -> None:
        """Create a custom-catalog item and one variant carrying its inventory.

        Klaviyo ids custom catalog items as ``$custom:::$default:::<external_id>``.
        A 409 means it already exists, so we update it instead.
        """
        item_id = catalog_item_id(external_id)
        item_attrs = {
            "title": title,
            "description": description,
            "url": url,
            "price": price,
            "published": True,
            "custom_metadata": custom_metadata or {},
        }
        if image_url:
            item_attrs["image_full_url"] = image_url
        try:
            self.post(
                "catalog-items",
                {
                    "data": {
                        "type": "catalog-item",
                        "attributes": {
                            "external_id": external_id,
                            "integration_type": "$custom",
                            "catalog_type": "$default",
                            **item_attrs,
                        },
                    }
                },
            )
        except KlaviyoError as err:
            if err.status_code != 409:
                raise
            self.patch(
                f"catalog-items/{item_id}",
                {"data": {"type": "catalog-item", "id": item_id, "attributes": item_attrs}},
            )
        self.set_inventory(external_id, inventory_quantity, title=title, price=price, url=url)

    def set_inventory(
        self, external_id: str, quantity: int, *, title: str, price: float, url: str
    ) -> None:
        variant_id = f"$custom:::$default:::{external_id}-default"
        variant_attrs = {
            "title": title,
            "description": title,
            "sku": external_id,
            "inventory_quantity": int(quantity),
            "inventory_policy": 1,  # 1 = don't sell when out of stock
            "price": price,
            "url": url,
            "published": True,
        }
        try:
            self.post(
                "catalog-variants",
                {
                    "data": {
                        "type": "catalog-variant",
                        "attributes": {
                            "external_id": f"{external_id}-default",
                            "integration_type": "$custom",
                            "catalog_type": "$default",
                            **variant_attrs,
                        },
                        "relationships": {
                            "item": {
                                "data": {
                                    "type": "catalog-item",
                                    "id": catalog_item_id(external_id),
                                }
                            }
                        },
                    }
                },
            )
        except KlaviyoError as err:
            if err.status_code != 409:
                raise
            self.patch(
                f"catalog-variants/{variant_id}",
                {
                    "data": {
                        "type": "catalog-variant",
                        "id": variant_id,
                        "attributes": variant_attrs,
                    }
                },
            )

    def get_catalog_item(self, external_id: str) -> dict[str, Any] | None:
        try:
            body = self.get(f"catalog-items/{catalog_item_id(external_id)}")
        except KlaviyoError as err:
            if err.status_code == 404:
                return None
            raise
        return body.get("data")

    def merge_catalog_metadata(self, external_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Merge ``updates`` into an item's ``custom_metadata`` and write it back.

        Klaviyo doesn't document whether a PATCH merges or replaces the blob, so
        read-modify-write keeps fields other tools (or the merchant) set.
        """
        item = self.get_catalog_item(external_id)
        if item is None:
            raise KlaviyoError(404, [{"detail": f"catalog item {external_id} not found"}])
        merged = {**(item.get("attributes", {}).get("custom_metadata") or {}), **updates}
        item_id = catalog_item_id(external_id)
        self.patch(
            f"catalog-items/{item_id}",
            {
                "data": {
                    "type": "catalog-item",
                    "id": item_id,
                    "attributes": {"custom_metadata": merged},
                }
            },
        )
        return merged

    def find_list(self, name: str) -> str | None:
        escaped = name.replace('"', '\\"')
        for item in self.paginate("lists", {"filter": f'equals(name,"{escaped}")'}):
            return item["id"]
        return None

    def create_list(self, name: str) -> str:
        body = self.post("lists", {"data": {"type": "list", "attributes": {"name": name}}})
        return body["data"]["id"]

    def find_flow(self, name: str) -> str | None:
        escaped = name.replace('"', '\\"')
        for item in self.paginate("flows", {"filter": f'equals(name,"{escaped}")'}):
            return item["id"]
        return None

    def create_template(self, name: str, html: str) -> str:
        """Create a hand-coded HTML email template and return its id."""
        attributes = {"name": name, "editor_type": "CODE", "html": html}
        body = self.post("templates", {"data": {"type": "template", "attributes": attributes}})
        return body["data"]["id"]

    def create_flow(self, name: str, definition: dict[str, Any]) -> str:
        """Create a flow from a definition. Klaviyo creates it as a draft."""
        attributes = {"name": name, "definition": definition}
        body = self.post("flows", {"data": {"type": "flow", "attributes": attributes}})
        return body["data"]["id"]

    def ensure_list(self, name: str) -> str:
        """Return the list with this name, creating it if needed, so retries don't duplicate."""
        return self.find_list(name) or self.create_list(name)

    def add_profiles_to_list(self, list_id: str, profile_ids: list[str]) -> int:
        """Add profiles in batches of the API's 1,000-per-call limit. Re-adding is a no-op."""
        for start in range(0, len(profile_ids), LIST_BATCH):
            batch = profile_ids[start : start + LIST_BATCH]
            self.post(
                f"lists/{list_id}/relationships/profiles",
                {"data": [{"type": "profile", "id": pid} for pid in batch]},
            )
        return len(profile_ids)

    # ---------- Helpers ----------

    @staticmethod
    def _backoff_seconds(response: httpx.Response, attempt: int) -> float:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return max(float(retry_after), 0.0)
            except ValueError:
                pass
        return min(2.0**attempt, 30.0)

    @staticmethod
    def _errors(response: httpx.Response) -> list[dict[str, Any]]:
        try:
            body = response.json()
        except ValueError:
            return [{"detail": response.text[:200]}]
        return body.get("errors", []) if isinstance(body, dict) else []

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> KlaviyoClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
