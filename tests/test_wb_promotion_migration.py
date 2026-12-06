"""Exercise the shipped MCP tools against offline WB HTTP fixtures."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from core.combined import build
from core.credentials import CredentialStore
from wb_mcp.server import WB_CONFIG, mcp

BUDGET = "wb_adv_budget"
CAMPAIGNS = "wb_get_api_advert_adverts"


def _call(tool, operation, server=mcp, **params):
    result = asyncio.run(server.call_tool(tool, {"operation_id": operation, **params}))
    return json.loads(result[0][0].text)


@pytest.fixture
def transport(monkeypatch, tmp_path):
    monkeypatch.setattr(WB_CONFIG, "store", CredentialStore(tmp_path / "cabinets.json"))

    def use(handler):
        mock = httpx.MockTransport(handler)
        original_init = httpx.AsyncClient.__init__

        def init(client, *args, **kwargs):
            kwargs["transport"] = mock
            original_init(client, *args, **kwargs)

        monkeypatch.setattr(httpx.AsyncClient, "__init__", init)
        monkeypatch.setenv("WB_API_TOKEN", "offline-test-token")

    return use


def test_budgets_are_read_only_in_combined_server(transport):
    def check(request):
        assert request.method == "POST"
        assert request.url.host == "advert-api.wildberries.ru"
        assert request.url.path == "/api/advert/v2/budget"
        assert not request.url.query
        assert request.headers["Authorization"] == "offline-test-token"
        assert json.loads(request.content) == {"advertIds": [123, 456]}
        return httpx.Response(200, json={"adverts": [
            {"advertId": 123, "total": 0, "currency": "RUB"},
            {"advertId": 456, "total": 60, "currency": "RUB"},
        ]})

    transport(check)
    result = _call("wb_call_method", BUDGET, server=build(), body={"advertIds": [123, 456]})
    assert result["ok"]
    assert [row["total"] for row in result["data"]["adverts"]] == [0, 60]


@pytest.mark.parametrize("upstream_total", [0, None])
def test_legacy_single_budget_does_not_invent_a_balance(transport, upstream_total):
    def check(request):
        assert json.loads(request.content) == {"advertIds": [123]}
        rows = [] if upstream_total is None else [{"advertId": 123, "total": upstream_total}]
        return httpx.Response(200, json={"adverts": rows})

    transport(check)
    result = _call("wb_call_method", BUDGET, query={"id": "123"})
    if upstream_total is None:
        assert result["error_type"] == "not_found"
    else:
        assert result["ok"] and result["data"]["total"] == 0
        assert "cash" not in result["data"] and "net" not in result["data"]


@pytest.mark.parametrize(("operation", "params"), [
    (BUDGET, {"body": {"advertIds": []}}),
    (BUDGET, {"body": {"advertIds": list(range(1, 52))}}),
    (BUDGET, {"body": {"advertIds": [True]}}),
    (BUDGET, {"body": {"advertIds": [123]}, "query": {"id": 456}}),
    (CAMPAIGNS, {"query": {"ids": "123", "statuses": "9"}}),
    (CAMPAIGNS, {"query": {"statuses": "8"}}),
    (CAMPAIGNS, {"query": {"payment_type": "cpc", "paymentType": "cpm"}}),
])
def test_invalid_params_never_make_http_request(transport, operation, params):
    transport(lambda _: pytest.fail("unexpected HTTP request"))
    assert _call("wb_call_method", operation, **params)["error_type"] == "invalid_params"


@pytest.mark.parametrize("id_param", ["ids", "advertIds"])
def test_campaign_id_lookup_is_not_paginated(transport, id_param):
    def check(request):
        assert request.url.path == "/api/advert/v3/adverts"
        assert dict(request.url.params) == {"advertIds": "123"}
        return httpx.Response(200, json={"adverts": [{"advertId": 123}]})

    transport(check)
    result = _call("wb_fetch_all", CAMPAIGNS, query={id_param: "123"})
    assert result["items"] == [{"advertId": 123}]
    assert result["pages_fetched"] == 1 and not result["truncated"]


def test_campaigns_follow_opaque_next_and_preserve_filters_on_each_page(transport):
    pages = iter([
        (None, [{"advertId": 123, "settings": {"paymentType": "cpc"}}], "page+2/=opaque"),
        ("page+2/=opaque", [], "page-3"),
        ("page-3", [{"advertId": 456}], ""),
    ])

    def check(request):
        assert request.method == "GET"
        assert request.url.path == "/api/advert/v3/adverts"
        params = dict(request.url.params)
        cursor, rows, nxt = next(pages)
        assert params.pop("next", None) == cursor
        assert params == {"limit": "50", "statuses": "4,9", "paymentType": "cpc"}
        return httpx.Response(200, json={"adverts": rows, "next": nxt})

    transport(check)
    result = _call("wb_fetch_all", CAMPAIGNS, query={"statuses": "4,9", "payment_type": "cpc"}, max_items=2)
    assert result == {"ok": True, "items": [
        {"advertId": 123, "settings": {"paymentType": "cpc"}}, {"advertId": 456}
    ], "pages_fetched": 3, "total_fetched": 2, "truncated": False}


def test_campaign_pagination_flags_cursor_cycles_as_incomplete(transport):
    cursors = iter([(None, "aa"), ("aa", "bb"), ("bb", "aa")])

    def check(request):
        current, following = next(cursors)
        assert request.url.params.get("next") == current
        return httpx.Response(200, json={"adverts": [], "next": following})

    transport(check)
    result = _call("wb_fetch_all", CAMPAIGNS)
    assert result["pages_fetched"] == 3 and result["truncated"]


def test_campaigns_surface_malformed_page_instead_of_returning_empty_success(transport):
    transport(lambda _: httpx.Response(200, json={"adverts": [], "next": {"wrong": "type"}}))
    assert _call("wb_fetch_all", CAMPAIGNS)["error_type"] == "server_error"
