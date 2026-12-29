"""从 arXiv 收录数学预印本，生成可重复运行的每日选刊。"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import re
import sqlite3
import time as clock
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from site_app.db import connect, init_db, reindex
from site_app.read_api import NEWS_TIMEZONE, news_source_href
from site_app.writes import _bind_lead, _save_news

ATOM = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom",
        "os": "http://a9.com/-/spec/opensearch/1.1/"}
ARXIV_QUERY = "https://export.arxiv.org/api/query"
LOOKBACK_DAYS = 7
REVIEW_FEEDS = (
    ("What's new", "https://terrytao.wordpress.com/feed/", False),
    ("IHES", "https://www.ihes.fr/en/feed/", True),
    ("OpenAI", "https://openai.com/news/rss.xml", True),
)
MATH_TOPIC = re.compile(r"\b(?:math(?:s|ematics|ematical|ematicians?)?|theorems?|lean\s+(?:4|theorem prover))\b", re.I)
SUBJECTS = dict(
    AC="交换代数", AG="代数几何", AP="偏微分方程", AT="代数拓扑", CA="经典分析",
    CO="组合数学", CT="范畴论", CV="复分析", DG="微分几何", DS="动力系统",
    FA="泛函分析", GM="一般数学", GN="一般拓扑", GR="群论", GT="几何拓扑",
    HO="数学史与数学概览", IT="信息论", KT="K 理论与同调", LO="逻辑", MG="度量几何",
    MP="数学物理", NA="数值分析", NT="数论", OA="算子代数", OC="最优化与控制",
    PR="概率论", QA="量子代数", RA="环与代数", RT="表示论", SG="辛几何",
    SP="谱理论", ST="统计理论",
)


@dataclass(frozen=True)
class Paper:
    identifier: str
    title: str
    authors: tuple[str, ...]
    subject: str
    source_on: date

    @property
    def url(self) -> str:
        return f"https://arxiv.org/abs/{self.identifier}"

    def news_values(self, edition: date, stamp: str) -> tuple:
        subject = SUBJECTS[self.subject]
        authors = "、".join(self.authors[:6])
        if len(self.authors) > 6:
            authors += f"等 {len(self.authors)} 人"
        summary = f"{subject}预印本 · {authors}"
        body = (
            f"研究方向　{subject}（math.{self.subject}）\n"
            f"作者　{authors}\n"
            f"arXiv 编号　{self.identifier}\n"
            "这条记录由原始论文元数据生成。论文摘要、版本历史和全文见 arXiv 原页。"
        )
        identifier = f"arxiv-{self.identifier}"
        return (identifier, identifier, self.title, summary, body, self.url,
                self.source_on.isoformat(), edition.isoformat(), stamp)


def arxiv_identifier(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if parsed.hostname not in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
        return None
    match = re.fullmatch(r"/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?/?", parsed.path)
    return match.group(1) if match else None


def date_range(first: date, last: date):
    for offset in range((last - first).days + 1):
        yield first + timedelta(days=offset)


def parse_feed(raw: bytes, day: date) -> list[Paper]:
    root = ET.fromstring(raw)
    if root.tag != f"{{{ATOM['a']}}}feed" or root.find("os:totalResults", ATOM) is None:
        raise ValueError("arXiv did not return a result feed")
    papers = []
    entries = root.findall("a:entry", ATOM)
    if any(entry.findtext("a:title", "", ATOM) == "Error" for entry in entries):
        raise ValueError("arXiv returned an error entry")
    for entry in entries:
        url = entry.findtext("a:id", "", ATOM)
        identifier = arxiv_identifier(url)
        primary = entry.find("arxiv:primary_category", ATOM)
        category = primary.get("term", "") if primary is not None else ""
        subject = category.removeprefix("math.")
        if not identifier or not category.startswith("math.") or subject not in SUBJECTS:
            continue
        title = " ".join(entry.findtext("a:title", "", ATOM).split())
        authors = tuple(name.text.strip() for name in entry.findall("a:author/a:name", ATOM)
                        if name.text and name.text.strip())
        source_on = datetime.fromisoformat(entry.findtext("a:published", "", ATOM)).astimezone(NEWS_TIMEZONE).date()
        if title and authors and source_on == day:
            papers.append(Paper(identifier, title[:200], authors, subject, source_on))
    return papers


class Arxiv:
    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir
        cache_dir.mkdir(parents=True, exist_ok=True)
        self.next_request = 0.0

    def papers(self, day: date) -> list[Paper]:
        path = self.cache_dir / f"{day.isoformat()}.xml"
        now = datetime.now(NEWS_TIMEZONE)
        if path.is_file() and (now.date() - day > timedelta(days=3) or clock.time() - path.stat().st_mtime < 21600):
            return parse_feed(path.read_bytes(), day)
        start = datetime.combine(day, time.min, NEWS_TIMEZONE).astimezone(UTC)
        end = start + timedelta(days=1, minutes=-1)
        params = urlencode({
            "search_query": f"cat:math.* AND submittedDate:[{start:%Y%m%d%H%M} TO {end:%Y%m%d%H%M}]",
            "start": 0, "max_results": 80, "sortBy": "submittedDate", "sortOrder": "ascending",
        })
        request = Request(f"{ARXIV_QUERY}?{params}", headers={"User-Agent": "MathCommunityNews/1.0"})
        for attempt in range(3):
            clock.sleep(max(0, self.next_request - clock.monotonic()))
            self.next_request = clock.monotonic() + 3.1
            try:
                with urlopen(request, timeout=20) as response:
                    raw = response.read(2_000_000)
                break
            except OSError as exc:
                if attempt == 2 or (isinstance(exc, HTTPError) and exc.code not in {429, 500, 502, 503, 504}):
                    raise
                retry_after = exc.headers.get("Retry-After", "") if isinstance(exc, HTTPError) else ""
                delay = int(retry_after) if retry_after.isdecimal() else 3 * (attempt + 1)
                self.next_request = max(self.next_request, clock.monotonic() + delay)
        papers = parse_feed(raw, day)
        temp = path.with_suffix(f".{os.getpid()}.tmp")
        temp.write_bytes(raw)
        temp.replace(path)
        print(f"arXiv {day}: {len(papers)} mathematics entries", flush=True)
        return papers


def select_papers(pool: dict[date, list[Paper]], edition: date, seen: set[str], count: int):
    selected = 0
    counts: Counter[str] = Counter()
    for offset in range(LOOKBACK_DAYS + 1):
        by_subject: dict[str, deque[Paper]] = defaultdict(deque)
        for paper in pool.get(edition - timedelta(days=offset), ()):
            if paper.identifier not in seen:
                by_subject[paper.subject].append(paper)
        while by_subject and selected < count:
            subject = min(by_subject, key=lambda code: (counts[code], code))
            paper = by_subject[subject].popleft()
            if not by_subject[subject]:
                del by_subject[subject]
            if paper.identifier not in seen:
                counts[subject] += 1
                seen.add(paper.identifier)
                selected += 1
                yield paper
        if selected >= count:
            return


def fill_editions(path: Path, source: Arxiv, first: date, last: date, target: int) -> dict[str, int]:
    pool = {day: source.papers(day) for day in date_range(first - timedelta(days=LOOKBACK_DAYS), last)}
    added = 0
    short = 0
    with closing(connect(path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        seen = set()
        counts: Counter[str] = Counter()
        archive_dates = conn.execute(
            """
            SELECT source_url, state, source_name,
                   COALESCE(edition_on, source_published_on, date(published_at, '+8 hours')) AS archive_on
            FROM news WHERE source_url IS NOT NULL
            """
        )
        for row in archive_dates:
            identifier = arxiv_identifier(row["source_url"])
            if identifier:
                seen.add(identifier)
            if (row["source_name"] and row["state"] == "published" and row["archive_on"]
                    and news_source_href(row["source_url"])):
                counts[row["archive_on"]] += 1
        stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        inserted = set()
        for edition in date_range(first, last):
            key = edition.isoformat()
            needed = max(0, target - counts[key])
            selection = list(select_papers(pool, edition, seen, needed)) if needed else []
            conn.executemany(
                """
                INSERT INTO news (
                    id, slug, title, summary, body, source_name, source_url, source_published_on,
                    edition_on, byline, published_at, state, problem_uids
                ) VALUES (?, ?, ?, ?, ?, 'arXiv · 预印本', ?, ?, ?, 'arXiv 自动收录', ?, 'published', '[]')
                """,
                [paper.news_values(edition, stamp) for paper in selection],
            )
            inserted.update('arxiv-' + paper.identifier for paper in selection)
            added += len(selection)
            counts[key] += len(selection)
            short += counts[key] < target
            print(f"{key}: {counts[key]} public (+{len(selection)})", flush=True)
        if added:
            from site_app.news_threads import sync
            sync(conn, notify_ids=inserted)
            reindex(conn)
    return {"added": added, "daysBelowTarget": short}


def source_key(url: str) -> tuple[str | None, str]:
    parsed = urlsplit(url)
    return (parsed.hostname or "").removeprefix("www."), parsed.path.rstrip("/")


def read_review_feed(name: str, url: str, filter_math: bool, first: date, last: date):
    request = Request(url, headers={"User-Agent": "MathCommunityNews/1.0"})
    with urlopen(request, timeout=12) as response:
        root = ET.fromstring(response.read(2_000_000))
    channel = root.find("channel")
    if channel is None:
        raise ValueError("invalid RSS channel")
    host, _ = source_key(url)
    for entry in channel.findall("item")[:25]:
        title = " ".join(entry.findtext("title", "").split())
        source_url = entry.findtext("link", "").strip()
        if not title or not news_source_href(source_url) or source_key(source_url)[0] != host:
            continue
        description = re.sub(r"<[^>]*>", " ", entry.findtext("description", ""))
        if filter_math and not MATH_TOPIC.search(f"{title} {description}"):
            continue
        try:
            source_on = parsedate_to_datetime(entry.findtext("pubDate", "")).astimezone(NEWS_TIMEZONE).date()
        except (ValueError, TypeError):
            continue
        if first <= source_on <= last:
            yield {
                "title": title[:200],
                "summary": f"{name} 官方订阅来稿。",
                "body": "请核对原文、补写中文摘要与背景后发布。",
                "sourceName": name,
                "sourceUrl": source_url,
                "sourcePublishedOn": source_on.isoformat(),
            }


def collect_review_leads(path: Path, first: date, last: date) -> dict[str, int]:
    drafts = []
    failed = 0
    for name, url, filter_math in REVIEW_FEEDS:
        try:
            drafts.extend(read_review_feed(name, url, filter_math, first, last))
        except (OSError, ET.ParseError, ValueError) as exc:
            failed += 1
            print(f"RSS {name}: {exc}", flush=True)
    added = 0
    with closing(connect(path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        seen = {source_key(row[0]) for row in conn.execute("SELECT source_url FROM news WHERE source_url IS NOT NULL")
                if news_source_href(row[0])}
        for draft in drafts:
            key = source_key(draft["sourceUrl"])
            if key in seen:
                continue
            saved = _save_news(conn, {"nickname": "官方订阅线索"}, draft, None)
            _bind_lead(conn, draft, saved["newsId"], "feed")
            seen.add(key)
            added += 1
    return {"draftsAdded": added, "feedsUnavailable": failed}


def watch(path: Path, source: Arxiv, target: int):
    while True:
        now = datetime.now(NEWS_TIMEZONE)
        today = now.date()
        try:
            result = fill_editions(path, source, today, today, target)
            leads = collect_review_leads(path, today - timedelta(days=LOOKBACK_DAYS), today)
            print(json.dumps({**result, **leads}), flush=True)
            if not result["daysBelowTarget"] and not leads["feedsUnavailable"]:
                next_run = datetime.combine(today + timedelta(days=1), time(8), NEWS_TIMEZONE)
                print(f"Next run: {next_run.isoformat()}", flush=True)
                clock.sleep(max(0, (next_run - datetime.now(NEWS_TIMEZONE)).total_seconds()))
                continue
        except (OSError, ValueError, ET.ParseError, sqlite3.Error) as exc:
            print(f"News update failed: {exc}", flush=True)
        clock.sleep(1800)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--target", type=int, default=20)
    parser.add_argument("--review-feeds", action="store_true")
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    today = datetime.now(NEWS_TIMEZONE).date()
    first, last = args.start or today, args.end or today
    if not (1 <= args.target <= 40 and first <= last <= today):
        parser.error("dates must be ordered and no later than today; target must be 1–40")
    if args.watch and (args.start or args.end):
        parser.error("--watch runs the current edition and does not accept a date range")
    init_db(args.db)
    source = Arxiv(args.cache)
    if args.watch:
        watch(args.db, source, args.target)
    else:
        result = fill_editions(args.db, source, first, last, args.target)
        if args.review_feeds:
            result.update(collect_review_leads(args.db, first, last))
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
