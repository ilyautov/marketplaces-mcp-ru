"""Terminal-free cabinet & key lifecycle (#7): consent gate, auto-naming, upsert.

Tests the plain core functions (the MCP tools are thin wrappers over them).
Async helpers are driven with asyncio.run(), matching the project's test style.
"""
from __future__ import annotations

import asyncio
import importlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.credentials import CredentialStore  # noqa: E402
from core.tools import _consent_block, _dig, _store_key_core, fetch_shop_name  # noqa: E402


# --- fakes ----------------------------------------------------------------
class FakeSpec:
    def __init__(self, method="GET"):
        self.method = method


class FakeCatalog:
    def __init__(self, spec):
        self._spec = spec

    def get(self, op_id):
        return self._spec


class FakeClient:
    """Minimal client: carries a config and returns a canned call_spec result."""
    def __init__(self, config, result=None, raises=False):
        self.config = config
        self._result = result
        self._raises = raises
        self.last_creds = None

    async def call_spec(self, spec, *, json_body=None, creds_override=None):
        self.last_creds = creds_override
        if self._raises:
            raise RuntimeError("boom")
        return self._result


def make_config(tmp_path, *, name="wb", fields=("token",), whoami=None):
    store = CredentialStore(path=tmp_path / "cabinets.json")
    return SimpleNamespace(name=name, fields=list(fields), store=store, whoami=whoami)


# --- consent gate ---------------------------------------------------------
def test_consent_block_requires_flag():
    block = _consent_block("wb", consent=False)
    assert block and block["error"] == "consent_required"
    assert block["safe_alternative"] == "installer"
    assert _consent_block("wb", consent=True) is None


# --- dotted dig -----------------------------------------------------------
def test_dig_nested_and_missing():
    assert _dig({"result": {"name": "Shop"}}, "result.name") == "Shop"
    assert _dig({"result": {}}, "result.name") is None
    assert _dig("notadict", "a.b") is None


# --- fetch_shop_name ------------------------------------------------------
def test_fetch_shop_name_reads_candidate_field(tmp_path):
    cfg = make_config(tmp_path, whoami=("wb_get_api_seller_info", ["name", "tradeMark"]))
    client = FakeClient(cfg, result={"ok": True, "data": {"tradeMark": "МойБренд"}})
    name = asyncio.run(fetch_shop_name(FakeCatalog(FakeSpec()), client, {"token": "T"}))
    assert name == "МойБренд"
    assert client.last_creds == {"token": "T"}  # used override, not the store


def test_fetch_shop_name_none_on_failure_or_no_whoami(tmp_path):
    cfg = make_config(tmp_path, whoami=("op", ["name"]))
    bad = FakeClient(cfg, result={"ok": False, "error": "auth"})
    assert asyncio.run(fetch_shop_name(FakeCatalog(FakeSpec()), bad, {"token": "T"})) is None
    boom = FakeClient(cfg, raises=True)
    assert asyncio.run(fetch_shop_name(FakeCatalog(FakeSpec()), boom, {"token": "T"})) is None
    cfg2 = make_config(tmp_path, whoami=None)
    assert asyncio.run(fetch_shop_name(FakeCatalog(FakeSpec()), FakeClient(cfg2), {"token": "T"})) is None


# --- _store_key_core ------------------------------------------------------
def _run_store(**kw):
    return asyncio.run(_store_key_core(**kw))


def test_store_key_core_blocks_without_consent(tmp_path):
    cfg = make_config(tmp_path)
    res = _run_store(config=cfg, catalog=None, client=FakeClient(cfg),
                     credentials={"token": "T"}, cabinet="", consent=False)
    assert res["error"] == "consent_required"
    assert cfg.store.list_cabinets("wb")["cabinets"] == []  # nothing written


def test_store_key_core_missing_field(tmp_path):
    cfg = make_config(tmp_path, fields=("client_id", "api_key"), name="ozon")
    res = _run_store(config=cfg, catalog=None, client=FakeClient(cfg),
                     credentials={"client_id": "1"}, cabinet="", consent=True)
    assert res["error"] == "invalid_params" and "api_key" in res["message"]


def test_store_key_core_auto_names_from_shop(tmp_path, monkeypatch):
    monkeypatch.setattr("core.tools.dialog_enabled", lambda: True)
    monkeypatch.setattr("core.tools.confirm_locally", AsyncMock(return_value=True))
    cfg = make_config(tmp_path, whoami=("op", ["name"]))
    client = FakeClient(cfg, result={"ok": True, "data": {"name": "Магазин Иванова"}})
    res = _run_store(config=cfg, catalog=FakeCatalog(FakeSpec()), client=client,
                     credentials={"token": "T"}, cabinet="", consent=True)
    assert res["ok"] and res["cabinet"] == "Магазин Иванова"
    assert res["validated"] is True
    assert "Магазин Иванова" in cfg.store.list_cabinets("wb")["cabinets"]


def test_store_key_core_falls_back_and_still_saves(tmp_path, monkeypatch):
    monkeypatch.setattr("core.tools.dialog_enabled", lambda: True)
    monkeypatch.setattr("core.tools.confirm_locally", AsyncMock(return_value=True))
    cfg = make_config(tmp_path, whoami=("op", ["name"]))
    client = FakeClient(cfg, result={"ok": False})  # shop name unavailable
    res = _run_store(config=cfg, catalog=FakeCatalog(FakeSpec()), client=client,
                     credentials={"token": "T"}, cabinet="", consent=True)
    assert res["ok"] and res["cabinet"] == "main"  # fallback name
    assert res["validated"] is False
    assert "main" in cfg.store.list_cabinets("wb")["cabinets"]


def test_store_key_core_explicit_name_wins(tmp_path, monkeypatch):
    monkeypatch.setattr("core.tools.dialog_enabled", lambda: True)
    monkeypatch.setattr("core.tools.confirm_locally", AsyncMock(return_value=True))
    cfg = make_config(tmp_path, whoami=("op", ["name"]))
    client = FakeClient(cfg, result={"ok": True, "data": {"name": "FromAPI"}})
    res = _run_store(config=cfg, catalog=FakeCatalog(FakeSpec()), client=client,
                     credentials={"token": "T"}, cabinet="мой основной", consent=True)
    assert res["cabinet"] == "мой основной"  # explicit beats API name


# --- the set_key tool is actually registered on the servers ---------------
def test_set_key_tool_registered():
    import wb_mcp.server as wb
    import ozon_mcp.server as oz
    wb_tools = {t.name for t in asyncio.run(wb.mcp.list_tools())}
    oz_tools = {t.name for t in asyncio.run(oz.mcp.list_tools())}
    assert "wb_set_key" in wb_tools
    assert "ozon_set_key" in oz_tools


def test_combined_key_tools_fail_closed(tmp_path, monkeypatch):
    from core import combined

    monkeypatch.delenv("MARKETPLACE_MCP_KEY_DIALOG", raising=False)
    lookup = AsyncMock(return_value="unexpected")
    monkeypatch.setattr("core.tools.fetch_shop_name", lookup)
    server = combined.build()
    tools = {t.name: t for t in asyncio.run(server.list_tools())}
    store = CredentialStore(tmp_path / "cabinets.json")

    def call(tool_name, **args):
        result = asyncio.run(server.call_tool(tool_name, args))
        content = result[0] if isinstance(result, tuple) else result
        return json.loads(content[0].text)

    for module in combined.SERVICE_MODULES:
        service = importlib.import_module(module)
        config = service.client.config
        monkeypatch.setattr(config, "store", store)
        prefix, = [t.name.removesuffix("_list_cabinets")
                   for t in asyncio.run(service.mcp.list_tools())
                   if t.name.endswith("_list_cabinets")]
        for label in ("other", "active"):
            store.add_cabinet(config.name, label, dict.fromkeys(config.fields, "old"))
        before = store.path.read_bytes()
        for action, arg in (("set_key", "cabinet"), ("add_cabinet", "name")):
            name = f"{prefix}_{action}"
            hints = tools[name].annotations
            assert hints.readOnlyHint is False
            assert hints.destructiveHint is True
            assert hints.openWorldHint is True
            assert hints.idempotentHint is False
            for target in ({}, {arg: "other"}, {arg: "new"}):
                result = call(name, credentials=dict.fromkeys(config.fields, "synthetic"),
                              i_understand_key_goes_to_chat=True, **target)
                assert result["error"] == "local_confirmation_required"
                assert "synthetic" not in str(result)
                assert store.path.read_bytes() == before
                lookup.assert_not_awaited()
        assert call(f"{prefix}_list_cabinets")["active"] == "active"
        assert tools[f"{prefix}_list_sections"].annotations.readOnlyHint is True
        assert call(f"{prefix}_list_sections")


def test_auto_name_requires_approval_of_resolved_target(tmp_path, monkeypatch):
    cfg = make_config(tmp_path, whoami=("op", ["name"]))
    client = FakeClient(cfg, result={"ok": True, "data": {"name": "Shop"}})
    approve = AsyncMock(side_effect=[True, False])
    monkeypatch.setattr("core.tools.dialog_enabled", lambda: True)
    monkeypatch.setattr("core.tools.confirm_locally", approve)
    result = _run_store(config=cfg, catalog=FakeCatalog(FakeSpec()), client=client,
                        credentials={"token": "synthetic"}, cabinet="", consent=True)
    assert result["error"] == "local_confirmation_required"
    approve.assert_awaited_with("wb", "Shop", lookup=False)
    assert not cfg.store.path.exists()


def test_local_dialog_denial_and_approval(tmp_path, monkeypatch):
    cfg = make_config(tmp_path)
    cfg.store.add_cabinet("wb", "first", {"token": "old"})
    monkeypatch.setenv("MARKETPLACE_MCP_KEY_DIALOG", "1")
    monkeypatch.setenv("MCP_TRANSPORT", "stdio")
    answers = iter([False, True])

    def dialog(message):
        assert "first" in message and "synthetic" not in message
        answer = next(answers)
        if answer:
            cfg.store.add_cabinet("wb", "second", {"token": "unchanged"})
        return answer

    monkeypatch.setattr("core.key_confirmation._ask", dialog)
    args = dict(config=cfg, catalog=None, client=FakeClient(cfg),
                credentials={"token": "synthetic"}, cabinet="", consent=True)
    before = cfg.store.path.read_bytes()
    assert _run_store(**args)["error"] == "local_confirmation_required"
    assert cfg.store.path.read_bytes() == before
    assert _run_store(**args)["active"] == "first"
    assert cfg.store.resolve("wb", ["token"], {})[0]["token"] == "synthetic"
    monkeypatch.setenv("MCP_TRANSPORT", "http")
    assert _run_store(**args)["error"] == "local_confirmation_required"


@pytest.mark.parametrize("failure", [OSError(), subprocess.TimeoutExpired("dialog", 60),
                                     subprocess.CalledProcessError(1, "dialog")])
def test_unavailable_dialog_denies(monkeypatch, failure):
    from core.key_confirmation import _ask

    def fail(*args, **kwargs):
        raise failure

    monkeypatch.setattr(subprocess, "run", fail)
    assert _ask("test") is False
