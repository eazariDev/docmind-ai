#!/usr/bin/env python3
"""Capture real UI screenshots with Playwright (optional dev tool).

    pip install playwright && playwright install --only-shell chromium
    make dev                                   # terminal 1
    python scripts/screenshot.py               # terminal 2

Writes docs/screenshots/{landing,admin,widget}.png from the running app —
actual rendered pages, never mock-ups.
"""
import sys
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"


def main() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("Playwright not installed: pip install playwright && "
                 "playwright install --only-shell chromium")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(BASE + "/")
        page.click("[data-question='What is your returns and refund policy?']")
        page.wait_for_selector(".feedback", timeout=10_000)
        page.screenshot(path=str(OUT / "landing.png"), full_page=True)
        page.goto(BASE + "/admin")
        page.wait_for_selector("#st-chats:not(:empty)", timeout=10_000)
        page.wait_for_timeout(600)
        page.screenshot(path=str(OUT / "admin.png"), full_page=True)
        page.set_viewport_size({"width": 420, "height": 760})
        page.goto(BASE + "/widget")
        page.screenshot(path=str(OUT / "widget.png"))
        browser.close()
    print(f"Screenshots written to {OUT}")


if __name__ == "__main__":
    main()
