"""Public docs keep the free connector distinct from work on a seller's export."""
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SITE = "https://marketplaces-mcp-ru.aifrontier.tech/"
SERVICE = "https://aifrontier.tech/uslugi/ii-dlya-marketpleisov/"
GUIDES = {
    "ozon-api.html": ["ozon_mcp/endpoints.yaml", "ozon_mcp/perf_endpoints.yaml"],
    "wildberries-api.html": ["wb_mcp/endpoints.yaml"],
    "yandex-market-api.html": ["yandex_mcp/endpoints.yaml"],
    "avito-api.html": ["avito_mcp/endpoints.yaml"],
}


def read(name):
    return (DOCS / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("page", ["index.html", "privacy.html", *GUIDES])
def test_docs_use_the_cover_scene_and_local_resources(page):
    html = read(page)
    hero = html.split('<section class="hero">')[1].split("</section>")[0]
    image = "assets/ai-couriers-wide.jpg"
    assert f'src="{image}"' in hero
    assert (DOCS / image).read_bytes() == (ROOT / image).read_bytes()
    if page == "index.html":
        assert all(name in hero for name in ("Wildberries", "Ozon", "Яндекс Маркет", "Авито"))
    elif page == "privacy.html":
        assert all(f'href="#{target}"' in html for target in ("where", "never", "third", "delete", "demo-privacy"))
        assert all(f'href="{guide}"' in html for guide in GUIDES)
    else:
        assert f'href="{page}" aria-current="page"' in html
        assert html.count('aria-current="page"') == 1
        assert all(f'href="{guide}"' in html for guide in GUIDES)
        assert all(f'href="#{target}"' in html for target in ("keys", "methods", "errors", "chat", "faq"))
    for target in re.findall(r'href="#([^"]+)"', html):
        assert html.count(f'id="{target}"') == 1
    resources = re.findall(r'<(?:script|img|link) [^>]*(?:src|href)="([^"]+)"', html)
    for resource in resources:
        if resource == SITE + ("" if page == "index.html" else page):  # Canonical URL
            continue
        assert (DOCS / resource).is_file(), resource
        if resource.endswith(".css"):
            for ref in re.findall(r'url\("([^"]+)"\)', read(resource)):
                assert (DOCS / resource).parent.joinpath(ref).is_file(), ref


def test_privacy_lists_actual_cabinet_removal_tools():
    tools = set()
    for server in ROOT.glob("*_mcp/server.py"):
        # Inspect registration without starting a server or loading any credentials.
        for call in ast.walk(ast.parse(server.read_text(encoding="utf-8"))):
            if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "register_cabinet_tools":
                prefix = next(kw.value for kw in call.keywords if kw.arg == "svc")
                tools.add(f"{ast.literal_eval(prefix)}_remove_cabinet")
    assert tools and set(re.findall(r"\w+_remove_cabinet", read("privacy.html"))) == tools


def test_demo_uses_test_data_and_links_to_setup_and_privacy():
    home = read("index.html")
    demo = home.split('id="demo"')[1].split("</section>")[0]
    assert 'href="#demo"' in home.split('<section class="hero">')[1].split("</section>")[0]
    assert set(re.findall(r'data-task="(\w+)"', demo)) == {"profit", "stock", "price", "review"}
    assert "Бесплатный MCP для маркетплейсов" in demo
    assert 'href="privacy.html#demo-privacy"' in demo and "тестовых данных" in demo
    assert 'href="index.html#demo"' in read("privacy.html")
    assert 'href="#install"' in demo and 'id="demo-reset"' in demo
    assert 'id="demo-reply" role="log"' in demo and 'aria-live="polite"' in demo
    assert demo.count('aria-controls="demo-reply"') == 4
    assert 'aria-label="Ответить Горо"' in demo and '<noscript>' in demo
    assert '<form' not in demo and '<input' not in demo and '<textarea' not in demo
    assert '<script src="demo.js" defer>' in home
    assert not re.search(r"\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|localStorage|sessionStorage|indexedDB)\b",
                         read("demo.js"))


def test_free_install_and_paid_review_have_separate_destinations():
    home = read("index.html")
    assert f'<link rel="canonical" href="{SITE}">' in home
    hero = home.split('<section class="hero">')[1].split("</section>")[0]
    assert 'href="#install"' in hero and 'href="#sverka"' in hero
    heading = re.search(r"<h1>(.*?)</h1>", hero, re.S)[1]
    assert "Бесплатный MCP-коннектор для маркетплейсов" in re.sub(r"<[^>]+>", "", heading)
    assert "MIT" in hero
    assert "<title>Бесплатный MCP для" in home
    assert home.index('id="install"') < home.index('id="sverka"') < home.index(SERVICE)
    assert home.count(f'href="{SERVICE}"') == 1
    directory = read("llms.txt")
    assert SERVICE in directory and SITE + "#install" in directory
    assert "бесплатн" in directory.lower() and "платный предпилот" in directory.lower()


def test_software_and_visible_answers_match_their_metadata():
    home = read("index.html")
    data = [json.loads(s) for s in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', home, re.S)]
    app = next(node for node in data if node["@type"] == "SoftwareApplication")
    assert app["isAccessibleForFree"] is True
    assert app["offers"]["price"] == "0" and SERVICE not in str(app["offers"])
    assert app["license"].endswith("/MIT")
    assert app["publisher"]["@id"] == "https://aifrontier.tech/#organization"
    assert app["author"]["@id"] == "https://aifrontier.tech/avtory/ilya-utov/#person"
    faq = next(node for node in data if node["@type"] == "FAQPage")
    visible = home.split('id="faq"')[1].split("</section>")[0]
    answers = {q["name"]: q["acceptedAnswer"]["text"] for q in faq["mainEntity"]}
    for question, keyword in [("Нужна ли подписка на AI Frontier?", "MIT"),
                              ("За что платят AI Frontier?", "выгрузке")]:
        assert keyword in answers[question]
        assert f"<h3>{question}</h3>" in visible and answers[question] in visible


@pytest.mark.parametrize("name", GUIDES)
def test_each_api_guide_preserves_installation_and_links_to_the_service(name):
    html = read(name)
    assert f'<link rel="canonical" href="{SITE + name}">' in html
    chat = html.split('id="chat"')[1].split("</section>")[0]
    assert "npx -y marketplaces-mcp-ru" in chat
    assert chat.index('href="index.html#install"') < chat.index(f'href="{SERVICE}"')
    assert "бесплатно" in chat.lower() and "платный предпилот" in chat.lower()


@pytest.mark.parametrize("page, catalogs", GUIDES.items())
def test_api_table_totals_match_the_catalogs(page, catalogs):
    tables = re.findall(r"<table .*?</table>", read(page), re.S)
    assert len(tables) == len(catalogs)
    for table, catalog in zip(tables, catalogs):
        endpoints = yaml.safe_load((ROOT / catalog).read_text(encoding="utf-8"))["endpoints"]
        expected = [len(endpoints)]
        if page == "wildberries-api.html":
            assert table.count('<th scope="row" class="mono">') == len({e["host"] for e in endpoints})
        else:
            expected.extend(sum(e["safety"] == kind for e in endpoints)
                            for kind in ("read", "write", "destructive"))
        footer = table.split("<tfoot>")[1]
        totals = re.findall(r'<td class="num" data-label="[^"]+">(\d+)</td>', footer)
        assert list(map(int, totals)) == expected


@pytest.mark.parametrize("encoding", ["utf-8", "cp1252"])
def test_api_guides_match_generator(monkeypatch, encoding):
    # Windows CI redirects stdout with a code page that cannot represent Cyrillic.
    monkeypatch.setenv("PYTHONIOENCODING", encoding)
    subprocess.run([sys.executable, "scripts/build_marketplace_pages.py", "--check"],
                   check=True, cwd=ROOT)


def test_cover_links_to_matching_seller_questions_and_actions():
    cover = (ROOT / "assets/social-preview.png").read_bytes()
    assert cover == (DOCS / "assets/social-preview.png").read_bytes()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    link = re.search(r'<a href="([^"]+)">\s*<img src="assets/social-preview\.png"'
                     r'[^>]*alt="([^"]+)"', readme)
    assert link and link[1] == SITE + "#scenarios"
    alt = link[2]
    assert alt.startswith("Управляйте маркетплейсами через ИИ")
    assert "API" not in alt and b"API methods" not in cover
    assert alt.encode() in cover  # PNG description, no rendering libraries needed in CI.
    for name in ("Wildberries", "Ozon", "Яндекс Маркет", "Авито"):
        assert name in alt
    scenarios = read("index.html").split('id="scenarios"')[1].split("</section>")[0]
    assert "Сравни продажи. Обнови цены и остатки. Ответь на отзывы." in alt
    cards = scenarios.split('<div class="card">')[1:]
    pairs = [
        ("Сравни продажи", "Обнови цены"),
        ("Покажи разницу", "Обнови остатки"),
        ("Сгруппируй отзывы", "Ответь на отзывы"),
    ]
    assert len(cards) == len(pairs)
    for card, (request, action) in zip(cards, pairs):
        assert f"<h3>{action}</h3>" in card
        analysis, command = re.findall(r"<p>«([^»]+)»", card)
        assert request in analysis
        assert "после моего подтверждения" in command.lower()


def test_readme_badge_matches_catalog():
    catalogs = ROOT.glob("*_mcp/*endpoints.yaml")
    total = sum(len(yaml.safe_load(p.read_text(encoding="utf-8"))["endpoints"])
                for p in catalogs)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert re.search(rf'\[!\[Методов\]\([^)]+-{total}-', readme)
    assert f"{total} метода API" in read("index.html")


def test_ozon_method_counts_match_both_catalogs():
    def endpoints(filename):
        path = ROOT / "ozon_mcp" / filename
        return yaml.safe_load(path.read_text(encoding="utf-8"))["endpoints"]

    seller = endpoints("endpoints.yaml")
    sections = len({row["section"] for row in seller})
    total = len(seller) + len(endpoints("perf_endpoints.yaml"))
    for file in ("README.md", "README.en.md"):
        readme = (ROOT / file).read_text(encoding="utf-8")
        assert f"| `ozon_mcp/endpoints.yaml` | {len(seller)} | {sections} |" in readme
    for file in ("index.html", "llms.txt", "ozon-api.html"):
        assert f"{total} метод" in read(file)
