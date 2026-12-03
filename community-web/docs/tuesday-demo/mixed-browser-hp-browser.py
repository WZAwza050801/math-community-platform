"""Read and moderate a synthetic mixed-content topic in real Chromium."""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def run():
    base = os.environ["HP_BASE"]
    fixture = json.loads(os.environ["HP_FIXTURE"])
    evidence = Path(os.environ["HP_EVIDENCE"])
    run_id = os.environ["HP_RUN"]
    topic, floor, attachment, version = (fixture[k] for k in ("topic", "floor", "attachment", "version"))
    shots, results = {}, []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                                     headless=True)
        staff = browser.new_context()
        login = staff.request.post(base + "/api/v1/auth/login",
                                   data={"email": "s1@campus.example", "password": "fixture-password"})
        assert login.status == 200
        auth = {"Authorization": "Bearer " + login.json()["token"]}
        for width in (1100, 390):
            context = browser.new_context(viewport={"width": width, "height": 844}, locale="zh-CN",
                                          accept_downloads=True)
            context.route("**/*", lambda route: route.continue_()
                          if urlsplit(route.request.url).hostname == "127.0.0.1" else route.abort())
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base + "/login", wait_until="load")
            page.locator("input[name=email]").fill("qiao.bei@outside.example")
            page.locator("input[name=password]").fill("fixture-password")
            page.get_by_role("button", name="登录", exact=True).click()
            page.wait_for_url("**/account")
            response = page.goto(f"{base}/discussions/{topic}?postNumber={floor}#post-{floor}", wait_until="load")
            assert response.status == 200
            opening = page.locator("#post-1")
            assert "合成中文推导" in opening.inner_text()
            opening.locator(".formula-scroll .katex").first.wait_for()
            assert opening.locator(".formula-error").count() == 0
            source = opening.locator(".formula-src").first
            assert source.text_content() == "x^2+y^2=z^2"
            opening.get_by_role("button", name="查看源码").first.click()
            assert source.is_visible()
            emoji = opening.locator('img[src="/static/emoji/compass-cat-wave.png"]')
            emoji.wait_for()
            assert emoji.evaluate("(el) => el.complete && el.naturalWidth > 0")
            assert emoji.get_attribute("alt")
            link = opening.get_by_role("link", name="查看附件：hp-synthetic-proof.tex")
            with page.expect_download() as captured:
                link.click()
            download = captured.value
            assert download.suggested_filename == "hp-synthetic-proof.tex"
            assert Path(download.path()).read_bytes() == b"synthetic proof: x^2+y^2=z^2\n"
            quote = page.locator(f"#post-{floor}").get_by_role("link", name=f"引用讨论 {topic} 第 1 楼")
            quote.click()
            page.wait_for_url(f"**/discussions/{topic}?postNumber=1#post-1")
            assert page.locator("#post-1").is_visible()
            dims = page.evaluate("({client: document.documentElement.clientWidth, scroll: document.documentElement.scrollWidth})")
            assert dims["scroll"] <= dims["client"], dims
            shots[width] = page.screenshot(full_page=True)
            withdrawn = staff.request.post(f"{base}/api/v1/staff/discussions/{topic}/actions", headers=auth, data={
                "action": "withdraw_topic", "reason": "HP合成撤下", "expectedVersion": version,
                "intentId": f"hp-withdraw-{width}-001"})
            assert withdrawn.status == 200, withdrawn.text()
            version = withdrawn.json()["version"]
            assert page.goto(f"{base}/discussions/{topic}", wait_until="load").status == 404
            assert context.request.get(f"{base}/api/v1/attachments/{attachment}/content").status == 404
            restored = staff.request.post(f"{base}/api/v1/staff/discussions/{topic}/actions", headers=auth, data={
                "action": "restore_topic", "reason": "HP合成恢复", "expectedVersion": version,
                "intentId": f"hp-restore-{width}-001"})
            assert restored.status == 200, restored.text()
            version = restored.json()["version"]
            assert page.goto(f"{base}/discussions/{topic}", wait_until="load").status == 200
            assert context.request.get(f"{base}/api/v1/attachments/{attachment}/content").body() == b"synthetic proof: x^2+y^2=z^2\n"
            assert not errors, errors
            results.append({"width": width, "formula_rendered_and_source_visible": True,
                            "emoji_loaded_with_alt": True, "tex_download_matches": True,
                            "quote_to_original": True, "withdrawal_and_restore": True,
                            "no_horizontal_overflow": True, "page_errors": errors})
            context.close()
        version_browser = browser.version
        staff.close()
        browser.close()
    for width, image in shots.items():
        with (evidence / f"mixed-browser-hp-{run_id}-{width}.png").open("xb") as out:
            out.write(image)
    print(json.dumps({"version": version_browser, "results": results}, ensure_ascii=False))


if __name__ == "__main__":
    run()
