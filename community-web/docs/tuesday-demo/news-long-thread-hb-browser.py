"""Browser checks against the HB synthetic loopback service."""
import json
import os
from pathlib import Path
import sqlite3

from playwright.sync_api import sync_playwright


def run():
    base = os.environ["HB_BASE"]
    db_path = Path(os.environ["HB_DB"])
    floors = int(os.environ["HB_FLOORS"])
    evidence = Path(os.environ["HB_EVIDENCE"])
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe", headless=True)
        for javascript in (False, True):
            for width in (1100, 390):
                context = browser.new_context(viewport={"width": width, "height": 844}, java_script_enabled=javascript)
                page = context.new_page()
                response = page.goto(base + "/news/news-demo-01", wait_until="load")
                assert response.status == 200
                link = page.get_by_role("link", name="进入讨论第 70 楼")
                href = link.get_attribute("href")
                assert href == "/discussions/102#post-70", href
                link.click()
                page.wait_for_load_state("load")
                page.wait_for_timeout(500)
                info = page.evaluate("""() => ({
                    url: location.pathname + location.search + location.hash,
                    count: document.querySelectorAll('.floor').length,
                    top: document.querySelector('#post-70')?.getBoundingClientRect().top,
                    exposed: /撤回的合成正文不可公开|合成待审正文不可公开|合成的受限正文/.test(document.body.innerText)
                })""")
                assert info["url"] == "/discussions/102#post-70", info
                assert info["count"] == floors - 2 and not info["exposed"], info
                assert info["top"] is not None and -2 <= info["top"] < 844, info
                if floors == 1000 and width == 390 and not javascript:
                    page.screenshot(path=str(evidence / "news-long-thread-hb-1000-390.png"))
                page.goto(base + "/discussions/102?postNumber=70#post-70", wait_until="load")
                window_count = page.locator(".floor").count()
                assert window_count == 20, window_count
                results.append({"javascript": javascript, "width": width, "news_link": href,
                                "legacy": info, "window_count": window_count})
                context.close()

        with sqlite3.connect(db_path) as db:
            changed = db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=70").rowcount
            assert changed == 1
        for javascript in (False, True):
            for width in (1100, 390):
                context = browser.new_context(viewport={"width": width, "height": 844}, java_script_enabled=javascript)
                page = context.new_page()
                page.goto(base + "/news/news-demo-01", wait_until="load")
                assert page.get_by_role("link", name="进入讨论第 70 楼").count() == 0
                payload = page.request.get(base + "/api/v1/news/news-demo-01").json()
                assert payload["discussion"] is None, payload
                page.goto(base + "/discussions/102#post-70", wait_until="load")
                assert "合成长帖第 70 楼。" not in page.locator("body").inner_text()
                assert page.locator("#post-70").count() == 0
                response = page.request.get(base + "/api/v1/discussions/102?postNumber=70")
                payload = response.json()
                assert payload["targetState"] == "withdrawn", payload.get("targetState")
                assert "合成长帖第 70 楼。" not in json.dumps(payload, ensure_ascii=False)
                results.append({"javascript": javascript, "width": width, "withdrawn": "pass"})
                context.close()
        version = browser.version
        browser.close()
    print(json.dumps({"floors": floors, "browser": version, "results": results}, ensure_ascii=False))


if __name__ == "__main__":
    run()
