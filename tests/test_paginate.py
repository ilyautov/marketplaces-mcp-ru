"""Pagination walker correctness — all offline with a fake client.

Covers review findings:
  - offset paging must not stop early when the server caps page size below the
    requested limit (silent data loss);
  - a non-numeric total/page_count must not crash the walk with ValueError.
"""
from __future__ import annotations

import asyncio

from core.paginate import fetch_all
from core.registry import EndpointSpec


class _FakeClient:
    """Serves canned pages. Records the offsets/pages requested."""
    def __init__(self, responder):
        self._responder = responder

    async def call_spec(self, spec, *, path_values=None, query=None, json_body=None):
        loc = query or {} if spec.method.upper() == "GET" else (json_body or {})
        return {"ok": True, "status": 200, "data": self._responder(loc)}


def _offset_spec():
    return EndpointSpec(operation_id="op", method="GET",
                        host="h", path="/x", pagination="offset",
                        items_path="items")


def test_offset_does_not_stop_when_server_caps_page_size():
    """Walker asks for limit=1000; server hands back at most 100 per page.
    All 250 rows must be collected, not just the first 100."""
    TOTAL = 250
    SERVER_CAP = 100
    rows = list(range(TOTAL))

    def responder(loc):
        offset = loc.get("offset", 0)
        limit = min(loc.get("limit", 0), SERVER_CAP)
        return {"items": rows[offset:offset + limit]}

    out = asyncio.run(fetch_all(_FakeClient(responder), _offset_spec(), limit=1000))
    assert out["ok"] is True
    assert out["total_fetched"] == TOTAL, out["total_fetched"]
    assert out["truncated"] is False


def test_offset_stops_on_empty_page():
    rows = list(range(30))

    def responder(loc):
        offset = loc.get("offset", 0)
        limit = loc.get("limit", 1000)
        return {"items": rows[offset:offset + limit]}

    out = asyncio.run(fetch_all(_FakeClient(responder), _offset_spec(), limit=1000))
    assert out["total_fetched"] == 30


def test_cursor_nonnumeric_total_does_not_crash():
    spec = EndpointSpec(operation_id="op", method="POST", host="h", path="/x",
                        pagination="cursor", items_path="items")
    pages = [
        {"items": [1, 2], "cursor": "c1", "total": "lots"},   # bad total
        {"items": [3], "cursor": "", "total": "lots"},
    ]
    seq = iter(pages)

    def responder(loc):
        return next(seq)

    out = asyncio.run(fetch_all(_FakeClient(responder), spec, limit=100))
    assert out["ok"] is True
    assert out["total_fetched"] == 3


def test_page_style_nonnumeric_page_count_does_not_crash():
    spec = EndpointSpec(operation_id="op", method="POST", host="h", path="/x",
                        pagination="page", items_path="items")
    pages = [
        {"items": [1, 2], "page_count": "many"},
        {"items": [], "page_count": "many"},
    ]
    seq = iter(pages)

    def responder(loc):
        return next(seq)

    out = asyncio.run(fetch_all(_FakeClient(responder), spec, limit=100))
    assert out["ok"] is True
    assert out["total_fetched"] == 2


def _rrdid_spec():
    return EndpointSpec(operation_id="op", method="POST", host="h", path="/x",
                        pagination="rrdid")


def test_rrdid_walks_from_zero_by_last_row_id():
    """WB finance detailed report: body rrdId starts at 0, then the rrdId of the
    last row; an empty page (HTTP 204) ends the walk."""
    rows = [{"rrdId": i} for i in range(1, 8)]
    seen = []

    def responder(loc):
        seen.append(loc["rrdId"])
        start = loc["rrdId"]
        page = [r for r in rows if r["rrdId"] > start][:3]
        return page or None

    out = asyncio.run(fetch_all(_FakeClient(responder), _rrdid_spec(), limit=3))
    assert out["ok"] is True
    assert out["total_fetched"] == 7
    assert out["truncated"] is False
    assert seen == [0, 3, 6, 7]


def test_rrdid_stops_when_cursor_repeats():
    def responder(loc):
        return [{"rrdId": 5}]

    out = asyncio.run(fetch_all(_FakeClient(responder), _rrdid_spec(), limit=1))
    assert out["ok"] is True
    assert out["pages_fetched"] == 2
    assert out["items"] == [{"rrdId": 5}]
    assert out["truncated"] is True


def test_rrdid_missing_cursor_is_incomplete():
    out = asyncio.run(fetch_all(_FakeClient(lambda _: [{"amount": 9}]), _rrdid_spec()))
    assert out["truncated"] is True
    assert out["items"] == []


def test_rrdid_cycle_with_resume_cursor():
    def responder(loc):
        return [{"rrdId": 8 if loc["rrdId"] == 7 else 7}]

    out = asyncio.run(fetch_all(_FakeClient(responder), _rrdid_spec(), base_body={"rrdId": 7}))
    assert out["truncated"] is True
    assert out["items"] == [{"rrdId": 8}]
