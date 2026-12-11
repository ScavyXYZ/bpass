"""Real browser critical flows; uses locally installed Chrome/Edge or PLAYWRIGHT_CHROMIUM."""

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def executable() -> str | None:
    if os.getenv("PLAYWRIGHT_CHROMIUM"):
        return os.environ["PLAYWRIGHT_CHROMIUM"]
    candidates = list((Path.home() / ".cache" / "puppeteer" / "chrome").glob("*/chrome-win64/chrome.exe"))
    candidates += list(
        (
            Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Microsoft/Edge/Application"
        ).glob("*/msedge.exe")
    )
    return str(candidates[0]) if candidates else None


def run(url: str) -> None:
    if httpx.get(url + "/health").json().get("mode") != "demo":
        raise SystemExit("Browser scenarios may only run against a demo workspace")
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    errors: list[str] = []
    results: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=executable(), headless=True, args=["--no-sandbox"], downloads_path=str(artifacts)
        )
        context = browser.new_context(viewport={"width": 1600, "height": 1000}, reduced_motion="reduce")
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + "/console/", wait_until="domcontentloaded")
        page.get_by_role("button", name="Sign in to workspace").click()
        expect(page.get_by_role("heading", name="Live cameras", exact=True)).to_be_visible()
        expect(page.locator(".camera")).to_have_count(4)
        expect(page.locator("#connection-text")).to_have_text("Local system connected")
        page.wait_for_function("[...document.querySelectorAll('.camera img')].every(img=>img.naturalWidth>0)")
        results.append("Four independent JPEG preview streams decoded")
        page.screenshot(path=str(artifacts / "live-cameras-desktop.png"), full_page=True)
        page.get_by_role("button", name="Add camera", exact=True).click()
        page.get_by_label("Camera name", exact=True).fill("Browser test source " + uuid4().hex[:6])
        page.get_by_label("Access point", exact=True).select_option("door-1")
        page.get_by_role("button", name="Add camera", exact=True).last.click()
        expect(page.locator("dialog")).not_to_be_visible()
        results.append("Dynamic camera created through UI")
        page.get_by_role("button", name="Manage sources", exact=True).click()
        row = page.locator("dialog tr").filter(has_text="Browser test source").last
        row.get_by_role("button", name="Stop", exact=True).click()
        expect(page.locator("dialog tr").filter(has_text="Browser test source").last).to_contain_text(
            "Disabled"
        )
        page.locator("dialog tr").filter(has_text="Browser test source").last.get_by_role(
            "button", name="Start", exact=True
        ).click()
        page.locator("dialog tr").filter(has_text="Browser test source").last.get_by_role(
            "button", name="Delete", exact=True
        ).click()
        page.get_by_role("button", name="Confirm", exact=True).click()
        expect(page.locator("dialog")).not_to_be_visible()
        results.append("Camera stop/start/delete work independently")
        page.get_by_role("button", name="Users", exact=True).click()
        page.get_by_role("button", name="Add user", exact=True).click()
        name = "Browser User " + uuid4().hex[:6]
        identifier = "browser-" + uuid4().hex[:8]
        page.get_by_label("Full name", exact=True).fill(name)
        page.get_by_label("Identifier / card reference", exact=True).fill(identifier)
        page.get_by_role("button", name="Create profile", exact=True).click()
        expect(page.locator("#user-table")).to_contain_text(name)
        row = page.locator("#user-table tr").filter(has_text=name)
        row.get_by_role("button", name="Enroll", exact=True).click()
        page.get_by_role("button", name="Continue", exact=True).click()
        page.locator('input[name="consent"]').check()
        page.get_by_role("button", name="Accept and select camera", exact=True).click()
        page.get_by_label("Online camera", exact=True).select_option("cam-01")
        page.get_by_role("button", name="Start capture", exact=True).click()
        expect(page.get_by_role("heading", name="Enrollment result", exact=True)).to_be_visible(
            timeout=10_000
        )
        expect(page.locator("dialog")).to_contain_text("Enrollment complete")
        page.get_by_role("button", name="Done", exact=True).click()
        results.append("Create profile and complete consent/enrollment wizard")
        page.get_by_role("button", name="Permissions", exact=True).click()
        page.get_by_role("button", name="Grant access", exact=True).click()
        page.get_by_label("User (leave empty for group grant)", exact=True).select_option(label=name)
        page.get_by_label("Access point", exact=True).select_option("door-1")
        page.get_by_role("button", name="Grant access", exact=True).last.click()
        expect(page.locator("#permissions-table")).to_contain_text(name)
        page.get_by_role("button", name="Live Cameras", exact=True).click()
        page.get_by_role("button", name="Start verification", exact=True).click()
        page.get_by_label("Claimed user identifier", exact=True).select_option(label=f"{name} · {identifier}")
        page.get_by_label("Camera / access point", exact=True).select_option("cam-01")
        page.get_by_role("button", name="Verify identity", exact=True).click()
        expect(page.locator("#session-progress")).to_contain_text("Access granted", timeout=10_000)
        expect(page.locator("#session-progress")).to_contain_text("Cosine", timeout=10_000)
        page.get_by_role("button", name="Close", exact=True).click()
        results.append("Grant permission and complete face verification simulation")
        page.get_by_role("button", name="Users", exact=True).click()
        page.locator("#user-table tr").filter(has_text=name).get_by_role(
            "button", name="Revoke consent", exact=True
        ).click()
        page.get_by_role("button", name="Confirm", exact=True).click()
        expect(page.locator("#user-table tr").filter(has_text=name)).to_contain_text("Not granted")
        page.locator("#user-table tr").filter(has_text=name).get_by_role(
            "button", name="Delete", exact=True
        ).click()
        page.get_by_role("button", name="Confirm", exact=True).click()
        expect(page.locator("#user-table")).not_to_contain_text(name)
        results.append("Revoke consent and delete personal data")
        for label in [
            "Overview",
            "Access Points",
            "Enrollment",
            "Permissions",
            "Events",
            "Analytics",
            "Hardware",
            "System Monitor",
            "Settings",
        ]:
            page.get_by_role("button", name=label, exact=True).first.click()
            expect(page.locator(".page-head h1")).to_be_visible()
        page.get_by_label("Retention days", exact=True).fill("14")
        page.get_by_role("button", name="Save retention policy", exact=True).click()
        expect(page.locator("#toast")).to_contain_text("Retention policy saved")
        results.append("All navigation pages and settings persist through API")
        page.get_by_role("button", name="Live Cameras", exact=True).click()
        page.get_by_role("button", name="Toggle color theme").click()
        page.screenshot(path=str(artifacts / "live-cameras-light.png"), full_page=True)
        page.get_by_role("button", name="Toggle color theme").click()
        page.set_viewport_size({"width": 375, "height": 812})
        page.screenshot(path=str(artifacts / "live-cameras-mobile.png"), full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
            "Mobile horizontal overflow"
        )
        results.append("Light theme and 375px responsive layout without horizontal overflow")
        assert not errors, errors
        (artifacts / "browser-results.json").write_text(
            json.dumps(dict(passed=results, javascript_errors=errors), indent=2), encoding="utf-8"
        )
        print(json.dumps(dict(passed=results, javascript_errors=errors), indent=2))
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    run(parser.parse_args().url)
