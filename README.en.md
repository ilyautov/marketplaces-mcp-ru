# marketplaces-mcp-ru — Wildberries, Ozon, Yandex Market & Avito inside your AI assistant

> 🇷🇺 [Русская версия](README.md)

**marketplaces-mcp-ru** connects Claude, Cursor, Codex, Cowork and other AI assistants to your seller accounts. Ask how many units you sold last week and how many were returned. The assistant retrieves the figures through the WB Seller API, Ozon Seller API, Yandex Market Partner API and Avito API.

- [Install the connector for free](#install) · [API guides in Russian](https://marketplaces-mcp-ru.aifrontier.tech/#api)
- [Sales and returns reconciliation by AI Frontier](https://aifrontier.tech/uslugi/ii-dlya-marketpleisov/) · Optional paid service (page in Russian)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2D7D4F?logo=docker&logoColor=white)](https://github.com/ilyautov/marketplaces-mcp-ru/pkgs/container/marketplaces-mcp-ru)
[![Install in VS Code](https://img.shields.io/badge/VS_Code-install-0098FF?logo=visualstudiocode&logoColor=white)](https://vscode.dev/redirect/mcp/install?name=marketplaces-ru&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22marketplaces-mcp-ru%22%5D%2C%22env%22%3A%7B%22WB_API_TOKEN%22%3A%22%24%7Binput%3Awb_api_token%7D%22%2C%22OZON_CLIENT_ID%22%3A%22%24%7Binput%3Aozon_client_id%7D%22%2C%22OZON_API_KEY%22%3A%22%24%7Binput%3Aozon_api_key%7D%22%2C%22YANDEX_MARKET_API_KEY%22%3A%22%24%7Binput%3Ayandex_api_key%7D%22%2C%22AVITO_CLIENT_ID%22%3A%22%24%7Binput%3Aavito_client_id%7D%22%2C%22AVITO_CLIENT_SECRET%22%3A%22%24%7Binput%3Aavito_client_secret%7D%22%7D%7D&inputs=%5B%7B%22id%22%3A%22wb_api_token%22%2C%22type%22%3A%22promptString%22%2C%22description%22%3A%22Wildberries%20API%20token%20%28leave%20empty%20if%20you%20don%27t%20sell%20on%20WB%29%22%2C%22password%22%3Atrue%7D%2C%7B%22id%22%3A%22ozon_client_id%22%2C%22type%22%3A%22promptString%22%2C%22description%22%3A%22Ozon%20Client-Id%20%28leave%20empty%20if%20you%20don%27t%20sell%20on%20Ozon%29%22%7D%2C%7B%22id%22%3A%22ozon_api_key%22%2C%22type%22%3A%22promptString%22%2C%22description%22%3A%22Ozon%20Api-Key%22%2C%22password%22%3Atrue%7D%2C%7B%22id%22%3A%22yandex_api_key%22%2C%22type%22%3A%22promptString%22%2C%22description%22%3A%22Yandex%20Market%20Api-Key%20%28leave%20empty%20if%20you%20don%27t%20sell%20there%29%22%2C%22password%22%3Atrue%7D%2C%7B%22id%22%3A%22avito_client_id%22%2C%22type%22%3A%22promptString%22%2C%22description%22%3A%22Avito%20client_id%20%28leave%20empty%20if%20you%20don%27t%20sell%20on%20Avito%29%22%7D%2C%7B%22id%22%3A%22avito_client_secret%22%2C%22type%22%3A%22promptString%22%2C%22description%22%3A%22Avito%20client_secret%22%2C%22password%22%3Atrue%7D%5D)
[![Install in Cursor](https://img.shields.io/badge/Cursor-install-000000?logo=cursor&logoColor=white)](https://cursor.com/en/install-mcp?name=marketplaces-ru&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJtYXJrZXRwbGFjZXMtbWNwLXJ1Il0sImVudiI6eyJXQl9BUElfVE9LRU4iOiIiLCJPWk9OX0NMSUVOVF9JRCI6IiIsIk9aT05fQVBJX0tFWSI6IiIsIllBTkRFWF9NQVJLRVRfQVBJX0tFWSI6IiIsIkFWSVRPX0NMSUVOVF9JRCI6IiIsIkFWSVRPX0NMSUVOVF9TRUNSRVQiOiIifX0=)

## Why

You sell on several marketplaces, and the data sits in separate dashboards. Sales, stock, prices, finance, reviews — all by hand, through several browsers, one at a time. A generic AI assistant doesn't help much here: it either drives a browser and trips over a captcha, or names confident-sounding numbers pulled out of thin air.

This project takes a different route — it gives the assistant direct access to the Seller API of every account you have:

- Numbers come from the marketplace's own API response, with source and fields. Not a retelling, not a guess.
- Before changing a price or stock level, the agent asks for confirmation. You can't accidentally cut a price threefold.
- No browser, no captcha — calls go directly with your account token.

Just ask in plain words: "show this week's sales across all of them", "what should I reorder", "compare my prices to the market" — the agent picks the right method or a ready-made workflow and walks you through it.

> ⚠️ alpha. Helpful for a seller's day-to-day, but it's a tool, not a replacement for an analyst. The hand-checked core (sales, stock, prices, finance, reviews) is verified on real accounts; the rest is imported from specs and serves as a reconnaissance map. See [Caveats](#caveats).

## What you can ask

Just type to the agent in plain language:

```
show this week's sales on WB and Ozon and compare them
which Yandex Market orders are waiting to ship today
confirm new Avito Delivery orders and show where stock is running out
what should I reorder — compute days of cover from stock and sales
pull the WB realization finance report for last month
which Ozon products have a red price index
collect reviews below 4 stars this week and group complaints by product
run an ABC analysis by revenue and show the tail products
```

Not sure where to start? Say "what can you do with my account". The agent will show ready-made workflows: for Wildberries — sales pulse, stock health, price audit, reorder planner, ABC analysis, reviews summary; for Ozon — out-of-stock risk, pricing analysis, unit economics, catalog sync, content audit, plus the same ABC and reviews; for Yandex Market — out-of-stock risk, pricing, reviews triage, quality index; for Avito — orders to confirm, listing health, spend vs results, reviews triage. Each workflow is a step-by-step recipe with interpretation and common pitfalls.

## Install

You can use the connector in your business and modify it for free under the [MIT license](LICENSE). No AI Frontier subscription is required. Choose an installation method below or follow the [step-by-step guide in Russian](QUICKSTART.md).

1. **Ask your AI (no terminal).** Open Claude or Cowork and say "install the WB + Ozon MCP". The agent walks the bundled `marketplace-mcp-install/`. Enter keys yourself in the local installer.
2. **Download and click.** Grab `marketplaces-mcp-ru-v<version>.zip` from [GitHub Releases](https://github.com/ilyautov/marketplaces-mcp-ru/releases), unzip, double-click `install.command` (macOS) / `install.bat` (Windows), paste your keys. On Windows the installer can fetch Python via winget if it's missing.
3. **Terminal.** `git clone https://github.com/ilyautov/marketplaces-mcp-ru`, then `python3 install.py --client <your-client>` (`claude-desktop`, `claude-code`, `codex` or `opencode`).
4. **npm / PyPI.** `npx -y marketplaces-mcp-ru` — the install line every MCP client documents; no Python setup, the npm launcher fetches `uv` and the pinned PyPI version itself. `uvx marketplaces-mcp-ru` runs the combined WB + Ozon + Ozon Performance + Yandex Market + Avito server straight from PyPI; `wb-mcp` / `ozon-mcp` / `ozon-perf-mcp` / `yandex-mcp` / `avito-mcp` run a single service. Configure keys locally with environment variables or the installer.
5. **VS Code / Cursor, one click.** The install badges at the top open the editor and add `uvx marketplaces-mcp-ru` to its MCP config; VS Code prompts for the keys, Cursor opens the JSON for you to fill in.
6. **Docker.** `docker run -i --rm -e WB_API_TOKEN -e OZON_CLIENT_ID -e OZON_API_KEY ghcr.io/ilyautov/marketplaces-mcp-ru` — the same combined server over stdio, no Python on the host. This image is what the [MCP Registry](https://registry.modelcontextprotocol.io/) lists as the OCI package. For HTTP on the local machine add `-e MCP_TRANSPORT=http -e MCP_HTTP_HOST=0.0.0.0 -e MCP_HTTP_ALLOWED_HOSTS=localhost:8000,127.0.0.1:8000 -p 127.0.0.1:8000:8000` and the server listens on `http://localhost:8000/mcp` (Streamable HTTP). HTTP mode has no auth of its own — keep it behind a proxy or firewall.

You need Python 3.10+. Dependencies install themselves into a local `.venv` on first run, so there's no `pip install` or manual JSON editing — all you provide are the keys. To add or replace keys locally, run `python3 install.py --keys-only --cabinet NAME` (add `--with-ads` for Ozon Performance). Switch stores with `*_use_cabinet`.

Refresh `~/.marketplace-mcp/app` by rerunning the new installer for the same client and restarting it. `--keys-only` only updates credentials and the active cabinet.

Keep keys out of chat and command arguments. Legacy `*_add_cabinet` and `*_set_key` calls are blocked before marketplace lookup by default. Local stdio servers can opt into `MARKETPLACE_MCP_KEY_DIALOG=1`. Each call requires approval in a Tk dialog on the server desktop. Auto-naming requires separate approvals for lookup and storage. An unavailable dialog or a 60-second timeout means denial.

**Where to get keys.** Wildberries: seller.wildberries.ru → Settings → API access. Ozon: seller.ozon.ru → Settings → API keys. Yandex Market: partner.market.yandex.ru → Settings → API access (Api-Key). Avito: avito.ru → For business → Integrations → API (client_id + client_secret). Keys are stored locally in `~/.marketplace-mcp/cabinets.json` (`chmod 600`) and never written to the client config or printed into the chat.

**Verify:** `python3 serve.py doctor --live` (or `uvx marketplaces-mcp-ru doctor --live`, or `npx -y marketplaces-mcp-ru doctor --live`) — tools and catalog sizes for all five servers, whether keys were found and where, plus one real read call per configured marketplace. Exit code 0 means every configured marketplace answered; secrets are never printed.

## Reconciling sales and returns

Suppose you sold 12 backpacks last week and customers returned 2. The marketplace report already shows 10 units net of returns. Subtracting the returns again would leave you with 8.

**Check it yourself.** Replace the sample SKU with your own and ask your assistant.

> Show last week’s sales and returns for SKU R-12. Which report rows make up the total? If you can’t tell whether the total already accounts for returns, show me what to check manually.

**Hire AI Frontier for a paid feasibility check.** We test whether AI can reconcile sales and returns by SKU using your export. We show you the results, flag rows that need human review and recommend whether to run a pilot.

[Scope and pricing in Russian](https://aifrontier.tech/uslugi/ii-dlya-marketpleisov/#nachalo). A description of the discrepancy is enough for the first conversation. Keep API keys and seller account exports out of public GitHub issues.

## Security

An account key moves prices, stock and money, so every method is tagged by risk level up front:

- `read` — runs immediately;
- `write` — requires `confirm_write=true`;
- `destructive` — requires `confirm_write=true` and `i_understand_this_modifies_data=true`.

The check runs locally; nothing leaves without confirmation. A CI test (`test_safety_catalog.py`) guarantees a mutating method can't be tagged `read` — the build fails if a PUT/PATCH/DELETE lands in the catalog as `read`. See [SECURITY.md](SECURITY.md). To report a vulnerability, email **ilyautov@gmail.com** (subject `SECURITY: marketplaces-mcp-ru`) rather than opening a public issue.

### Upgrading behind a reverse proxy

The default transport is stdio. Set `MCP_TRANSPORT=http` for Streamable HTTP at `127.0.0.1:8000/mcp`. Use `MCP_HTTP_HOST` and `MCP_HTTP_PORT` to change the bind address and port.

Non-loopback listeners, including `0.0.0.0` inside Docker, now require `MCP_HTTP_ALLOWED_HOSTS`. Before restarting, list the `Host` values the proxy forwards, including the port when present. If a browser sends an `Origin` header, list each trusted origin with its scheme and without a path. Separate entries in either list with commas.

```dotenv
MCP_HTTP_ALLOWED_HOSTS=mcp.example.com
MCP_HTTP_ALLOWED_ORIGINS=https://app.example.com
```

With an explicit host list and no allowed origins, only requests without an `Origin` header pass the origin check. Loopback listeners retain the SDK defaults when both lists are unset. HTTP has no built-in authentication. Restrict direct access to the port and authenticate clients at the proxy.

## How it works

Under the hood are five MCP servers (Wildberries, Ozon Seller, Ozon Performance, Yandex Market, Avito) on a shared core. Instead of "one tool per endpoint" (that's 300+ tools the agent drowns in), there are generic meta-tools over a catalog of methods — full API coverage with a small surface.

Meta-tools are the same on every server (prefixed `wb_` / `ozon_` / `ozon_perf_` / `ym_` / `avito_`): `*_check_auth`, `*_search_methods` (search in Russian or English), `*_describe_method`, `*_call_method` (reads, no confirmation), `*_write_method` and `*_delete_method` (confirmation required), `*_get_raw` / `*_write_raw` / `*_delete_raw` (any path, even outside the catalog — full coverage), `*_fetch_all` (auto-pagination). Plus typed convenience tools (`wb_get_sales`, `ozon_get_prices`, …) and account tools. Selfcheck reports 21 tools for `wb`, 21 for `ozon`, 16 for `ozon-perf`, 22 for `yandex`, 26 for `avito`.

The catalog is built schema-driven from the official OpenAPI specs:

| Catalog | File | Methods | Sections |
|---|---|---:|---|
| Wildberries | `wb_mcp/endpoints.yaml` | 335 | 73 |
| Ozon Seller | `ozon_mcp/endpoints.yaml` | 458 | 64 |
| Ozon Performance (ads) | `ozon_mcp/perf_endpoints.yaml` | 45 | 6 |
| Yandex Market (Partner API) | `yandex_mcp/endpoints.yaml` | 162 | 32 |
| Avito (business API) | `avito_mcp/endpoints.yaml` | 64 | 8 |

**1064 methods in total**, across four marketplaces and one ads API.

The core (sales, stock, prices, finance, reviews) is verified live; the rest is imported from specs, and `get_raw` reaches anything not yet in the catalog.

## Development

For anyone who wants to dig into the code, battle-verify methods, or send a PR.

All shared logic lives in `core/`; the servers are thin wrappers over it:

```
core/                shared core of all servers
  client.py          HTTPS client (hosts, headers, retries)
  credentials.py     loads keys from cabinets.json / env
  safety.py          read / write / destructive gate
  registry.py        loads and indexes the endpoints.yaml catalog
  paginate.py        auto-pagination (offset / last_id / cursor / date)
  entities.py        entity normalization (products, orders, …)
  workflows.py       step-by-step workflow engine
  tools.py           registers meta-tools with MCP
  errors.py          unified error format
wb_mcp/              WB server: server.py + endpoints.yaml + workflows.yaml
ozon_mcp/            Ozon server: server.py + endpoints.yaml + perf_endpoints.yaml + workflows.yaml
scripts/             catalog build, validation, release
tests/               offline tests (no tokens needed)
```

Python 3.10+. Dependencies (`mcp`, `httpx`, `pyyaml`) install into a local `.venv` on first run.

```bash
git clone https://github.com/ilyautov/marketplaces-mcp-ru.git
cd marketplaces-mcp-ru

# offline tests, no keys needed — all offline tests pass
env -u OZON_CLIENT_ID -u OZON_API_KEY -u WB_API_TOKEN python3 -m pytest tests/ -q

# selfcheck: 21 tools for wb, 21 for ozon, 16 for ozon-perf, 22 for yandex, 26 for avito
python3 serve.py wb --selfcheck
python3 serve.py ozon --selfcheck
python3 serve.py ozon-perf --selfcheck
python3 serve.py yandex --selfcheck
python3 serve.py avito --selfcheck
```

The `endpoints.yaml` catalogs are built schema-driven from the official OpenAPI specs (`ingest_specs.py` for WB, `ingest_ozon.py` for Ozon). Import is idempotent and additive: curated risk levels and descriptions are never overwritten. `validate_items_path.py` is a live validator (run locally on your own keys), `package_release.py` builds a clean versioned zip, `smoke_mcp.py` is a smoke test.

Most useful contributions: battle-verifying HTTP verbs (paths are reliable, verbs aren't — a live probe found "GET" methods that are actually POST), new workflows in `*/workflows.yaml`, and refining the safety classification. Full rules in [CONTRIBUTING.md](CONTRIBUTING.md); repo guardrails in [AGENTS.md](AGENTS.md). A `test_safety_catalog.py` test keeps a mutating method from landing in the catalog as `read`.

## FAQ

**Do I need to code?** No. There's an "ask your AI" install and a double-click install. No `pip install`, no JSON editing — dependencies install themselves, you just provide an API key.

**Is it safe? Where do keys go?** The server runs where your agent runs — locally. Keys live in `~/.marketplace-mcp/cabinets.json` (`chmod 600`), and keys pasted into chat may remain in its history. Any change to your account (price, stock) happens only with your confirmation.

**How is this better than scrapers and browser bots?** It's the direct Seller API by token, not page scraping: no captcha, no blocks, structured data — plus protection against accidentally changing a price or stock level.

**What is free?** The connector itself. Your AI assistant and marketplace API providers set their own access terms. You can separately hire AI Frontier to [check sales and returns against your export](#reconciling-sales-and-returns).

**Does it support Yandex Market and Avito?** Yes, since 0.5.0. Yandex Market uses the Partner API key from the seller cabinet (orders, offers, stocks, prices, reports, chats, quality index). Avito uses the client_id / client_secret pair from the Integrations page (Avito Delivery orders, listing stock and prices, stats, reviews, messenger, promotion). `yandex-mcp` and `avito-mcp` run standalone or inside the combined server.

## Caveats

Check against the marketplaces' live docs:

- **WB `Authorization`** — the server sends a raw token without a `Bearer` prefix (confirmed in practice). If auth fails, check this first.
- **Methods imported from specs: paths are reliable, HTTP verbs aren't always.** A live probe found methods tagged GET that are actually POST (405). Treat such entries as a reconnaissance map: confirm the verb and body against the docs, or call via the raw tools. The curated core and the live-verified set are reliable.
- **Ozon drifts across versions** (list v3, attributes v4, prices v5). On a 404, check the version; `ingest_ozon.py` realigns paths.
- **Ozon Performance** is a catalog artifact plus an OAuth wrapper from the docs; the token-endpoint contract isn't verified live yet (needs ad credentials).
- **Yandex Market and Avito (new in 0.5.0)** — catalogs come from the official OpenAPI documents and the typed tools follow the spec, but there has been no live run against real accounts yet. Field-name mistakes are possible; `describe_method` and the raw tools let you fix a request on the spot.
- **Active cabinet.** Environment variables are used only when no cabinet is selected. If the active cabinet is incomplete, `doctor` shows its name and the missing fields. Fill them in or switch cabinets.

## Acknowledgements

- **Nadav Alkaslassy** — for discovering and responsibly disclosing a security issue in MCP credential management, addressed in [v0.10.1](https://github.com/ilyautov/marketplaces-mcp-ru/releases/tag/v0.10.1).

## License

MIT. Free and open source. Found a bug? Open an [issue](https://github.com/ilyautov/marketplaces-mcp-ru/issues) — but never put real keys or account data in it.

---

## Who built this

I'm [Ilya Utov](https://github.com/ilyautov), founder of [AI Frontier](https://aifrontier.tech/), an applied AI lab in Nizhny Novgorod. We build AI systems for businesses, train teams and publish open-source tools. I write about how they work on [Telegram](https://t.me/gorilla_under_hood) and [LinkedIn](https://www.linkedin.com/in/ilyautov).

**Nearby:**

- [**humanizer-ru**](https://github.com/ilyautov/humanizer-ru): strips the AI fingerprint out of Russian text
- [**small-business-ru**](https://github.com/ilyautov/small-business-ru): 34 skills for Russian small business, the numbers computed in code
- [**consilium-principis**](https://github.com/ilyautov/consilium-principis): a board of thinkers where every quote is checked word for word
- [**hefest**](https://github.com/ilyautov/hefest): chemical safety for an industrial plant, kept inside the plant's own network
- [**cordon**](https://github.com/ilyautov/cordon): a deterministic layer between untrusted content and agent actions

Everything else: [github.com/ilyautov](https://github.com/ilyautov). Useful? Star it, that is how other people find it.
