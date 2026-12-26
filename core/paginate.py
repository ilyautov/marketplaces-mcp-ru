"""Auto-pagination walker shared by both servers.

Marketplaces use several cursor styles. This walker covers the common,
machine-friendly ones so an agent can ask for "all" rows without hand-rolling
loops. Anything exotic can still be paged manually via the generic executor.

Supported styles (EndpointSpec.pagination):
- offset          : limit/offset (in body for POST, query for GET); stop on short page
- last_id         : Ozon — body filter, response result.last_id
- cursor          : Ozon v4/v5 — top-level "cursor" token + "total"
- page            : body page/page_size, response result.page_count
- lastchangedate  : WB statistics — query dateFrom = last row's lastChangeDate
- rrdid           : WB finance sales reports — rrdId = last row's rrdId (body
                    for POST), starting from 0; stops on an empty page / 204
- page_query      : Avito — query page=1,2,3… (page size left to the caller /
                    server default); stops on the first empty page
- page_token      : Yandex Market — query pageToken (even on POST), response
                    (result.)paging.nextPageToken; page size is left to the
                    server unless the caller passes ``limit`` in the query
- next_query      : WB adverts v3 — top-level next token echoed in GET query
- none            : single request

Item paths vary per endpoint (result.items, items, result.rows,
result.operations, result.postings, products, ...). The walker reads
EndpointSpec.items_path unless overridden.

Each style has a small adapter. The walker guards against infinite loops by
detecting a repeated cursor and by honouring max_items / max_pages.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

from .client import MarketplaceClient
from .errors import make_error
from .registry import EndpointSpec

DEFAULT_MAX_ITEMS = 10_000
DEFAULT_MAX_PAGES = 200


def _dig(obj: Any, dotted: str) -> Any:
    cur = obj
    for part in dotted.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


def _to_int(value: Any) -> Optional[int]:
    """Best-effort int from an API field; None if it isn't numeric (so a junk
    total/page_count degrades the stop condition instead of crashing the walk)."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


async def fetch_all(
    client: MarketplaceClient,
    spec: EndpointSpec,
    *,
    base_query: Optional[dict[str, Any]] = None,
    base_body: Optional[dict[str, Any]] = None,
    path_values: Optional[dict[str, Any]] = None,
    items_path: Optional[str] = None,
    limit: int = 1000,
    max_items: int = DEFAULT_MAX_ITEMS,
    max_pages: int = DEFAULT_MAX_PAGES,
) -> dict:
    """Walk pages until exhausted, truncated, or limits hit.

    Returns {"ok": True, "items": [...], "total_fetched": n, "pages_fetched": p,
    "truncated": bool} or the canonical error envelope on the first failure.
    """
    style = spec.pagination or "none"
    ipath = items_path or spec.items_path
    is_get = spec.method.upper() == "GET"
    items: list[Any] = []
    pages = 0
    query = dict(base_query or {})
    body = dict(base_body or {})
    seen_cursor: Optional[str] = None
    rrd_seen: set[int] = set()
    next_tokens: set[str] = set()
    # WB treats ID lookup as a separate, single-request mode. Do not add limit
    # or next to a query using either spelling of the campaign ID filter.
    by_ids = style == "next_query" and ("advertIds" in query or "ids" in query)
    if style == "next_query" and not by_ids:
        query.setdefault("limit", min(50, max(1, limit)))
        initial = query.get("next")
        if isinstance(initial, str) and initial:
            next_tokens.add(initial)

    while True:
        # paging params go in the query for GET, the body for POST
        loc = query if is_get else body
        if style == "offset":
            loc.setdefault("limit", limit)
            loc["offset"] = len(items)
        elif style == "cursor":
            loc.setdefault("limit", limit)
            if seen_cursor:
                loc["cursor"] = seen_cursor
        elif style == "last_id":
            loc.setdefault("limit", limit)
            if seen_cursor:
                loc["last_id"] = seen_cursor
        elif style == "page":
            body.setdefault("page_size", limit)
            body["page"] = pages + 1
        elif style == "rrdid":
            loc.setdefault("limit", limit)
            loc.setdefault("rrdId", 0)
            initial_rrd = _to_int(loc["rrdId"])
            if initial_rrd is not None:
                rrd_seen.add(initial_rrd)
        elif style == "page_query":
            query["page"] = pages + 1
        elif style == "page_token":
            # Yandex: the token is a QUERY param for GET and POST alike; the
            # per-endpoint limit ceiling varies (20..200), so we don't force one.
            if seen_cursor:
                query["pageToken"] = seen_cursor

        resp = await client.call_spec(
            spec, path_values=path_values, query=query or None, json_body=body or None
        )
        if not resp.get("ok"):
            return resp  # propagate error envelope

        data = resp["data"]
        page_items = _dig(data, ipath)
        if style == "next_query":
            nxt = _dig(data, "next")
            if not isinstance(page_items, list) or (
                not isinstance(nxt, str) and not (by_ids and nxt is None)
            ):
                return make_error("server_error", "Unexpected WB adverts response: missing list or cursor.",
                                  operation_id=spec.operation_id, endpoint=spec.path)
            items.extend(page_items)
            pages += 1
            if len(items) > max_items:
                return _result(items[:max_items], pages, truncated=True)
            if not nxt:
                return _result(items, pages, truncated=False)
            if by_ids or len(items) >= max_items or pages >= max_pages or nxt in next_tokens:
                return _result(items, pages, truncated=True)
            next_tokens.add(nxt)
            query["next"] = nxt
            continue
        if page_items is None and isinstance(data, list):
            page_items = data
        if style == "rrdid" and page_items:
            # Validate before appending so a repeated page cannot inflate totals.
            last = page_items[-1] if isinstance(page_items, list) else None
            rrd = _to_int(last.get("rrdId")) if isinstance(last, dict) else None
            if rrd is None or rrd in rrd_seen:
                return _result(items, pages + 1, truncated=True)
            loc["rrdId"] = rrd
        page_items = page_items or []
        items.extend(page_items)
        pages += 1

        truncated = len(items) >= max_items or pages >= max_pages
        if truncated:
            return _result(items[:max_items], pages, truncated=True)
        if not page_items:
            return _result(items, pages, truncated=False)

        if style == "rrdid":
            continue  # already advanced before appending
        # advance cursor per style
        if style == "offset":
            # Do NOT stop on a "short" page: servers silently cap page size
            # below the requested limit, so a short page is normal mid-walk.
            # The empty-page check above (and max_items/max_pages) terminates.
            pass
        elif style == "cursor":
            cur = _dig(data, "cursor")
            total = _to_int(_dig(data, "total"))
            if total is not None and len(items) >= total:
                return _result(items, pages, truncated=False)
            if not cur or cur == seen_cursor:
                return _result(items, pages, truncated=False)
            seen_cursor = cur
        elif style == "last_id":
            last_id = _dig(data, "result.last_id") or _dig(data, "last_id")
            if not last_id or last_id == seen_cursor:
                return _result(items, pages, truncated=False)
            seen_cursor = last_id
        elif style == "page":
            page_count = _to_int(_dig(data, "result.page_count") or _dig(data, "page_count"))
            if page_count and pages >= page_count:
                return _result(items, pages, truncated=False)
        elif style == "lastchangedate":
            last = page_items[-1]
            lcd = last.get("lastChangeDate") if isinstance(last, dict) else None
            if not lcd or lcd == seen_cursor:
                return _result(items, pages, truncated=False)
            seen_cursor = lcd
            query["dateFrom"] = lcd
        elif style == "page_query":
            has_more = _dig(data, "hasMore")
            if has_more is False:
                return _result(items, pages, truncated=False)
        elif style == "page_token":
            nxt = _dig(data, "result.paging.nextPageToken") or _dig(data, "paging.nextPageToken")
            if not nxt or nxt == seen_cursor:
                return _result(items, pages, truncated=False)
            seen_cursor = nxt
        else:  # none / unsupported -> single page
            return _result(items, pages, truncated=False)


def _result(items: list[Any], pages: int, *, truncated: bool) -> dict:
    return {
        "ok": True,
        "items": items,
        "total_fetched": len(items),
        "pages_fetched": pages,
        "truncated": truncated,
    }
