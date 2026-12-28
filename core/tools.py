"""Generic MCP tool layer, registered identically for every marketplace.

Given a FastMCP instance, a MarketplaceClient and a Catalog, this wires up the
schema-driven meta-tools that turn hundreds of endpoints into a handful of
high-leverage tools:

    {svc}_check_auth        verify credentials are present (no secrets echoed)
    {svc}_list_sections     browse the API by section
    {svc}_get_section       list endpoints in one section
    {svc}_search_methods    token search across the catalog (RU/EN)
    {svc}_describe_method    full spec for one operation_id
    {svc}_call_method       run a catalog endpoint that only reads
    {svc}_write_method      run a catalog endpoint that writes (confirmed)
    {svc}_delete_method     run a catalog endpoint that destroys (confirmed)
    {svc}_get_raw           GET/HEAD/OPTIONS on ANY path (full coverage)
    {svc}_write_raw         POST/PUT/PATCH on ANY path (confirmed)
    {svc}_delete_raw        DELETE on ANY path (confirmed)
    {svc}_fetch_all         auto-paginate a catalog endpoint

Reads and writes are separate tools on purpose. One tool taking both a GET and
a DELETE is rejected by the Claude connectors directory, and it also forced a
confirmation prompt onto plain reads, because the tool had to be annotated
destructive at all times.

Typed convenience tools live in each service's server.py and call the same
client underneath.
"""
from __future__ import annotations

import inspect
import json
import posixpath
import re
from typing import Any, Optional
from urllib.parse import unquote

from mcp.server.fastmcp import FastMCP

from .client import MarketplaceClient
from .errors import make_error
from .paginate import fetch_all as _fetch_all
from .registry import Catalog
from .safety import check_gate, infer_safety


def _j(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def _describing_tool(mcp: FastMCP, subs: dict[str, str]):
    """`@mcp.tool` с подстановкой в описание.

    FastMCP берёт описание прямо из докстроки, поэтому литерал `{svc}` уезжал к
    модели как есть: она читала «see {svc}_search_methods» и не могла понять,
    какой инструмент звать. Здесь плейсхолдеры раскрываются, а отступ докстроки
    снимается, чтобы описание не приезжало лесенкой.
    """
    def tool(**kw):
        def deco(fn):
            if "description" not in kw:
                text = inspect.cleandoc(fn.__doc__ or "")
                for k, v in subs.items():
                    text = text.replace(k, v)
                kw["description"] = text
            return mcp.tool(**kw)(fn)
        return deco
    return tool


def register_generic_tools(
    mcp: FastMCP,
    *,
    svc: str,
    client: MarketplaceClient,
    catalog: Catalog,
    key_help: str = "",
    entities: Optional[Any] = None,
) -> None:
    """Register the 8 generic tools under the `{svc}_` prefix.

    key_help: human note on where to obtain the API keys (shown by check_auth).
    entities: EntityIndex instance (optional); enables the *_map tool overview.
    """

    # Пример пути берём из самого каталога сервиса: раньше в описании стоял
    # адрес Wildberries, и его видели пользователи hh.ru, Диадока и СБИС.
    _reads = [e for e in catalog.all() if e.method.upper() == "GET" and e.safety == "read"]
    # Some catalog operations require more confirmation than the verb suggests,
    # e.g. Ozon Performance GETs and POSTs that delete or replace existing data.
    _catalog_only = []
    for spec in catalog.all():
        verb = spec.method.upper()
        if (verb == "GET" and spec.safety != "read") or (
            verb in {"POST", "PUT", "PATCH"} and spec.safety == "destructive"
        ):
            parts = re.split(r"\{[^{}]+\}", spec.path)
            _catalog_only.append((verb, re.compile("[^/]+".join(map(re.escape, parts))), spec))
    # Пример должен читаться с ходу, поэтому берём самый короткий путь без
    # подстановок; если у сервиса таких нет, сгодится любой самый короткий.
    _plain = [e.path for e in _reads if "{" not in e.path]
    _example_path = min(_plain or [e.path for e in _reads] or ["/"], key=len)
    _api_docs = getattr(client.config, "api_docs", "") or ""
    tool = _describing_tool(mcp, {
        "{svc}": svc,
        "{example_path}": _example_path,
        "{api_docs_line}": (f"Target API: {_api_docs}" if _api_docs
                            else "Target API: the service this server is built for"),
    })

    @tool(
        name=f"{svc}_check_auth",
        annotations={"title": f"{svc.upper()} check credentials",
                     "readOnlyHint": True, "openWorldHint": False},
    )
    async def check_auth() -> str:
        """Check whether the required credentials are present in the environment.

        Does NOT reveal secret values — only reports which variables are set.
        Returns JSON: {"ready": bool, "missing": [str], "required": [str]}.
        """
        creds, source = client.config.resolve_creds()
        missing = [f for f in client.config.fields if not creds.get(f)]
        cabinets = client.config.store.list_cabinets(client.config.name)
        return _j({
            "ready": not missing,
            "active_cabinet": cabinets["active"],
            "source": source,  # cabinet name, "env", or "none"
            "cabinets": cabinets["cabinets"],
            "missing_fields": missing,
            "hint": (f"Add a cabinet with {svc}_add_cabinet, switch with "
                     f"{svc}_use_cabinet, or run install.py."),
            "where_to_get_keys": key_help,
        })

    @tool(
        name=f"{svc}_list_sections",
        annotations={"title": f"{svc.upper()} list sections",
                     "readOnlyHint": True, "openWorldHint": False},
    )
    async def list_sections() -> str:
        """List API sections and how many catalog endpoints each contains."""
        return _j({"sections": catalog.sections(), "total_endpoints": len(catalog.all())})

    @tool(
        name=f"{svc}_get_section",
        annotations={"title": f"{svc.upper()} get section",
                     "readOnlyHint": True, "openWorldHint": False},
    )
    async def get_section(section: str) -> str:
        """List all endpoints in one section.

        Args:
            section: section name (see {svc}_list_sections), e.g. "statistics".
        Returns JSON list of {operation_id, method, path, safety, summary}.
        """
        specs = catalog.in_section(section)
        if not specs:
            return _j({"error": "not_found", "message": f"No section '{section}'.",
                       "available": list(catalog.sections().keys())})
        return _j({"section": section, "endpoints": [s.to_summary_dict() for s in specs]})

    @tool(
        name=f"{svc}_search_methods",
        annotations={"title": f"{svc.upper()} search methods",
                     "readOnlyHint": True, "openWorldHint": False},
    )
    async def search_methods(query: str, limit: int = 15) -> str:
        """Search the endpoint catalog by keyword (works in Russian and English).

        Args:
            query: free text, e.g. "остатки", "stocks", "update price".
            limit: max results (1-50).
        Returns JSON list of matching endpoints (best first).
        """
        limit = max(1, min(50, limit))
        specs = catalog.search(query, limit=limit)
        return _j({"query": query, "count": len(specs),
                   "results": [s.to_summary_dict() for s in specs]})

    @tool(
        name=f"{svc}_map",
        annotations={"title": f"{svc.upper()} capabilities map",
                     "readOnlyHint": True, "openWorldHint": False},
    )
    async def entity_map(entity: str = "") -> str:
        """The big picture: business entities this API covers and the go-to
        methods for each. Call with no args to see the whole map ("you are
        here"); pass entity="reviews" (or stocks/prices/orders/…) to list every
        method of one entity. Use this before guessing — it orients you fast.
        """
        ents = entities.entities if entities is not None else []
        by_key: dict[str, list] = {}
        for s in catalog.all():
            for k in (s.entity or ["other"]):
                by_key.setdefault(k, []).append(s)
        if entity:
            specs = by_key.get(entity, [])
            return _j({"entity": entity, "count": len(specs),
                       "methods": [s.to_summary_dict() for s in specs]})
        out = []
        for e in ents:
            specs = by_key.get(e["key"], [])
            if not specs:
                continue
            headline = [s for s in specs if s.operation_id in e.get("headline", [])]
            # Fallback: surface read methods first so the map answers "how do I
            # see X" before "how do I change/delete X".
            ordered = sorted(specs, key=lambda s: 0 if s.safety == "read" else 1)
            shown = headline or ordered[:5]
            out.append({
                "key": e["key"], "title_ru": e["title_ru"],
                "title_en": e["title_en"], "synonyms": e["synonyms"],
                "method_count": len(specs),
                "headline": [s.to_summary_dict() for s in shown],
            })
        if by_key.get("other"):
            out.append({"key": "other", "title_ru": "Прочее", "title_en": "Other",
                        "synonyms": [], "method_count": len(by_key["other"]),
                        "headline": []})
        return _j({"service": svc, "entities": out})

    @tool(
        name=f"{svc}_describe_method",
        annotations={"title": f"{svc.upper()} describe method",
                     "readOnlyHint": True, "openWorldHint": False},
    )
    async def describe_method(operation_id: str) -> str:
        """Return the full catalog record for one endpoint: method, host, path,
        scope, safety level, pagination style, rate limit, params and doc URL."""
        spec = catalog.get(operation_id)
        if not spec:
            hits = catalog.search(operation_id, limit=5)
            return _j({"error": "not_found", "operation_id": operation_id,
                       "did_you_mean": [s.operation_id for s in hits]})
        return _j({
            "operation_id": spec.operation_id, "section": spec.section,
            "entity": spec.entity,
            "method": spec.method, "host": spec.host, "path": spec.path,
            "path_params": spec.path_params, "scope": spec.scope,
            "safety": spec.safety, "pagination": spec.pagination,
            "rate_limit": spec.rate_limit, "summary": spec.summary,
            "params": spec.params, "doc": spec.doc,
        })

    def _wrong_class(spec, actual: str, wanted: str) -> dict:
        """Понятный отказ вместо молчаливого исполнения не тем инструментом."""
        right = {"read": f"{svc}_call_method", "write": f"{svc}_write_method",
                 "destructive": f"{svc}_delete_method"}[actual]
        return make_error(
            "safety_gate",
            f"{spec.operation_id} is a {actual.upper()} operation, and "
            f"{svc}_{wanted}_method only runs {wanted.replace('call', 'read')} ones. "
            f"Call {right} instead. Nothing was sent.",
            operation_id=spec.operation_id, endpoint=spec.path, retryable=False,
            details={"use_tool": right, "safety": actual, "http_call_skipped": True},
        )

    async def _run_spec(operation_id, allowed: str, wanted: str, *, path_values,
                        query, body, confirm_write=True,
                        i_understand_this_modifies_data=True) -> str:
        spec = catalog.get(operation_id)
        if not spec:
            hits = catalog.search(operation_id, limit=5)
            return _j({"error": "not_found", "operation_id": operation_id,
                       "did_you_mean": [s.operation_id for s in hits]})
        # Класс берём с полом по глаголу: каталог, ошибочно пометивший DELETE
        # чтением, не должен протащить удаление в read-only инструмент.
        actual = infer_safety(spec.method, spec.safety)
        if actual != allowed:
            return _j(_wrong_class(spec, actual, wanted))
        gate = check_gate(
            actual, confirm_write=confirm_write,
            i_understand_this_modifies_data=i_understand_this_modifies_data,
            operation_id=spec.operation_id, endpoint=spec.path,
        )
        if gate:
            return _j(gate)
        return _j(await client.call_spec(
            spec, path_values=path_values, query=query, json_body=body))

    @tool(
        name=f"{svc}_call_method",
        annotations={"title": f"{svc.upper()} read catalog method",
                     "readOnlyHint": True, "openWorldHint": True},
    )
    async def call_method(
        operation_id: str,
        path_values: Optional[dict] = None,
        query: Optional[dict] = None,
        body: Optional[dict] = None,
    ) -> str:
        """Execute one READ endpoint from the catalog by operation_id.

        {api_docs_line}.

        Reads only: nothing here changes data, so it runs without confirmation.
        To change data use {svc}_write_method, to delete use {svc}_delete_method.

        Args:
            operation_id: id from the catalog (see {svc}_search_methods).
            path_values: values for {placeholders} in the path.
            query: query-string parameters.
            body: JSON request body (a few read endpoints take one).
        Returns JSON: {"ok": true, "status", "data"} or the error envelope.
        """
        return await _run_spec(operation_id, "read", "call", path_values=path_values,
                               query=query, body=body)

    @tool(
        name=f"{svc}_write_method",
        annotations={"title": f"{svc.upper()} write catalog method",
                     "readOnlyHint": False, "destructiveHint": False,
                     "openWorldHint": True},
    )
    async def write_method(
        operation_id: str,
        path_values: Optional[dict] = None,
        query: Optional[dict] = None,
        body: Optional[dict] = None,
        confirm_write: bool = False,
    ) -> str:
        """Execute one WRITE endpoint from the catalog: create or update data.

        {api_docs_line}.

        Requires confirm_write=true; nothing is sent without it. Irreversible
        operations live in {svc}_delete_method, reads in {svc}_call_method.

        Args:
            operation_id: id from the catalog (see {svc}_search_methods).
            path_values: values for {placeholders} in the path.
            query: query-string parameters.
            body: JSON request body.
            confirm_write: must be true.
        Returns JSON: {"ok": true, "status", "data"} or the error envelope.
        """
        return await _run_spec(operation_id, "write", "write", path_values=path_values,
                               query=query, body=body, confirm_write=confirm_write)

    @tool(
        name=f"{svc}_delete_method",
        annotations={"title": f"{svc.upper()} destructive catalog method",
                     "readOnlyHint": False, "destructiveHint": True,
                     "openWorldHint": True},
    )
    async def delete_method(
        operation_id: str,
        path_values: Optional[dict] = None,
        query: Optional[dict] = None,
        body: Optional[dict] = None,
        confirm_write: bool = False,
        i_understand_this_modifies_data: bool = False,
    ) -> str:
        """Execute one DESTRUCTIVE endpoint: deletes or irreversibly changes data.

        {api_docs_line}.

        Both confirm_write=true and i_understand_this_modifies_data=true are
        required; nothing is sent without both.

        Args:
            operation_id: id from the catalog (see {svc}_search_methods).
            path_values: values for {placeholders} in the path.
            query: query-string parameters.
            body: JSON request body.
            confirm_write: must be true.
            i_understand_this_modifies_data: must be true.
        Returns JSON: {"ok": true, "status", "data"} or the error envelope.
        """
        return await _run_spec(
            operation_id, "destructive", "delete", path_values=path_values,
            query=query, body=body, confirm_write=confirm_write,
            i_understand_this_modifies_data=i_understand_this_modifies_data)

    async def _run_raw(method: str, allowed: str, *, path, host, query, body,
                       confirm_write=True,
                       i_understand_this_modifies_data=True) -> str:
        verb = (method or "").upper()
        if verb not in {"GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"}:
            return _j(make_error("invalid_params", "Unsupported HTTP method.",
                                 endpoint=path, retryable=False))
        if _catalog_only:
            target = posixpath.normpath("/" + unquote(path.split("?", 1)[0].split("#", 1)[0]).lstrip("/"))
            for catalog_verb, pattern, spec in _catalog_only:
                if catalog_verb == ("GET" if verb == "HEAD" else verb) and pattern.fullmatch(target):
                    tool_name = "delete_method" if spec.safety == "destructive" else "write_method"
                    return _j(make_error(
                        "safety_gate", "Use the catalog operation with confirmation.",
                        operation_id=spec.operation_id, endpoint=spec.path,
                        details={"http_call_skipped": True, "use_tool": f"{svc}_{tool_name}"}))
        actual = infer_safety(verb, None)
        if actual != allowed:
            right = {"read": f"{svc}_get_raw", "write": f"{svc}_write_raw",
                     "destructive": f"{svc}_delete_raw"}[actual]
            return _j(make_error(
                "safety_gate",
                f"{verb} is a {actual.upper()} verb. Call {right} instead. "
                "Nothing was sent.",
                endpoint=path, retryable=False,
                details={"use_tool": right, "safety": actual,
                         "http_call_skipped": True}))
        gate = check_gate(
            actual, confirm_write=confirm_write,
            i_understand_this_modifies_data=i_understand_this_modifies_data,
            endpoint=path)
        if gate:
            return _j(gate)
        return _j(await client.request(
            verb, host or catalog.default_host, path, query=query, json_body=body))

    @tool(
        name=f"{svc}_get_raw",
        annotations={"title": f"{svc.upper()} read raw path",
                     "readOnlyHint": True, "openWorldHint": True},
    )
    async def get_raw(
        path: str,
        method: str = "GET",
        host: Optional[str] = None,
        query: Optional[dict] = None,
        body: Optional[dict] = None,
    ) -> str:
        """Read ANY endpoint by path, including ones missing from the catalog.

        {api_docs_line}.

        Safe verbs only (GET, HEAD, OPTIONS). To change data use
        {svc}_write_raw, to delete use {svc}_delete_raw.

        Args:
            path: full path beginning with '/', e.g. "{example_path}".
            method: safe verb, GET by default.
            host: host override; defaults to the service's default host.
            query: query-string parameters.
            body: JSON request body (rare on reads; some APIs want one).
        Returns JSON: {"ok": true, "status", "data"} or the error envelope.
        """
        return await _run_raw(method, "read", path=path, host=host, query=query,
                              body=body)

    @tool(
        name=f"{svc}_write_raw",
        annotations={"title": f"{svc.upper()} write raw path",
                     "readOnlyHint": False, "destructiveHint": False,
                     "openWorldHint": True},
    )
    async def write_raw(
        method: str,
        path: str,
        host: Optional[str] = None,
        query: Optional[dict] = None,
        body: Optional[dict] = None,
        confirm_write: bool = False,
    ) -> str:
        """Create or update data at ANY path, including paths not in the catalog.

        {api_docs_line}.

        POST, PUT and PATCH only; requires confirm_write=true.

        Args:
            method: POST, PUT or PATCH.
            path: full path beginning with '/'.
            host: host override; defaults to the service's default host.
            query: query-string parameters.
            body: JSON request body.
            confirm_write: must be true.
        Returns JSON: {"ok": true, "status", "data"} or the error envelope.
        """
        return await _run_raw(method, "write", path=path, host=host, query=query,
                              body=body, confirm_write=confirm_write)

    @tool(
        name=f"{svc}_delete_raw",
        annotations={"title": f"{svc.upper()} destructive raw path",
                     "readOnlyHint": False, "destructiveHint": True,
                     "openWorldHint": True},
    )
    async def delete_raw(
        path: str,
        method: str = "DELETE",
        host: Optional[str] = None,
        query: Optional[dict] = None,
        body: Optional[dict] = None,
        confirm_write: bool = False,
        i_understand_this_modifies_data: bool = False,
    ) -> str:
        """Delete data at ANY path, including paths not in the catalog.

        {api_docs_line}.

        DELETE only. Both confirm_write=true and
        i_understand_this_modifies_data=true are required.

        Args:
            path: full path beginning with '/'.
            method: DELETE.
            host: host override; defaults to the service's default host.
            query: query-string parameters.
            body: JSON request body.
            confirm_write: must be true.
            i_understand_this_modifies_data: must be true.
        Returns JSON: {"ok": true, "status", "data"} or the error envelope.
        """
        return await _run_raw(
            method, "destructive", path=path, host=host, query=query, body=body,
            confirm_write=confirm_write,
            i_understand_this_modifies_data=i_understand_this_modifies_data)

    @tool(
        name=f"{svc}_fetch_all",
        annotations={"title": f"{svc.upper()} fetch all pages",
                     "readOnlyHint": True, "openWorldHint": True},
    )
    async def fetch_all_tool(
        operation_id: str,
        query: Optional[dict] = None,
        body: Optional[dict] = None,
        path_values: Optional[dict] = None,
        items_path: Optional[str] = None,
        limit: int = 1000,
        max_items: int = 10000,
    ) -> str:
        """Auto-paginate a read endpoint and return every row in one response.

        Handles offset, last_id, last SKU, cursor, page, pageToken, WB lastChangeDate,
        rrdId, order-feed snapshots and next cursors. Check truncated before summing.
        When filtering WB finance fields, include rrdId.

        Args:
            operation_id: a read endpoint from the catalog.
            query / body / path_values: base parameters (cursor fields are managed).
            items_path: override the array path (default: the endpoint's own).
            limit: page size to request.
            max_items: hard cap to protect context (default 10000).
        Returns JSON: {"ok", "items", "total_fetched", "pages_fetched", "truncated"}.
        """
        spec = catalog.get(operation_id)
        if not spec:
            return _j({"error": "not_found", "operation_id": operation_id})
        # Verb-floor defense in depth (same as call_method): a mutating verb
        # mislabelled `read` in the catalog must not be looped over unconfirmed.
        if infer_safety(spec.method, spec.safety) != "read":
            return _j({"error": "invalid_params",
                       "message": "fetch_all only runs read endpoints; "
                                  f"{operation_id} is a {spec.method} write."})
        resp = await _fetch_all(
            client, spec, base_query=query, base_body=body, path_values=path_values,
            items_path=items_path, limit=limit, max_items=max_items,
        )
        return _j(resp)


def _dig(data: Any, dotted: str) -> Any:
    """Follow a dotted path into nested dicts; return None if any hop misses."""
    cur = data
    for part in dotted.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


async def fetch_shop_name(catalog: Optional[Catalog], client: MarketplaceClient,
                          creds: dict) -> Optional[str]:
    """Best-effort shop name from the marketplace's seller-info endpoint, using
    the given (possibly not-yet-stored) creds. Returns None on any problem —
    never raises. A failure here never blocks saving the key (the token may
    simply lack the seller-info scope)."""
    whoami = getattr(client.config, "whoami", None)
    if not whoami or catalog is None:
        return None
    op_id, name_fields = whoami
    spec = catalog.get(op_id)
    if spec is None:
        return None
    try:
        body = None if spec.method.upper() in ("GET", "HEAD") else {}
        resp = await client.call_spec(spec, json_body=body, creds_override=creds)
    except Exception:  # noqa: BLE001 — naming is best-effort, never fatal
        return None
    if not isinstance(resp, dict) or not resp.get("ok"):
        return None
    data = resp.get("data")
    for f in name_fields:
        val = _dig(data, f)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _consent_block(svc: str, consent: bool) -> Optional[dict]:
    """Return an error dict if the chat-secret consent flag is not set, else None.

    Putting a key into a chat tool means it lands in the transcript. We require
    explicit acknowledgement and point at the safe door (the installer)."""
    if consent:
        return None
    return {
        "error": "consent_required",
        "message": (
            "This puts the API key into the chat transcript (the provider keeps "
            "chat history). If that's acceptable — use a scoped key and rotate it "
            "if exposed — call again with i_understand_key_goes_to_chat=true. "
            f"Safer alternative (key never enters chat): run the installer "
            f"(install.py / double-click)."),
        "safe_alternative": "installer",
    }


async def _store_key_core(*, config, catalog: Optional[Catalog],
                          client: MarketplaceClient, credentials: dict,
                          cabinet: str, consent: bool) -> dict:
    """Shared logic for the consented, auto-naming chat key tools. Testable
    without the MCP layer. Resolution order for the target cabinet:
    explicit name -> active cabinet -> shop name from API -> "main"."""
    block = _consent_block(config.name, consent)
    if block:
        return block
    missing = [f for f in config.fields if not credentials.get(f)]
    if missing:
        return {"error": "invalid_params",
                "message": f"Missing required field(s): {', '.join(missing)}.",
                "fields_needed": config.fields}
    clean = {f: str(credentials[f]) for f in config.fields}
    shop = await fetch_shop_name(catalog, client, clean)
    active = config.store.list_cabinets(config.name).get("active")
    target = cabinet or active or shop or "main"
    config.store.add_cabinet(config.name, target, clean, make_active=True)
    info = config.store.list_cabinets(config.name)
    return {
        "ok": True,
        "cabinet": target,
        "shop_name": shop,
        "validated": shop is not None,
        "note": (f"Shop confirmed: {shop}." if shop else
                 "Saved. Couldn't fetch the shop name (the key may lack that "
                 "scope, or the lookup isn't live-verified for this marketplace) "
                 "— the key is stored anyway."),
        "active": info["active"],
        "cabinets": info["cabinets"],
    }


def register_cabinet_tools(mcp: FastMCP, *, svc: str, client: MarketplaceClient,
                           catalog: Optional[Catalog] = None) -> None:
    """Register cabinet-management tools so students can add/switch credentials
    from chat without editing files. Keys are stored locally (chmod 600)."""
    config = client.config

    tool = _describing_tool(mcp, {"{svc}": svc})

    @tool(
        name=f"{svc}_list_cabinets",
        annotations={"title": f"{svc.upper()} list cabinets",
                     "readOnlyHint": True, "openWorldHint": False},
    )
    async def list_cabinets() -> str:
        """List configured cabinets for this marketplace and which one is active.

        Returns JSON: {"active": str|null, "cabinets": [names], "fields_needed": [...]}.
        Secret values are never returned.
        """
        info = config.store.list_cabinets(config.name)
        return _j({**info, "fields_needed": config.fields})

    @tool(
        name=f"{svc}_add_cabinet",
        annotations={"title": f"{svc.upper()} add cabinet",
                     "readOnlyHint": False, "destructiveHint": False,
                     "idempotentHint": True, "openWorldHint": False},
    )
    async def add_cabinet(credentials: dict, name: str = "",
                          i_understand_key_goes_to_chat: bool = False) -> str:
        """Add or update a cabinet (a named set of API credentials), from chat.

        ⚠️ This puts the key into the chat transcript — requires
        i_understand_key_goes_to_chat=true. The terminal-free safe alternative is
        the installer (install.py / double-click), where the key never enters chat.

        Args:
            credentials: dict with the required fields for this service
                ({fields}). For Ozon: {{"client_id": "...", "api_key": "..."}};
                for WB: {{"token": "..."}}.
            name: optional label. If omitted, the cabinet is named after the real
                shop name fetched from the marketplace (falls back to "main").
            i_understand_key_goes_to_chat: must be true to proceed.
        Saved to ~/.marketplace-mcp/cabinets.json (local, chmod 600), never echoed.
        """
        res = await _store_key_core(
            config=config, catalog=catalog, client=client,
            credentials=credentials, cabinet=name,
            consent=i_understand_key_goes_to_chat)
        return _j(res)

    @tool(
        name=f"{svc}_set_key",
        annotations={"title": f"{svc.upper()} set / rotate key",
                     "readOnlyHint": False, "destructiveHint": False,
                     "idempotentHint": True, "openWorldHint": False},
    )
    async def set_key(credentials: dict, cabinet: str = "",
                      i_understand_key_goes_to_chat: bool = False) -> str:
        """Change / rotate the API key from chat (e.g. the old one expired or
        leaked).

        ⚠️ The key goes into the chat transcript — requires
        i_understand_key_goes_to_chat=true. The safe, terminal-free alternative
        is the installer, where the key never enters chat. Use a scoped key and
        rotate it in the seller cabinet if it was exposed.

        Args:
            credentials: dict with the required fields ({fields}).
            cabinet: which cabinet to update. Default: the active one (so "my key
                expired" just works). If there is none, the cabinet is named from
                the marketplace's shop name, else "main".
            i_understand_key_goes_to_chat: must be true to proceed.
        On success the key is validated against the marketplace and the shop name
        is reported. Saved locally (chmod 600), never echoed back.
        """
        res = await _store_key_core(
            config=config, catalog=catalog, client=client,
            credentials=credentials, cabinet=cabinet,
            consent=i_understand_key_goes_to_chat)
        return _j(res)

    @tool(
        name=f"{svc}_use_cabinet",
        annotations={"title": f"{svc.upper()} switch cabinet",
                     "readOnlyHint": False, "idempotentHint": True,
                     "openWorldHint": False},
    )
    async def use_cabinet(name: str) -> str:
        """Switch the active cabinet. Subsequent API calls use its credentials.

        Args:
            name: the cabinet to activate (see {svc}_list_cabinets).
        """
        ok = config.store.set_active(config.name, name)
        if not ok:
            info = config.store.list_cabinets(config.name)
            return _j({"error": "not_found", "name": name,
                       "available": info["cabinets"]})
        return _j({"ok": True, "active": name})

    @tool(
        name=f"{svc}_remove_cabinet",
        annotations={"title": f"{svc.upper()} remove cabinet",
                     "readOnlyHint": False, "destructiveHint": True,
                     "openWorldHint": False},
    )
    async def remove_cabinet(name: str) -> str:
        """Delete a stored cabinet. If it was active, another becomes active.

        Args:
            name: the cabinet to remove.
        """
        ok = config.store.remove_cabinet(config.name, name)
        info = config.store.list_cabinets(config.name)
        return _j({"ok": ok, "removed": name if ok else None,
                   "active": info["active"], "cabinets": info["cabinets"]})
