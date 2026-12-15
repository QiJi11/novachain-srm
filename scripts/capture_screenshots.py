"""Capture real enterprise SRM UI screenshots via headless Edge Playwright."""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


OUT_DIR = Path(__file__).resolve().parents[1] / "docs" / "screenshots"


def capture(base_url: str) -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
        try:
            page.goto(base_url, wait_until="networkidle")
            page.wait_for_selector("text=待我审批的供应商报价单", timeout=10000)
            p1 = OUT_DIR / "01-srm-workbench.png"
            page.screenshot(path=str(p1), full_page=False)
            saved.append(p1)

            # Click first 审批核价 button to open Quote Detail view
            page.locator("button:has-text('审批核价')").first.click()
            page.wait_for_selector("text=物料核价明细", timeout=10000)
            page.locator("button:has-text('执行轨迹与防重校验')").click()
            page.wait_for_selector("text=SHA-256 载荷防篡改摘要", timeout=10000)
            p2 = OUT_DIR / "02-quote-audit-detail.png"
            page.screenshot(path=str(p2), full_page=True)
            saved.append(p2)

            # Navigate to Eval & Observability tab
            page.locator("button:has-text('质检评测与日志')").click()
            page.wait_for_selector("text=20 条基准评测集消融对照", timeout=10000)
            page.wait_for_selector("text=Hybrid RRF + Compressed", timeout=10000)
            p3 = OUT_DIR / "03-eval-observability.png"
            page.screenshot(path=str(p3), full_page=False)
            saved.append(p3)
        finally:
            browser.close()
    return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8010/")
    args = parser.parse_args()
    for path in capture(args.base_url):
        print(f"SCREENSHOT_SAVED: {path}")
