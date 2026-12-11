from pathlib import Path
import json

from playwright.sync_api import sync_playwright

from browser_test import ROOT, executable

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=executable(), headless=True, args=["--no-sandbox"])
    page = browser.new_page()
    page.on("pageerror", lambda err: print("PAGE ERROR", err))
    page.on("console", lambda message: print("CONSOLE", message.type, message.text))
    page.goto("http://127.0.0.1:8000/console/", wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    if page.get_by_role("button", name="Sign in to workspace").count():
        page.get_by_role("button", name="Sign in to workspace").click()
    page.get_by_role("button", name="Manage sources", exact=True).click()
    print(json.dumps(page.locator("body").inner_text()))
    Path(ROOT / "artifacts").mkdir(exist_ok=True)
    page.screenshot(path=str(ROOT / "artifacts" / "inspect.png"))
    browser.close()
