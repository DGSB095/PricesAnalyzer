"""Run against a separately configured test deployment using its public Go address."""

import argparse
import re
from time import monotonic
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def application(page, app, catalog, mode, check_forecast, source_name):
    expect(page.get_by_role("heading", name="Обзор", exact=True)).to_be_visible()
    page.get_by_role("button", name="Тёмная", exact=True).click()
    expect(page.get_by_role("button", name="Тёмная", exact=True)).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Светлая", exact=True).click()
    page.get_by_role("link", name="Настройки", exact=True).click()
    expect(page.get_by_role("heading", name="Состояние системы")).to_be_visible()
    expect(page.get_by_text("qwen3-vl:2b", exact=True)).to_be_visible()
    page.goto(f"{app}/sources/new")
    expect(page.get_by_role("heading", name="Добавить источник")).to_be_visible()
    page.get_by_label(re.compile("Название источника")).fill(source_name)
    page.get_by_label(re.compile("URL страницы каталога")).fill(catalog)
    page.get_by_label("Режим сбора").select_option(mode)
    page.get_by_role("button", name="Добавить источник").click()
    page.wait_for_url("**/sources", timeout=10000)
    started = monotonic()
    with page.expect_response(lambda response: response.request.method == "POST" and response.url.endswith("/runs")) as submission:
        page.get_by_role("button", name=f"Запустить: {source_name}", exact=True).click()
    assert submission.value.status == 202
    run = submission.value.json()
    page.wait_for_url("**/history/*", timeout=10000)
    expect(page.get_by_role("heading", name=source_name)).to_be_visible()
    run_path = f"{app}/api/runs/{run['id']}"
    while monotonic() - started < 650:
        current = page.request.get(run_path).json()
        if current["status"] not in {"pending", "running"}:
            break
        page.wait_for_timeout(2000)
    else:
        raise AssertionError("Parsing did not complete")
    assert current["status"] in {"success", "partial"} and current["productCount"] > 0, current
    print("BROWSER RUN", current["status"], current["productCount"], current["pagesProcessed"],
          f"{monotonic() - started:.2f}s", flush=True)

    page.get_by_role("link", name="Товары источника").click()
    page.get_by_role("textbox", name="Поиск по названию").fill("Tipping")
    page.get_by_role("combobox", name="Сортировка").select_option("price-desc")
    page.get_by_role("combobox", name="Наличие").select_option("in_stock")
    page.get_by_role("link", name="Tipping the Velvet", exact=True).click()
    expect(page.get_by_role("heading", name="История цены и количества")).to_be_visible()
    expect(page.get_by_text("53,74 GBP").first).to_be_visible()
    page.get_by_role("button", name="Добавить в мониторинг", exact=True).click()
    expect(page.get_by_role("link", name="В мониторинге")).to_be_visible()
    page.get_by_role("button", name="Обновить предложение").click()
    expect(page.get_by_text("Проверка поставлена в очередь", exact=False)).to_be_visible()
    expect(page.get_by_text("Проверка завершена", exact=False)).to_be_visible(timeout=160000)
    offer_id = urlsplit(page.url).path.split("/")[-1]
    assert len(page.request.get(f"{app}/api/offers/{offer_id}/history").json()) >= 2

    page.get_by_role("link", name="Поиск", exact=True).click()
    page.get_by_label("Название", exact=True).fill("Tipping the Velvet")
    page.get_by_role("checkbox", name=source_name, exact=True).check()
    page.get_by_role("button", name="Найти предложения").click()
    expect(page.get_by_role("link", name="Tipping the Velvet")).to_be_visible()

    page.get_by_role("link", name="Мониторинг", exact=True).click()
    watched = page.get_by_role("row").filter(has_text=source_name)
    expect(watched.get_by_role("link", name="Tipping the Velvet")).to_be_visible()
    watched.get_by_role("button", name="История", exact=True).click()
    expect(page.get_by_role("heading", name="Проверки · Tipping the Velvet")).to_be_visible()
    page.get_by_role("link", name="Аналитика", exact=True).click()
    if check_forecast:
        selection = page.get_by_label("Предложение поставщика")
        option = selection.locator("option", has_text="синтетические данные")
        expect(option).to_have_count(1)
        selection.select_option(option.get_attribute("value"))
        page.get_by_role("combobox", name="Метод", exact=True).select_option("all")
        page.get_by_role("button", name="Рассчитать прогноз").click()
        expect(page.get_by_role("img", name="История и прогноз цены")).to_be_visible()
        expect(page.get_by_role("cell", name=re.compile("Метод Холта"))).to_be_visible()
        page.get_by_role("checkbox", name="Метод Холта").uncheck()
        page.get_by_role("combobox", name="Метод", exact=True).select_option("linear_regression")
        page.get_by_role("button", name="Рассчитать прогноз").click()
        expect(page.get_by_role("cell", name=re.compile("Линейная регрессия"))).to_be_visible()
    page.get_by_role("link", name="История запусков", exact=True).click()
    expect(page.get_by_role("link", name=source_name, exact=True).first).to_be_visible()
    return offer_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, help="Go address, for example http://localhost:8080")
    parser.add_argument("--catalog", default="https://books.toscrape.com/")
    parser.add_argument("--mode", default="basic", choices=["basic", "extended"])
    parser.add_argument("--name", default="Books E2E")
    parser.add_argument("--forecast", action="store_true", help="Require a seeded demo deployment")
    args = parser.parse_args()
    app = args.app.rstrip("/")
    failures, destinations = [], set()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda error: failures.append(str(error)))
        page.on("console", lambda message: failures.append(message.text) if message.type == "error" else None)
        page.on("response", lambda response: failures.append(f"{response.status} {response.url}") if response.status >= 500 else None)
        page.on("request", lambda request: destinations.add(urlsplit(request.url).netloc) if "/api/" in request.url else None)
        page.goto(app)
        offer_id = application(page, app, args.catalog, args.mode, args.forecast, args.name)
        browser.close()
    assert destinations == {urlsplit(app).netloc}, destinations
    assert not failures, failures
    print("BROWSER OK", offer_id, "one API origin", destinations, flush=True)


if __name__ == "__main__":
    main()
