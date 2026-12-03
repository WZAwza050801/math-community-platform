"""Exercise mixed-topic withdrawal and account switching in Chromium."""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def main():
    base = os.environ["HR_BASE"]
    fixture = json.loads(os.environ["HR_FIXTURE"])
    out, run_id = Path(os.environ["HR_EVIDENCE"]), os.environ["HR_RUN"]
    topic, floor, attachment, version = (fixture[k] for k in ("topic", "floor", "attachment", "version"))
    images, results = {}, []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                                     headless=True)
        staff = browser.new_context()
        login_response = staff.request.post(base + "/api/v1/auth/login",
                                            data={"email": "s1@campus.example", "password": "fixture-password"})
        assert login_response.status == 200
        auth = {"Authorization": "Bearer " + login_response.json()["token"]}
        for width in (1100, 390):
            context = browser.new_context(viewport={"width": width, "height": 844}, locale="zh-CN")
            context.route("**/*", lambda route: route.continue_()
                          if urlsplit(route.request.url).hostname == "127.0.0.1" else route.abort())
            # Headless multi-tab visibility is not a physical device lifecycle.
            context.add_init_script("Object.defineProperty(document, 'hidden', {get: () => false})")
            page, other = context.new_page(), context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def login(tab, email):
                tab.goto(base + "/login", wait_until="load")
                tab.locator("input[name=email]").fill(email)
                tab.locator("input[name=password]").fill("fixture-password")
                tab.get_by_role("button", name="登录", exact=True).click()
                tab.wait_for_url("**/account")

            login(page, "qiao.bei@outside.example")
            assert page.goto(f"{base}/discussions/{topic}", wait_until="load").status == 200
            page.locator("[data-discussion-guard]").wait_for()
            opening = page.locator("#post-1")
            opening.locator(".formula-scroll .katex").first.wait_for()
            assert "合成中文推导" in opening.inner_text()
            assert opening.locator('img[src="/static/emoji/compass-cat-wave.png"]').is_visible()
            assert opening.get_by_role("link", name="查看附件：hp-synthetic-proof.tex").is_visible()
            assert page.locator(f"#post-{floor}").get_by_role("link", name=f"引用讨论 {topic} 第 1 楼").is_visible()

            page.evaluate("window.dispatchEvent(new Event('blur'))")
            assert not opening.is_visible()
            withdrawn = staff.request.post(f"{base}/api/v1/staff/discussions/{topic}/actions", headers=auth, data={
                "action": "withdraw_topic", "reason": "HR合成撤下", "expectedVersion": version,
                "intentId": f"hr-withdraw-{width}-001"})
            assert withdrawn.status == 200, withdrawn.text()
            version = withdrawn.json()["version"]
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.get_by_text("暂时无法核对讨论，旧内容已隐藏。").wait_for()
            assert not opening.is_visible()
            assert context.request.get(f"{base}/discussions/{topic}").status == 404
            assert context.request.get(f"{base}/api/v1/attachments/{attachment}/content").status == 404

            restored = staff.request.post(f"{base}/api/v1/staff/discussions/{topic}/actions", headers=auth, data={
                "action": "restore_topic", "reason": "HR合成恢复", "expectedVersion": version,
                "intentId": f"hr-restore-{width}-001"})
            assert restored.status == 200, restored.text()
            version = restored.json()["version"]
            assert page.goto(f"{base}/discussions/{topic}", wait_until="load").status == 200
            opening.wait_for(state="visible")
            assert context.request.get(f"{base}/api/v1/attachments/{attachment}/content").status == 200

            page.evaluate("window.dispatchEvent(new Event('blur'))")
            assert not opening.is_visible()
            login(other, "lin.an@campus.example")
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.get_by_text("当前账号已变化", exact=False).wait_for()
            assert not opening.is_visible()
            assert not page.locator(f"#post-{floor}").is_visible()
            images[width] = page.screenshot(full_page=True)
            assert page.reload(wait_until="load").status == 200
            page.locator("#post-1").wait_for(state="visible")
            assert "合成中文推导" in page.locator("#post-1").inner_text()
            assert not errors, errors
            results.append({"width": width, "withdrawn_open_page_hidden": True,
                            "withdrawn_page_and_attachment_404": True, "restore_readable": True,
                            "account_switch_hides_old_floors": True, "fresh_author_view": True,
                            "synthetic_focus_events": True, "page_errors": errors})
            context.close()
        browser_version = browser.version
        staff.close()
        browser.close()
    for width, image in images.items():
        with (out / f"mixed-guard-hr-{run_id}-{width}.png").open("xb") as file:
            file.write(image)
    print(json.dumps({"version": browser_version, "results": results}, ensure_ascii=False))


if __name__ == "__main__":
    main()
