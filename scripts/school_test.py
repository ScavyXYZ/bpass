"""School walkthrough. Runs only in a disposable local demo with synthetic cameras."""

import os
import secrets
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def walkthrough(page, url):
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.set_default_timeout(8000)
    page.goto(url + "/console/?tab=points")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def section(name):
        page.locator("nav").get_by_role("button", name=name, exact=True).click()

    def row(text):
        return page.locator("tr").filter(has_text=text)

    def submit():
        page.locator("dialog button[type=submit]").click()

    def camera(name, number):
        page.fill("dialog [name=name]", name)
        page.select_option("[name=source_type]", "synthetic")
        page.fill("[name=source]", str(number))

    click("Увійти")
    expect(page.locator("table.terminals")).to_be_visible()
    # Only the test fixture provisions the operator. All daily actions use the UI.
    guard_password = secrets.token_urlsafe(20)
    res = page.request.post(
        url + "/api/users",
        headers={"X-FacePass-Client": "console"},
        data={
            "name": "Охоронець",
            "role_id": "operator",
            "identifier": "guard-test",
            "password": guard_password,
        },
    )
    assert res.ok, res.text()
    gate = "Вхід до школи"
    section("Камери")
    for name, number in [("Камера входу", 5), ("Додаткова камера", 7)]:
        click("+ Додати камеру")
        expect(page.locator("dialog [name=access_point_id]")).to_have_count(0)
        camera(name, number)
        submit()
        expect(page.locator("article").filter(has_text=name)).to_contain_text("Без термінала")
    section("Термінали")
    click("+ Додати термінал")
    expect(page.locator("dialog [name=direction]")).to_have_count(0)
    page.fill("[name=name]", gate)
    page.get_by_label("Камера входу").check()
    submit()
    expect(row(gate)).to_contain_text("Камера входу")
    row(gate).get_by_text("Змінити").click()
    expect(page.get_by_label("Камера входу")).to_be_checked()
    page.get_by_label("Додаткова камера").check()
    submit()
    expect(row(gate)).to_contain_text("Додаткова камера")
    print("Admin: cameras assigned from terminal creation and editing")
    section("Камери")
    extra = page.locator("article").filter(has_text="Додаткова камера")
    extra.get_by_text("Видалити", exact=True).click()
    expect(page.locator("dialog")).to_contain_text(gate)
    click("Скасувати")
    extra.get_by_text("Видалити", exact=True).click()
    click("Видалити камеру")
    expect(extra).to_have_count(0)
    expect(page.get_by_text("Камера входу", exact=True)).to_be_visible()
    print("Admin: cancelled then confirmed removal of a second camera")
    click("+ Додати камеру")
    camera("Буфет", 6)
    page.check("dialog [name=checkout]")
    submit()
    expect(page.get_by_text("Відкрити касу", exact=True)).to_be_visible()
    section("Користувачі")
    click("+ Додати користувача")
    page.fill("[name=name]", "Тестовий учасник")
    expect(page.locator("dialog [name=identifier]")).to_have_count(0)
    page.check("[name=face_pay]")
    page.get_by_label(gate, exact=False).check()
    submit()
    code = row("Тестовий учасник").locator("td").nth(1).inner_text()
    assert code.isdigit() and len(code) == 6
    expect(page.locator("dialog")).to_contain_text(code)
    expect(page.locator("dialog [name=camera] option:checked")).to_contain_text("Камера входу")
    page.keyboard.press("Escape")
    row(code).get_by_text("Поповнити").click()
    page.fill("[name=amount]", "100")
    submit()
    expect(row(code)).to_contain_text("100,00")
    click("Вийти")
    page.fill("[name=identifier]", "guard-test")
    page.fill("[name=password]", guard_password)
    click("Увійти")
    expect(row(code)).to_be_visible()
    expect(page.locator("[data-a=credit],[data-a=person]")).to_have_count(0)
    page.fill("input[type=search]", code)
    row(code).get_by_text("Додати обличчя").click()
    expect(page.locator("dialog")).to_contain_text(gate)
    page.locator("dialog input[type=checkbox]").check()
    submit()
    expect(row(code)).to_contain_text("Зареєстровано")
    print("Operator: enrollment with consent, no admin controls")
    click("Перевірка стенда")
    expect(page.locator("#readiness-report h3")).to_have_text("Автоматичні перевірки пройдено")
    page.select_option("#expected-cameras", "4")
    expect(page.locator("#readiness-report h3")).to_have_text("Автоматичні перевірки пройдено")
    page.select_option("#expected-cameras", "5")
    expect(page.locator("#readiness-report h3")).to_have_text("Автоматичні перевірки пройдено")
    page.check("#check-controller")
    expect(page.locator("#readiness-report h3")).to_have_text("Стенд потребує підготовки")
    page.uncheck("#check-controller")
    expect(page.locator("#readiness-report h3")).to_have_text("Автоматичні перевірки пройдено")
    page.get_by_role("button", name="Закрити", exact=True).click()
    print("Operator: readiness checks, five-camera target and missing controller detected")
    section("Термінали")
    expect(row(gate)).to_be_visible()
    expect(page.locator("[data-a=point],[data-a=linkCam]")).to_have_count(0)
    for terminal, outcome in [
        (gate, "Прохід дозволено"),
        ("West lobby", "Відмовлено"),
        (gate, "Прохід дозволено"),
    ]:
        row(terminal).get_by_text("Перегляд").click()
        page.select_option("[name=demo-member]", code)
        click("Змоделювати прохід")
        expect(page.locator("#demo-passage strong")).to_contain_text(outcome)
        click("Закрити")
        page.wait_for_url("**/?tab=points")
    section("Журнал")
    expect(row(code).first).to_contain_text("Камера входу")
    expect(page.locator("tbody tr")).to_have_count(2)
    expect(row(code).first).to_contain_text("Вихід")
    expect(row(code).last).to_contain_text("Вхід")
    row(code).first.locator(".photo").click()
    page.wait_for_function("document.querySelector('dialog img')?.naturalWidth>0")
    click("Закрити")
    print("Operator: entry, denial, exit at same gate with photo")
    section("Каса")
    page.fill("#sale [name=amount]", "35,50")
    click("Оплатити обличчям")
    expect(page.locator("#payment-result.in")).to_contain_text("64,50")
    click("Нова покупка")
    page.set_viewport_size({"width": 390, "height": 844})
    page.fill("#sale [name=amount]", "65")
    click("Оплатити обличчям")
    expect(page.locator("#payment-result.out")).to_contain_text("64,50")
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    section("Стенд")
    expect(page.locator(".bd-card")).to_have_count(5)
    expect(page.locator(".bd-events")).to_contain_text("Недостатньо коштів")
    expect(page.locator(".bd-events")).to_contain_text("Оплачено")
    expect(page.locator(".bd-events")).to_contain_text("Вихід")
    expect(page.locator(".bd-events")).to_contain_text("У доступі відмовлено")
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_function("""() => [...document.querySelectorAll('.bd-card img')]
        .filter(img => img.naturalWidth > 0).length === 5""")
    page.locator(".bd-full").click()
    page.wait_for_function("!!document.fullscreenElement")
    if os.getenv("BPASS_BOARD_PREVIEW"):
        page.screenshot(path=os.environ["BPASS_BOARD_PREVIEW"])
    page.locator(".bd-full").click()
    page.wait_for_function("!document.fullscreenElement")
    for action, count in [("disconnect", 4), ("reconnect", 5)]:
        response = page.request.post(
            url + "/api/demo/cameras/cam-01/" + action, headers={"X-FacePass-Client": "console"}
        )
        assert response.ok
        expect(page.locator(".bd-card.online")).to_have_count(count)
    page.wait_for_function("document.querySelector('.bd-card img')?.naturalWidth>0")
    print("Board: 5 feeds, access, denial, checkout, mobile layout and fullscreen")
    section("Термінали")
    expect(row(gate)).to_be_visible()
    assert not errors, errors
    print("Buffet: debit and insufficient funds. Returned to the entrance on mobile")


def main():
    from app.main import create_app
    from app.core.config import Config

    os.chdir(ROOT)
    with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
        base = Path(directory)
        app = create_app(
            Config(mode="demo", data_dir=base, led_port=None, detector=base / "none", _env_file=None)
        )
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv("PLAYWRIGHT_CHROMIUM"))
                walkthrough(browser.new_page(viewport={"width": 1280, "height": 800}), url)
                browser.close()
        finally:
            server.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    main()
