"""Offline contract checks for the December 2026 marketplace migrations."""
import asyncio
import base64
import json
from copy import deepcopy
from unittest.mock import AsyncMock

import httpx
import pytest

from core.client import MarketplaceClient
from core.paginate import fetch_all
from ozon_mcp import server as oz
from ozon_perf_mcp import server as perf
from wb_mcp import server as wb
from yandex_mcp import server as ym


def call(server, name, **args):
    content, _ = asyncio.run(server.mcp.call_tool(name, args))
    return json.loads(content[0].text)


@pytest.mark.parametrize("server,method,path,safety", [
    (oz, "POST", "/v1/report/finance/realization/list", "read"),
    (oz, "POST", "/v1/report/finance/realization/number/posting/create", "write"),
    (oz, "POST", "/v1/product/marking/gtin/delete", "destructive"),
    (oz, "POST", "/v1/fbp/order/direct/timeslot/edit", "write"),
    (perf, "PATCH", "/api/client/campaign/{campaignId}", "write"),
    (wb, "POST", "/api/v3/warehouses", "write"),
    (wb, "POST", "/api/feedbacks/v1/pins", "write"),
    (wb, "POST", "/api/marketplace/v3/dbw/orders/status/cancel", "destructive"),
    (wb, "GET", "/api/content/v3/media/{taskId}/status", "read"),
    (wb, "GET", "/api/advert/v4/fullstats", "read"),
    (wb, "PUT", "/api/advert/v0/autobid", "write"),
    (ym, "POST", "/v3/businesses/{businessId}/reports/info", "read"),
    (ym, "POST", "/v1/businesses/{businessId}/offers/documents/delete", "destructive"),
])
def test_method_classes(server, method, path, safety):
    matches = [s.safety for s in server.catalog.all() if s.path == path and s.method == method]
    assert matches == [safety]


@pytest.mark.parametrize("action", ["activate", "deactivate", "set_bid"])
def test_promotion_get_changes_need_confirmation(monkeypatch, action):
    request = AsyncMock()
    monkeypatch.setattr(perf.client, "request", request)
    path = "/api/client/campaign/all_sku_promo/" + action
    oid = next(e.operation_id for e in perf.catalog.all() if e.path == path)
    for tool in ("call_method", "write_method"):
        assert call(perf, "ozon_perf_" + tool, operation_id=oid)["error"] == "safety_gate"
    assert call(perf, "ozon_perf_get_raw", path=path)["error"] == "safety_gate"
    request.assert_not_called()


def test_direct_labels_return_pdf(monkeypatch):
    pdf = b"%PDF-1.4 test"
    request = AsyncMock(return_value=httpx.Response(200, content=pdf,
                                                    headers={"Content-Type": "application/pdf"}))
    monkeypatch.setattr(httpx.AsyncClient, "request", request)
    spec = oz.catalog.get("ozon_post_v2_posting_fbs_package_label")
    result = asyncio.run(oz.client.call_spec(spec, json_body={"posting_number": ["example"]},
                                            creds_override={"client_id": "example", "api_key": "example"}))
    assert base64.b64decode(result["data"]["file_base64"]) == pdf
    assert request.await_args.kwargs["headers"]["Accept"] == "application/pdf"


def test_market_orders_keep_shop_and_translate_dates(monkeypatch):
    send = AsyncMock(side_effect=[
        {"ok": True, "data": {"campaign": {"business": {"id": 7}}}},
        {"ok": True, "data": {"orders": []}},
    ])
    monkeypatch.setattr(ym.client, "call_spec", send)
    asyncio.run(ym.ym_get_orders(12, "PROCESSING, DELIVERY", "01-12-2026", "2026-12-20"))
    assert send.await_args.args[0].operation_id == "ym_get_business_orders"
    assert send.await_args.kwargs["path_values"] == {"businessId": 7}
    assert send.await_args.kwargs["json_body"] == {
        "campaignIds": [12], "statuses": ["PROCESSING", "DELIVERY"],
        "dates": {"creationDateFrom": "2026-12-01", "creationDateTo": "2026-12-20"},
    }


def test_shop_price_requires_explicit_shop_and_confirmation(monkeypatch):
    send = AsyncMock(return_value={"ok": True, "data": {"status": "OK", "result": {}}})
    monkeypatch.setattr(ym.client, "request", send)
    assert json.loads(asyncio.run(ym.ym_set_price(7, "01", 15)))["error"] == "safety_gate"
    assert json.loads(asyncio.run(ym.ym_set_price(7, "01", 15, confirm_write=True)))["error"] == "invalid_params"
    send.assert_not_called()
    result = asyncio.run(ym.ym_set_price(7, "01", 15, campaign_id=12, confirm_write=True))
    assert json.loads(result)["ok"]
    assert send.await_args.args[2] == "/v3/businesses/7/offer-prices/update"
    assert send.await_args.kwargs["json_body"]["offers"][0]["campaignId"] == 12


@pytest.mark.parametrize("oid", ["ym_update_offer_prices", "ym_update_offer_stocks"])
def test_market_partial_acceptance_is_not_success(monkeypatch, oid):
    rejected = [{"offerId": "02"}]
    send = AsyncMock(return_value={"ok": True, "data": {"status": "OK", "result": {"rejectedOffers": rejected}}})
    monkeypatch.setattr(MarketplaceClient, "call_spec", send)
    result = asyncio.run(ym.client.call_spec(ym.catalog.get(oid)))
    assert not result["ok"] and result["details"]["rejectedOffers"] == rejected


def walk(server, operation_id, pages, **kwargs):
    calls = []
    replies = iter(pages)

    async def send(spec, **args):
        calls.append(deepcopy(args))
        return {"ok": True, "data": next(replies)}

    client = AsyncMock()
    client.call_spec = send
    result = asyncio.run(fetch_all(client, server.catalog.get(operation_id), **kwargs))
    return calls, result


@pytest.mark.parametrize("op,rows", [
    ("ozon_product_list", {"result": {"total_items": 1, "items": [{}], "last_id": "more"}}),
    ("ozon_stocks_info", {"total_items": 1, "total": 5, "items": [{}], "cursor": "more"}),
])
def test_total_items_stops_without_extra_request(op, rows):
    calls, result = walk(oz, op, [rows])
    assert len(calls) == 1 and result["items"] == [{}]


def test_certificate_cursor_is_last_sku():
    calls, result = walk(oz, "ozon_post_v2_product_certificate_products_list", [
        {"total": 2, "products": [{"sku": 5}]}, {"total": 2, "products": [{"sku": 9}]}])
    assert calls[1]["json_body"]["last_id"] == 5
    assert result["total_fetched"] == 2 and not result["truncated"]


def test_marking_limit_and_cursor():
    calls, result = walk(oz, "ozon_post_v1_product_marking_info_list", [
        {"cursor": "more", "response": [1]}, {"response": [2]}])
    assert calls[1]["json_body"] == {"limit": 300, "cursor": "more"}
    assert result["items"] == [1, 2]


@pytest.mark.parametrize("op,nxt,stop", [
    ("wb_post_advert_media_groups_stats", "group2", ""),
    ("wb_fbs_autoreturns_restricted_subcategories", 13, None),
])
def test_wb_next_cursors(op, nxt, stop):
    calls, result = walk(wb, op, [{"data": [1], "next": nxt}, {"data": [2], "next": stop}])
    assert calls[1]["query"]["next"] == nxt
    assert result["items"] == [1, 2]


def test_wb_order_feed_keeps_snapshot():
    first = {"pagination": {"offset": 0, "limit": 2}}
    calls, result = walk(wb, "wb_post_api_analytics_order_feed", [
        {"data": {"snapshotTime": "stamp", "orders": [1, 2]}},
        {"data": {"snapshotTime": "stamp", "orders": []}}], base_body=first)
    assert calls[1]["json_body"]["pagination"] == {"snapshotTime": "stamp", "offset": 2, "limit": 2}
    assert first["pagination"] == {"offset": 0, "limit": 2}
    assert result["items"] == [1, 2]


def test_wb_order_feed_refuses_different_snapshots():
    _, result = walk(wb, "wb_post_api_analytics_order_feed", [
        {"data": {"snapshotTime": "one", "orders": [1]}},
        {"data": {"snapshotTime": "two", "orders": [2]}}])
    assert result["error"] == "server_error"

@pytest.mark.parametrize("oid", [
    "ozon_fbs_unfulfilled_v4", "ozon_fbs_list_v4", "ozon_fbo_list_v3",
    "ozon_post_v1_posting_fbp_list",
])
def test_posting_pages_respect_limits(oid):
    calls, result = walk(oz, oid, [{"postings": [{"id": 1}], "cursor": "end", "has_next": False}])
    assert calls[0]["json_body"]["limit"] == 100
    assert len(calls) == 1 and result["total_fetched"] == 1


def test_accrual_pages_use_last_id_without_limit():
    calls, result = walk(oz, "ozon_finance_accrual_by_day", [
        {"accruals": [1], "last_id": "more"}, {"accruals": [2], "last_id": ""}],
        base_body={"date": "2026-12-01"})
    assert calls[0]["json_body"] == {"date": "2026-12-01", "last_id": ""}
    assert calls[1]["json_body"]["last_id"] == "more"
    assert result["items"] == [1, 2]


def test_wb_supplies_use_query_and_filter_body():
    filters = {"statusIDs": [5]}
    calls, result = walk(wb, "wb_post_api_supplies", [[{"supplyID": 2}], []], base_body=filters)
    assert calls[0]["query"] == {"offset": 0, "limit": 1000}
    assert calls[1]["query"]["offset"] == 1
    assert calls[1]["json_body"] == filters
    assert result["items"] == [{"supplyID": 2}]


@pytest.mark.parametrize("body", [{"pagination": "wrong"}, {"pagination": {"offset": 10}}])
def test_wb_invalid_order_feed_pagination_is_local(body):
    calls, result = walk(wb, "wb_post_api_analytics_order_feed", [], base_body=body)
    assert result["error"] == "invalid_params" and not calls


def test_wb_media_and_pins_wire_formats(monkeypatch):
    sent = []

    async def capture(self, method, url, **options):
        sent.append(self.build_request(method, url, **options))
        return httpx.Response(200, json={"data": {}})

    monkeypatch.setattr(httpx.AsyncClient, "request", capture)
    monkeypatch.setattr(wb.client, "_creds_or_error", lambda: ({"token": "offline"}, None))
    media = {"nmId": 42, "photoNumber": 3, "format": "png",
             "file_base64": base64.b64encode(b"sample").decode("ascii")}
    args = {"operation_id": "wb_post_content_media_file", "body": media}
    assert call(wb, "wb_write_method", **args)["error"] == "safety_gate"
    assert not sent
    assert call(wb, "wb_write_method", **args, confirm_write=True)["ok"]
    assert sent[0].headers["X-Nm-Id"] == "42" and sent[0].headers["X-Photo-Number"] == "3"
    assert sent[0].headers["content-type"].startswith("multipart/form-data")
    data = sent[0].read()
    assert b'name="uploadfile"' in data and b"sample" in data
    pins = [{"feedbackId": "example", "pinMethod": "subscription", "pinOn": "imt"}]
    assert call(wb, "wb_write_method", operation_id="wb_post_api_feedbacks_pins",
                body={"pins": pins}, confirm_write=True)["ok"]
    assert json.loads(sent[1].content) == pins


def test_wb_media_replacement_needs_both_confirmations(monkeypatch):
    send = AsyncMock()
    monkeypatch.setattr(wb.client, "request", send)
    for tool in ("wb_write_method", "wb_delete_method"):
        result = call(wb, tool, operation_id="wb_post_content_media_save", confirm_write=True)
        assert result["error"] == "safety_gate"
    send.assert_not_called()


@pytest.mark.parametrize("server,tool,path,expected", [
    (wb, "wb_write_raw", "/content/v3/media/save", "wb_delete_method"),
    (ym, "ym_write_raw", "/v1/businesses/7/offers/documents/delete", "ym_delete_method"),
    (oz, "ozon_write_raw", "/v1/product/marking/gtin/delete", "ozon_delete_method"),
])
def test_destructive_post_requires_catalog_confirmation(monkeypatch, server, tool, path, expected):
    send = AsyncMock()
    monkeypatch.setattr(server.client, "request", send)
    out = call(server, tool, method="POST", path=path, confirm_write=True)
    assert out["error"] == "safety_gate" and out["details"]["use_tool"] == expected
    send.assert_not_called()


def test_wb_invalid_media_never_reaches_transport(monkeypatch):
    send = AsyncMock()
    monkeypatch.setattr(httpx.AsyncClient, "request", send)
    monkeypatch.setattr(wb.client, "_creds_or_error", lambda: ({"token": "offline"}, None))
    out = call(wb, "wb_write_method", operation_id="wb_post_content_media_file",
               body={"nmId": 42, "photoNumber": 1, "format": "jpg", "file_base64": "!"},
               confirm_write=True)
    assert out["error"] == "invalid_params"
    send.assert_not_called()
