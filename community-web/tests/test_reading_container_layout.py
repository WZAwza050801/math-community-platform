import re
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[1] / "site_app" / "templates"
DEDICATED_READING_LAYOUTS = {
    "editor-page",
    "correction-shell",
    "inventory-page",
}
READING_ARTICLE = re.compile(r'<article\b[^>]*\bclass="([^"]*\breading\b[^"]*)"', re.S)


def test_reading_article_templates_have_centered_layout_wrapper():
    missing = []
    for template in sorted(TEMPLATES.glob("*.html")):
        text = template.read_text(encoding="utf-8")
        for match in READING_ARTICLE.finditer(text):
            classes = set(match.group(1).split())
            if "wrap" in classes or classes & DEDICATED_READING_LAYOUTS:
                continue
            missing.append(template.name)
    assert missing == [], f"这些模板的 article.reading 缺少居中容器：{missing}"
