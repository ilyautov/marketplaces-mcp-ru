#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Генератор страниц docs/<маркетплейс>-api.html.

Карта методов собирается из тех же каталогов, что грузит сервер
(`*/endpoints.yaml`), поэтому страница не расходится с кодом: поменялся
каталог, перегенерировали страницу. Проза лежит здесь же, в PAGES.

Запуск:  python3 scripts/build_marketplace_pages.py
Проверка без записи:  python3 scripts/build_marketplace_pages.py --check
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SITE = "https://marketplaces-mcp-ru.aifrontier.tech"
# Второй набор серверов, тех же рук и того же устройства. Ссылка стоит в
# навигации, а не только в подвале: девять серверов на двух поддоменах, и
# пришедший за API Ozon иначе не узнает, что есть Диадок.
BUSINESS = "https://business-mcp-ru.aifrontier.tech/"
REPO = "https://github.com/ilyautov/marketplaces-mcp-ru"
SERVICE = "https://aifrontier.tech/uslugi/ii-dlya-marketpleisov/"

# --- группировка разделов каталога в темы, понятные продавцу ----------------
# Ключ: как раздел называется в endpoints.yaml. Значение: тема на странице.
OZON_THEMES = {
    "Товары и карточки": ["products", "ProductAPI", "categories", "brands",
                          "barcodes", "quants", "Digital", "certificates",
                          "CertificationAPI"],
    "Цены и остатки": ["prices", "stocks", "Prices&StocksAPI", "strategies"],
    "Заказы FBS и доставка": ["fbs", "orders_fbs", "DeliveryFBS",
                              "FBSWarehouseSetup", "rFBSWarehouseSetup", "FBS",
                              "pass", "PolygonAPI", "polygons", "DeliveryAPI",
                              "OrderAPI", "Receipt"],
    "Заказы FBO и склады": ["fbo", "FBO", "orders_fbo", "FboSupplyRequest",
                            "FboPostingAPI", "WarehouseAPI", "warehouses",
                            "clusters"],
    "Кросс-док FBP": ["DraftDirectFBP", "DeliveryFBP", "DraftDropOffFBP",
                      "DraftPickupFBP", "OrderDirectFBP", "OrderDropOffFBP",
                      "OrderPickupFBP", "DeliveryFBPDraft"],
    "Возвраты и отмены": ["returns", "ReturnsAPI", "RFBSReturnsAPI",
                          "cancellations", "CancellationAPI", "CancelReasonAPI"],
    "Финансы и отчёты": ["finance", "FinanceAPI", "invoices", "reports",
                         "ReportAPI"],
    "Аналитика": ["analytics", "AnalyticsAPI"],
    "Отзывы, вопросы и чаты": ["reviews", "Questions&Answers", "chats",
                               "ChatAPI", "rating", "SellerRating"],
    "Акции и продвижение": ["promotions", "SellerActions", "Premium"],
    "Кабинет и служебное": ["SellerInfo", "APIkey", "Notification", "BetaMethod"],
}

OZON_PERF_THEMES = {
    "Кампании и объявления": ["Campaign", "Ad"],
    "Статистика рекламы": ["Statistics"],
    "Товары в рекламе": ["Product"],
    "Продвижение в поиске": ["Search-Promo"],
    "Вендорская реклама": ["Vendor"],
}

YANDEX_THEMES = {
    "Заказы, возвраты и невыкупы": ["Заказы", "Статистика заказов и товаров",
                                    "Возвраты и невыкупы", "Доставка возвратов"],
    "Отчёты": ["Отчёты"],
    "Отгрузки, поставки и склады": ["Отгрузки и поставки (first-mile)",
                                    "Заявки на поставку", "Склады"],
    "Товары и карточки": ["Товары", "Товары (каталог)",
                          "Карточки товаров (контент)", "Категории",
                          "Скрытые товары", "Документы на товары", "Таблицы размеров"],
    "Цены, тарифы и карантин": ["Цены", "Карантин цен", "Тарифы и комиссии", "Остатки"],
    "Продвижение и реклама": ["Буст продаж и ставки (реклама)",
                              "Акции и продвижение"],
    "Отзывы, вопросы и чаты": ["Чаты с покупателями", "Отзывы о товарах",
                               "Вопросы о товарах", "Рейтинг и индекс качества"],
    "Самовывоз и регионы доставки": ["Точки продаж и ПВЗ (самовывоз)",
                                     "Регионы доставки", "Доставка"],
    "Кабинет и служебное": ["Настройки продавца", "Магазины (кампании) продавца",
                            "Токен и доступ (пользователь)",
                            "Статусы операций (система)"],
}

# Хосты Wildberries: у WB не один домен, а свой на каждое назначение.
WB_HOST_LABELS = {
    "marketplace-api.wildberries.ru": "Сборочные задания и поставки FBS, DBS, DBW, самовывоз",
    "seller-analytics-api.wildberries.ru": "Аналитика продавца: поисковые запросы, остатки, удержания, платное хранение",
    "content-api.wildberries.ru": "Карточки товаров, характеристики, категории, медиа, ярлыки",
    "advert-api.wildberries.ru": "Рекламные кампании, ставки, поисковые кластеры",
    "devapi-digital.wildberries.ru": "Цифровые товары: контент, предложения, ключи активации",
    "feedbacks-api.wildberries.ru": "Отзывы, вопросы, закреплённые отзывы",
    "discounts-prices-api.wildberries.ru": "Цены, скидки, календарь акций",
    "common-api.wildberries.ru": "Информация о продавце, тарифы, комиссии, новости",
    "supplies-api.wildberries.ru": "Поставки на склад WB и данные для их формирования",
    "finance-api.wildberries.ru": "Финансовые отчёты и баланс",
    "statistics-api.wildberries.ru": "Статистика продаж и заказов",
    "user-management-api.wildberries.ru": "Пользователи продавца и их права",
    "advert-media-api.wildberries.ru": "Медиа в рекламе и статистика по ним",
    "dp-calendar-api.wildberries.ru": "Календарь акций и участие в них",
    "buyer-chat-api.wildberries.ru": "Чат с покупателями",
    "documents-api.wildberries.ru": "Документы продавца",
    "returns-api.wildberries.ru": "Возвраты покупателями",
}

SAFETY_RU = {"read": "чтение", "write": "запись", "destructive": "необратимые"}

# Отдельные пакеты под каждый маркетплейс: тот же сервер, но имя, которым его
# ищут. Комбайн остаётся основным, обёртки нужны ровно для поиска и для тех,
# кому не нужны четыре площадки сразу.
WRAPPERS = {
    "ozon-api": ("ozon-mcp-ru", "Ozon"),
    "wildberries-api": ("wildberries-mcp-ru", "Wildberries"),
    "yandex-market-api": ("yandex-market-mcp-ru", "Яндекс Маркет"),
    "avito-api": ("avito-mcp-ru", "Авито"),
}



def load(rel: str) -> list[dict]:
    data = yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))
    return data["endpoints"]


def theme_rows(endpoints: list[dict], themes: dict[str, list[str]]) -> list[tuple]:
    """Свернуть разделы каталога в темы. Незамапленный раздел = ошибка сборки."""
    by_section = defaultdict(list)
    for e in endpoints:
        by_section[e.get("section", "?")].append(e)

    mapped = {s for names in themes.values() for s in names}
    unknown = sorted(set(by_section) - mapped)
    if unknown:
        raise SystemExit(
            "Разделы каталога не разложены по темам, поправь карту в скрипте: "
            + ", ".join(unknown)
        )

    rows = []
    for theme, sections in themes.items():
        eps = [e for s in sections for e in by_section.get(s, [])]
        c = Counter(e.get("safety", "?") for e in eps)
        rows.append((theme, len(eps), c["read"], c["write"], c["destructive"]))
    rows.sort(key=lambda r: -r[1])

    assert sum(r[1] for r in rows) == len(endpoints), "методы потерялись при группировке"
    return rows


def host_rows(endpoints: list[dict]) -> list[tuple]:
    c = Counter(e["host"] for e in endpoints)
    unknown = sorted(set(c) - set(WB_HOST_LABELS))
    if unknown:
        raise SystemExit("Нет подписи для хостов: " + ", ".join(unknown))
    return [(h, n, WB_HOST_LABELS[h]) for h, n in c.most_common()]


def esc(s: str) -> str:
    return html.escape(s, quote=True)


# --- проза страниц ----------------------------------------------------------
PAGES = {
    "ozon-api": {
        "title": "API Ozon Seller: как получить ключ, карта методов и частые ошибки",
        "h1": "API Ozon Seller",
        "desc": ("Как получить Client-Id и Api-Key в кабинете Ozon Seller, что умеет "
                 "Seller API и Performance API, карта из 503 методов по темам и разбор "
                 "частых ошибок: 401, 404 при дрейфе версий, 405 на импортированных "
                 "методах."),
        "lead": ("Seller API отвечает за товары, заказы, цены и отзывы. Для управления "
                 "рекламой через Performance API понадобятся отдельные ключи."),
        "keys": [
            ("Seller API: Client-Id и Api-Key",
             "Зайдите в кабинет <b class=\"mono\">seller.ozon.ru</b>, откройте "
             "<b>Настройки</b>, раздел <b>API-ключи</b>. Ozon выдаёт пару: "
             "<b class=\"mono\">Client-Id</b> (число) и <b class=\"mono\">Api-Key</b>. "
             "Оба уходят в заголовки одноимённых имён, хост запроса "
             "<b class=\"mono\">api-seller.ozon.ru</b>."),
            ("Performance API: client_id и client_secret",
             "Рекламный кабинет живёт отдельно и авторизуется по OAuth2: пара "
             "<b class=\"mono\">client_id</b> и <b class=\"mono\">client_secret</b> "
             "меняется на токен, хост <b class=\"mono\">api-performance.ozon.ru</b>. "
             "Ключи Seller API там не работают, и наоборот."),
            ("Куда положить, чтобы не хранить в открытую",
             "Сервер спросит ключи при первом запуске и положит их в "
             "<b class=\"mono\">~/.marketplace-mcp/cabinets.json</b> с правами "
             "<b class=\"mono\">chmod 600</b>. В репозиторий и в чат они не попадают. "
             "Магазинов можно подключить несколько и переключаться между ними прямо "
             "из чата."),
        ],
        "errors": [
            ("401 или «Client-Id should be positive integer», хотя ключ верный",
             "Первым делом смотрите не переменные окружения, а "
             "<b class=\"mono\">~/.marketplace-mcp/cabinets.json</b>: активный кабинет "
             "в этом файле имеет приоритет над env и молча затеняет то, что вы "
             "экспортировали в терминале."),
            ("404 на методе, который точно существует",
             "Ozon дрейфует по версиям, и разные разделы живут на разных: список "
             "товаров на <b class=\"mono\">v3</b>, атрибуты на <b class=\"mono\">v4</b>, "
             "цены на <b class=\"mono\">v5</b>. При 404 проверяйте версию в пути раньше "
             "всего остального."),
            ("405 Method Not Allowed",
             "Скорее всего это метод, импортированный из спецификации: путь у таких "
             "записей надёжный, а HTTP-глагол не всегда. Живая проба находила методы, "
             "помеченные GET, которые на деле POST. Сверьтесь с документацией или "
             "вызовите через raw-инструменты "
             "(<b class=\"mono\">ozon_get_raw</b> и соседние)."),
        ],
        "prompts": [
            "покажи продажи на Ozon за неделю по дням",
            "какие товары с красным индексом цены",
            "вытащи отчёт о начислениях за прошлый месяц",
            "собери отзывы ниже 4 звёзд и сгруппируй жалобы",
        ],
        "methods_note": ("Seller API и Performance API приведены отдельно. Ozon использует "
                         "POST и для чтения. Например, /v1/report/list читает список "
                         "отчётов, а /v1/report/create создаёт отчёт."),
        "doc": ("https://docs.ozon.ru/api/seller/", "docs.ozon.ru/api/seller"),
        "faq": [
            ("Как получить API-ключ Ozon?",
             "seller.ozon.ru, раздел Настройки, пункт API-ключи. Ozon выдаёт пару "
             "Client-Id и Api-Key, оба нужны. Для рекламы ключи берутся отдельно, в "
             "Performance API, и авторизация там по OAuth2."),
            ("Чем Seller API отличается от Performance API у Ozon?",
             "Это два разных API с разной авторизацией и разными хостами. Seller API "
             "(api-seller.ozon.ru) отвечает за товары, заказы, цены, остатки, финансы и "
             "отзывы. Performance API (api-performance.ozon.ru) отвечает только за "
             "рекламу. Ключи одного в другом не работают."),
            ("Почему API Ozon отвечает 404 на существующий метод?",
             "Ozon дрейфует по версиям путей: список товаров на v3, атрибуты на v4, "
             "цены на v5. При 404 проверьте версию в пути раньше всего остального."),
            ("Сколько методов Ozon поддерживает marketplaces-mcp-ru?",
             "Всего 503 метода. Из них 458 методов Seller API и 45 методов Performance API. "
             "Каждый со схемой параметров и пометкой чтение, запись или необратимое действие."),
        ],
    },
    "wildberries-api": {
        "title": "API Wildberries: токен, 17 хостов, карта методов и ошибки",
        "h1": "API Wildberries",
        "desc": ("Как получить токен API в кабинете продавца Wildberries, почему у WB не "
                 "один домен, а семнадцать, полная таблица хостов, карта из 335 методов "
                 "и разбор ошибок: 401 из-за префикса Bearer и лимиты запросов."),
        "lead": ("У Wildberries 17 хостов API. Выберите адрес для своей задачи и "
                 "проверьте, есть ли у токена доступ к нужной категории."),
        "keys": [
            ("Где взять токен",
             "Кабинет <b class=\"mono\">seller.wildberries.ru</b>, раздел "
             "<b>Настройки</b>, пункт <b>Доступ к API</b>. Токен один на все хосты, но "
             "при создании выбираются категории доступа: выданный только под контент "
             "токен не пустят в статистику."),
            ("Как он уходит в запрос",
             "В заголовок <b class=\"mono\">Authorization</b>, и это важный нюанс: "
             "сервер шлёт raw-токен <b>без префикса</b> "
             "<b class=\"mono\">Bearer</b>. Подтверждено на практике. Если "
             "авторизация падает при верном токене, проверьте это первым."),
            ("Где он лежит",
             "В <b class=\"mono\">~/.marketplace-mcp/cabinets.json</b> с правами "
             "<b class=\"mono\">chmod 600</b>, локально. В репозиторий и в чат токен не "
             "попадает."),
        ],
        "errors": [
            ("401 при верном токене",
             "Две причины по частоте. Первая: WB ждёт raw-токен в "
             "<b class=\"mono\">Authorization</b> без <b class=\"mono\">Bearer</b>. "
             "Вторая: активный кабинет в "
             "<b class=\"mono\">~/.marketplace-mcp/cabinets.json</b> имеет приоритет над "
             "переменными окружения и затеняет то, что вы экспортировали."),
            ("404 или пустой ответ на рабочем методе",
             "Проверьте хост. У WB семнадцать доменов по назначению, и статистика на "
             "домене контента не отвечает. Таблица хостов выше."),
            ("429, превышен лимит запросов",
             "Лимиты у WB заданы поштучно и местами очень жёсткие: у части методов это "
             "один запрос в минуту, у отчётов бывает и реже. Лимит привязан к методу, "
             "а не к аккаунту целиком, поэтому упереться можно на одном отчёте, пока "
             "остальное работает."),
        ],
        "prompts": [
            "покажи продажи на WB за неделю",
            "вытащи финотчёт реализации за прошлый месяц",
            "что пора дозаказать, посчитай дни покрытия",
            "какие товары рискуют уйти в out-of-stock",
        ],
        "methods_note": ("Найдите задачу в таблице и проверьте домен запроса. "
                         "Для каждого хоста указано количество методов в коннекторе."),
        "doc": ("https://dev.wildberries.ru/", "dev.wildberries.ru"),
        "faq": [
            ("Как получить API-токен Wildberries?",
             "seller.wildberries.ru, раздел Настройки, пункт Доступ к API. Токен один на "
             "все хосты, но при создании выбираются категории доступа: выданный только "
             "под контент токен не пустят в статистику."),
            ("Почему API Wildberries отвечает 401, хотя токен верный?",
             "Wildberries ждёт raw-токен в заголовке Authorization без префикса Bearer. "
             "Вторая частая причина: активный кабинет в ~/.marketplace-mcp/cabinets.json "
             "имеет приоритет над переменными окружения и молча затеняет их."),
            ("Какой адрес у API Wildberries?",
             "Единого адреса нет. У Wildberries семнадцать хостов по назначению: "
             "marketplace-api для сборочных заданий, statistics-api для продаж и "
             "остатков, content-api для карточек, discounts-prices-api для цен, "
             "seller-analytics-api для аналитики, feedbacks-api для отзывов и так далее. "
             "Полная таблица есть на этой странице."),
            ("Что делать при «превышен лимит запросов к API Wildberries»?",
             "Лимиты заданы поштучно, у части методов это один запрос в минуту. Лимит "
             "привязан к методу, а не к аккаунту, поэтому упереться можно на одном "
             "отчёте, пока остальные методы работают. Помогает кэшировать ответ и не "
             "дёргать отчёт в цикле."),
        ],
    },
    "yandex-market-api": {
        "title": "API Яндекс Маркета для продавцов: Api-Key, методы и ошибки",
        "h1": "API Яндекс Маркета",
        "provider": "Яндекс Маркета",
        "desc": ("Как получить Api-Key в кабинете партнёра Яндекс Маркета, что умеет "
                 "Partner API, карта из 162 методов по темам: заказы, отчёты, поставки, "
                 "товары, цены, отзывы и индекс качества."),
        "lead": ("Для подключения нужен Api-Key из кабинета партнёра. Уточните, "
                 "какой идентификатор требует метод — бизнеса или кампании."),
        "keys": [
            ("Где взять Api-Key",
             "Кабинет партнёра <b class=\"mono\">partner.market.yandex.ru</b>, раздел "
             "<b>Настройки</b>, пункт <b>Доступ к API</b>. Ключ уходит в заголовок "
             "<b class=\"mono\">Api-Key</b>, хост "
             "<b class=\"mono\">api.partner.market.yandex.ru</b>."),
            ("Бизнес и кампания это разные идентификаторы",
             "Часть методов адресуется идентификатором бизнеса, часть номером кампании "
             "(магазина). Подставить один вместо другого даёт не ошибку доступа, а "
             "пустой ответ, что путает сильнее."),
            ("Где он лежит",
             "В <b class=\"mono\">~/.marketplace-mcp/cabinets.json</b> с правами "
             "<b class=\"mono\">chmod 600</b>, локально."),
        ],
        "errors": [
            ("Пустой ответ вместо данных",
             "Чаще всего перепутаны идентификатор бизнеса и номер кампании. Ошибки "
             "доступа при этом не будет, ответ придёт корректный и пустой."),
            ("Ошибка в имени поля",
             "Каталог методов собран из официального OpenAPI-документа, а живой прогон "
             "на реальных кабинетах ещё не делался. Неточности в именах полей возможны. "
             "<b class=\"mono\">describe_method</b> покажет схему, "
             "<b class=\"mono\">ym_get_raw</b> даст поправить запрос на месте."),
            ("Метод не находится по названию",
             "Ищите по теме, а не по имени: спросите агента «что ты умеешь по Яндекс "
             "Маркету», он покажет разделы и подберёт метод сам."),
        ],
        "prompts": [
            "покажи заказы на Яндекс Маркете за неделю",
            "какой у меня индекс качества и что его роняет",
            "собери отчёт по продажам за месяц",
            "покажи товары в карантине цен",
        ],
        "doc": ("https://yandex.ru/dev/market/partner-api/doc/ru/",
                "yandex.ru/dev/market/partner-api"),
        "faq": [
            ("Как получить API-ключ Яндекс Маркета?",
             "partner.market.yandex.ru, раздел Настройки, пункт Доступ к API. Ключ "
             "уходит в заголовок Api-Key, хост api.partner.market.yandex.ru."),
            ("Почему Partner API возвращает пустой ответ?",
             "Чаще всего перепутаны идентификатор бизнеса и номер кампании. Часть "
             "методов адресуется бизнесом, часть кампанией, и подстановка одного вместо "
             "другого даёт не ошибку доступа, а корректный пустой ответ."),
            ("Сколько методов Яндекс Маркета поддерживает marketplaces-mcp-ru?",
             "162, собранных из официального OpenAPI-документа: заказы, отчёты, "
             "поставки, товары, цены, отзывы, чаты и индекс качества. Живой прогон на "
             "реальных кабинетах пока не делался, поэтому неточности в именах полей "
             "возможны."),
        ],
    },
    "avito-api": {
        "title": "API Авито для бизнеса: client_id, client_secret и карта методов",
        "h1": "API Авито",
        "desc": ("Как получить client_id и client_secret в разделе Интеграции на Авито, "
                 "как работает OAuth2, карта из 64 методов: объявления, заказы Авито "
                 "Доставки, мессенджер, продвижение, отзывы и остатки."),
        "lead": ("Коннектор обменивает client_id и client_secret на временный токен "
                 "OAuth2 и обновляет его автоматически."),
        "keys": [
            ("Где взять пару",
             "На <b class=\"mono\">avito.ru</b>: <b>Для бизнеса</b>, раздел "
             "<b>Интеграции</b>, пункт <b>API</b>. Там выдаётся "
             "<b class=\"mono\">client_id</b> и <b class=\"mono\">client_secret</b>. "
             "Хост запросов <b class=\"mono\">api.avito.ru</b>."),
            ("Как это превращается в токен",
             "Пара меняется на access-токен по OAuth2, срок жизни ограничен. Сервер "
             "обновляет токен сам, вручную ничего перевыпускать не нужно."),
            ("Где всё лежит",
             "В <b class=\"mono\">~/.marketplace-mcp/cabinets.json</b> с правами "
             "<b class=\"mono\">chmod 600</b>, локально."),
        ],
        "errors": [
            ("401 после того, как всё работало",
             "Токен Авито живёт ограниченное время. Если запрос идёт мимо сервера, "
             "своим кодом, токен надо обновлять; через сервер это происходит само."),
            ("403 на методе, который есть в документации",
             "У Авито доступ к разделам выдаётся по заявке и не одинаков у всех "
             "аккаунтов. Мессенджер и Авито Доставка открываются не каждому бизнесу."),
            ("Ошибка в имени поля",
             "Каталог собран из официальных документов, живой прогон на реальных "
             "кабинетах ещё не делался. <b class=\"mono\">describe_method</b> покажет "
             "схему, <b class=\"mono\">avito_get_raw</b> даст поправить запрос на месте."),
        ],
        "prompts": [
            "покажи статистику по объявлениям за неделю",
            "какие заказы Авито Доставки в работе",
            "собери непрочитанные сообщения из мессенджера",
            "Сверь остатки по объявлениям с моим списком. Покажи разницу и обнови остатки только после моего подтверждения.",
        ],
        "doc": ("https://developers.avito.ru/", "developers.avito.ru"),
        "faq": [
            ("Как получить API-ключ Авито?",
             "На avito.ru: раздел Для бизнеса, пункт Интеграции, подраздел API. Авито "
             "выдаёт не ключ, а пару client_id и client_secret, которая по OAuth2 "
             "меняется на токен с ограниченным сроком жизни."),
            ("Есть ли у Авито API для объявлений и мессенджера?",
             "Да. В каталоге 64 метода: объявления и статистика, заказы Авито Доставки, "
             "мессенджер, продвижение, отзывы и рейтинг, остатки, автозагрузка "
             "объявлений файлом, баланс и операции."),
            ("Почему API Авито отвечает 403?",
             "Доступ к разделам у Авито выдаётся по заявке и не одинаков у всех "
             "аккаунтов. Мессенджер и Авито Доставка открываются не каждому бизнесу."),
        ],
    },
}

NAV = """<a class="skip" href="#top">К содержанию</a>
<svg class="symbols" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <symbol id="arrow" viewBox="0 0 24 24"><path d="M4 12h16m-7-7 7 7-7 7"/></symbol>
  <symbol id="copy" viewBox="0 0 24 24"><rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 5V4a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h1"/></symbol>
  <symbol id="check" viewBox="0 0 24 24"><path d="m4 12 5 5L20 6"/></symbol>
</svg>

<header>
  <div class="wrap nav">
    <a class="brand" href="index.html" aria-label="marketplaces-mcp-ru, на главную">
      <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">
        <path fill="currentColor" d="M7 3h22a6 6 0 0 1 6 6v14a6 6 0 0 1-6 6H16L5 35l2-6a6 6 0 0 1-6-6V9a6 6 0 0 1 6-6Z"/>
        <path stroke="#141019" stroke-width="4.5" d="M10 23v-7m8 7V12m8 11V8"/>
      </svg>
      marketplaces-mcp-ru
    </a>
    <button class="menu-toggle" type="button" aria-expanded="false" aria-controls="navigation" hidden>
      Меню <svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M3 8h18M3 16h18"/></svg>
    </button>
    <nav id="navigation" aria-label="Основная навигация">
{markets}
      <a href="{business}">Деловые сервисы</a>
      <a class="github" href="{repo}">GitHub <svg class="icon out" aria-hidden="true"><use href="#arrow"/></svg></a>
    </nav>
  </div>
</header>"""

FOOTER = """<footer>
  <div class="wrap foot">
    <p>marketplaces-mcp-ru · alpha · MIT<br>Проект <a href="https://aifrontier.tech">AI Frontier</a></p>
    <div>
      <a href="privacy.html">Конфиденциальность</a>
      <a href="{repo}">GitHub</a>
      <a href="{business}">business-mcp-ru</a>
      <a href="https://moysklad-mcp-ru.aifrontier.tech/">moysklad-mcp-ru</a>
      <a href="https://t.me/gorilla_under_hood">Telegram</a>
      <a href="https://ilyautov.github.io/">Все проекты</a>
    </div>
  </div>
</footer>
<div id="copy-status" role="status"></div>"""


def render_nav(current: str) -> str:
    links = []
    for slug, (_, name) in WRAPPERS.items():
        active = ' aria-current="page"' if slug == current else ""
        links.append(f'      <a href="{slug}.html"{active}>{esc(name)}</a>')
    return NAV.format(markets="\n".join(links), repo=REPO, business=BUSINESS)


def render_theme_table(rows, caption):
    labels = ("Всего", "Чтение", "Запись", "Необратимые")

    def row(label, values):
        counts = "".join(
            f'<td class="num" data-label="{heading}">{count}</td>'
            for heading, count in zip(labels, values)
        )
        return f'<tr><th scope="row">{esc(label)}</th>{counts}</tr>'

    body = "\n".join("        " + row(name, counts) for name, *counts in rows)
    totals = [sum(values) for values in zip(*(item[1:] for item in rows))]
    if totals[0] != sum(totals[1:]):
        raise ValueError(f"Не определён тип операции в таблице {caption}")
    headings = "".join(f'<th scope="col" class="num">{s}</th>' for s in labels)
    return f"""      <table class="mtable themes">
        <caption>{esc(caption)}</caption>
        <thead><tr><th scope="col">Раздел</th>{headings}</tr></thead>
        <tbody>
{body}
        </tbody>
        <tfoot>{row("Итого", totals)}</tfoot>
      </table>"""


def render_host_table(rows):
    body = "\n".join(
        f'        <tr><th scope="row" class="mono">{esc(host)}</th>'
        f'<td class="num" data-label="Методов">{count}</td><td>{esc(label)}</td></tr>'
        for host, count, label in rows
    )
    return f"""      <table class="mtable hosts">
        <caption>Хосты API Wildberries</caption>
        <thead><tr><th scope="col">Хост</th><th scope="col" class="num">Методов</th><th scope="col">Назначение</th></tr></thead>
        <tbody>
{body}
        </tbody>
        <tfoot><tr><th scope="row">Итого</th><td class="num" data-label="Методов">{sum(n for _, n, _ in rows)}</td><td></td></tr></tfoot>
      </table>"""


def build_page(slug: str, cfg: dict, tables_html: str) -> str:
    url = "%s/%s.html" % (SITE, slug)
    wrap_pkg, wrap_name = WRAPPERS[slug]
    wrap_repo = "https://github.com/ilyautov/" + wrap_pkg
    # Вопрос «а можно только один маркетплейс» задают чаще, чем кажется, и
    # ответ на него это имя пакета. Дописывается здесь, а не в PAGES, чтобы
    # формулировка на всех четырёх страницах была одна.
    faq = list(cfg["faq"]) + [(
        "Можно поставить только %s, без остальных маркетплейсов?" % wrap_name,
        "Да, для этого есть отдельный пакет %s: он поднимает один сервер %s, без "
        "остальных площадок. Внутри тот же код и тот же каталог, что в "
        "marketplaces-mcp-ru, они приходят зависимостью. Строка установки лежит "
        "в его репозитории." % (wrap_pkg, wrap_name),
    )]
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q,
             "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in faq
        ],
    }
    crumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "marketplaces-mcp-ru",
             "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": cfg["h1"], "item": url},
        ],
    }

    keys = "\n".join(
        f'        <li><h3>{esc(heading)}</h3><p>{body}</p></li>'
        for heading, body in cfg["keys"]
    )

    def disclosures(items):
        return "\n".join(
            f'        <details><summary><h3>{esc(heading)}</h3></summary>'
            f'<p>{answer}</p></details>' for heading, answer in items
        )

    # Error explanations contain trusted inline markup. FAQ answers are plain text.
    errors = disclosures(cfg["errors"])
    faq_html = disclosures((question, esc(answer)) for question, answer in faq)
    prompts = "\n".join('          <span class="prompt">%s</span>' % esc(p)
                        for p in cfg["prompts"])

    doc_url, doc_label = cfg["doc"]

    return """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:type" content="article">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{site}/assets/social-preview.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{url}">
<link rel="icon" type="image/png" href="assets/social-preview.png">
<link rel="apple-touch-icon" href="assets/social-preview.png">
<link rel="stylesheet" href="home.css">
<link rel="stylesheet" href="guides.css">
<script src="home.js" defer></script>
<script type="application/ld+json">
{crumbs}
</script>
<script type="application/ld+json">
{faq_ld}
</script>
</head>
<body class="guide">
{nav}

<main id="top" tabindex="-1">
  <section class="hero">
    <div class="scene">
      <img src="assets/ai-couriers-wide.jpg" width="1280" height="640" fetchpriority="high" alt="Горо и курьер показывают на планшете связь ИИ с заказами, ценами, остатками и продажами">
    </div>
    <div class="wrap hero-copy">
      <div class="eyebrow crumbs" role="navigation" aria-label="Хлебные крошки">
        <a href="index.html">Главная</a> / <a href="index.html#api">Справочники API</a>
      </div>
      <h1><em>API</em> {market}</h1>
      <p class="lead">{lead}</p>
      <div class="cta-row">
        <a class="btn primary" href="index.html#install">Установить бесплатно <svg class="icon out" aria-hidden="true"><use href="#arrow"/></svg></a>
        <a class="btn secondary" href="{doc_url}"><span>Документация<span class="provider"> {provider}</span></span> <svg class="icon out" aria-hidden="true"><use href="#arrow"/></svg></a>
      </div>
    </div>
  </section>

  <div class="toc" role="navigation" aria-label="Разделы справочника">
    <div class="wrap">
      <a href="#keys"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><circle cx="16" cy="8" r="6"/><path d="m12 12-9 9m2-2 3 3m0-6 2 2m6-11 1 1"/></svg>Доступ</a>
      <a href="#methods"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M10 10v10"/></svg>Карта методов</a>
      <a href="#errors"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M12 3 2 21h20L12 3Zm0 7v4m0 3v.2"/></svg>Ошибки</a>
      <a href="#chat"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M6 3h12a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3H9l-6 4V6a3 3 0 0 1 3-3ZM8 9h8m-8 4h5"/></svg>Запросы в чате</a>
      <a href="#faq"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4 2c-1 .7-1.5 1.1-1.5 2.2m0 3v.2"/></svg>Вопросы</a>
      <a href="#opensource"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="m7 7-5 5 5 5m10-10 5 5-5 5m-4-13-2 16"/></svg>Код проекта</a>
    </div>
  </div>

  <section class="chapter" id="keys">
    <div class="wrap split">
      <div class="sec-head">
        <div class="eyebrow">Подключение</div>
        <h2>Как получить доступ</h2>
        <a class="more" href="#chat">Как работать через ИИ <svg class="icon down" aria-hidden="true"><use href="#arrow"/></svg></a>
      </div>
      <ol class="steps">
{keys}
      </ol>
    </div>
  </section>

  <section class="chapter" id="methods">
    <div class="wrap">
      <div class="sec-head">
        <h2>Карта методов</h2>
        <p>{methods_note}</p>
      </div>
{tables}
      <p class="reference">Таблицы собраны из каталога коннектора. Часть методов импортирована из спецификаций и не проверена на реальных кабинетах. Перед вызовом сверьте версию, путь и тип запроса с <a href="{doc_url}">документацией площадки на {doc_label}</a>.</p>
    </div>
  </section>

  <section class="chapter" id="errors">
    <div class="wrap split">
      <div class="sec-head">
        <h2>Частые ошибки</h2>
        <p>Откройте описание ошибки, чтобы узнать, что проверить в первую очередь.</p>
      </div>
      <div>
{errors}
      </div>
    </div>
  </section>

  <section class="chapter" id="chat">
    <div class="wrap">
      <div class="split">
        <div class="sec-head">
          <div class="eyebrow">MCP-коннектор · MIT</div>
          <h2>Запросы в чате</h2>
          <p>Подключите кабинет к ИИ-ассистенту с поддержкой MCP. Вставьте запрос в чат и проверьте предложенные изменения перед подтверждением.</p>
        </div>
        <div>
{prompts}
        </div>
      </div>
      <div class="split setup">
        <div class="sec-head">
          <h3>Установка коннектора</h3>
          <p>Коннектор бесплатный. Подписка на AI Frontier не нужна. Если вам нужен только {wrap_name}, установите пакет <a href="{wrap_repo}"><code>{wrap_pkg}</code></a>.</p>
          <a class="btn primary" href="index.html#install">Установить бесплатно <svg class="icon out" aria-hidden="true"><use href="#arrow"/></svg></a>
        </div>
        <div>
          <h3>Все четыре площадки</h3>
          <p>Выберите одну команду для запуска общего сервера.</p>
          <code class="command">npx -y marketplaces-mcp-ru</code>
          <code class="command">uvx marketplaces-mcp-ru</code>
          <p>Для Claude Desktop скачайте файл <code>.mcpb</code> из <a href="{repo}/releases">GitHub Releases</a>.</p>
        </div>
      </div>
      <p class="service-link">Для сверки продаж и возвратов на вашей выгрузке можно отдельно заказать <a href="{service}">платный предпилот AI Frontier</a>.</p>
    </div>
  </section>

  <section class="chapter" id="faq">
    <div class="wrap split">
      <h2>Частые вопросы</h2>
      <div>
{faq_html}
      </div>
    </div>
  </section>

  <section id="opensource">
    <div class="wrap">
      <div class="eyebrow">Открытый проект · MIT</div>
      <h2>Каталог методов <em>на GitHub</em></h2>
      <p>В репозитории есть исходный код и каталоги, из которых собраны таблицы этого справочника.</p>
      <div class="cta-row">
        <a class="btn primary" href="{repo}">Открыть на GitHub <svg class="icon out" aria-hidden="true"><use href="#arrow"/></svg></a>
        <a class="btn secondary" href="{wrap_repo}">Пакет {wrap_pkg}</a>
        <a class="btn secondary" href="{repo}/issues">Сообщить об ошибке</a>
      </div>
    </div>
  </section>
</main>

{footer}

</body>
</html>
""".format(
        title=esc(cfg["title"]), desc=esc(cfg["desc"]), url=url, site=SITE,
        crumbs=json.dumps(crumbs_ld, ensure_ascii=False, indent=2),
        faq_ld=json.dumps(faq_ld, ensure_ascii=False, indent=2),
        nav=render_nav(slug), market=esc(cfg["h1"].removeprefix("API ")),
        provider=esc(cfg.get("provider", wrap_name)), lead=esc(cfg["lead"]),
        keys=keys, tables=tables_html, doc_url=doc_url, doc_label=doc_label,
        methods_note=esc(cfg.get("methods_note", (
            "В каждом разделе указано, сколько методов читают данные, "
            "меняют их или выполняют необратимые действия."
        ))),
        errors=errors, prompts=prompts, faq_html=faq_html, repo=REPO, service=SERVICE,
        wrap_pkg=wrap_pkg, wrap_name=esc(wrap_name), wrap_repo=wrap_repo,
        footer=FOOTER.format(repo=REPO, business=BUSINESS),
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="ничего не писать, только собрать и сверить с файлами на диске")
    args = ap.parse_args()

    ozon = load("ozon_mcp/endpoints.yaml")
    perf = load("ozon_mcp/perf_endpoints.yaml")
    wb = load("wb_mcp/endpoints.yaml")
    ya = load("yandex_mcp/endpoints.yaml")
    av = load("avito_mcp/endpoints.yaml")

    total = len(ozon) + len(perf) + len(wb) + len(ya) + len(av)
    if total != 1064:
        raise SystemExit("Всего методов %d, а README обещает 1064. Сверь цифру." % total)

    # у Авито и Яндекса разделы уже названы по-русски, группировать нечего
    av_themes = {s: [s] for s in sorted({e["section"] for e in av})}

    tables = {
        "ozon-api": (render_theme_table(theme_rows(ozon, OZON_THEMES),
                                        "Методы Seller API (%d)" % len(ozon))
                     + "\n" +
                     render_theme_table(theme_rows(perf, OZON_PERF_THEMES),
                                        "Performance API (реклама), %d методов" % len(perf))),
        "wildberries-api": (render_host_table(host_rows(wb))),
        "yandex-market-api": render_theme_table(theme_rows(ya, YANDEX_THEMES),
                                                "Partner API, %d методов" % len(ya)),
        "avito-api": render_theme_table(theme_rows(av, av_themes),
                                        "API Авито, %d метода" % len(av)),
    }

    stale = []
    for slug, cfg in PAGES.items():
        page = build_page(slug, cfg, tables[slug])
        path = DOCS / (slug + ".html")
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != page:
                stale.append(path.name)
        else:
            path.write_text(page, encoding="utf-8")
            print("собрано: docs/%s.html (%d байт)" % (slug, len(page.encode())))

    if args.check:
        if stale:
            print("страницы разошлись с каталогом: " + ", ".join(stale), file=sys.stderr)
            return 1
        print("все страницы совпадают с каталогом")
        return 0

    # sitemap: главная плюс сгенерированные страницы
    today = date.today().isoformat()
    # Политика конфиденциальности меняется редко и веса ей не нужно, но в карте
    # она обязана быть: каталог коннекторов Claude проверяет её доступность.
    urls = ([("%s/" % SITE, "weekly", "1.0")]
            + [("%s/%s.html" % (SITE, s), "weekly", "0.8") for s in PAGES]
            + [("%s/privacy.html" % SITE, "monthly", "0.3")])
    body = "\n".join(
        "  <url>\n    <loc>%s</loc>\n    <lastmod>%s</lastmod>\n"
        "    <changefreq>%s</changefreq>\n    <priority>%s</priority>\n  </url>"
        % (u, today, freq, pri) for u, freq, pri in urls)
    (DOCS / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + body + "\n</urlset>\n", encoding="utf-8")
    print("собрано: docs/sitemap.xml (%d адресов)" % len(urls))
    return 0


if __name__ == "__main__":
    # Keep Cyrillic diagnostics readable when Windows redirects the CLI output.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
