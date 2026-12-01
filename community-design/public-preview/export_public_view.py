"""导出公开测试视图 JSONL —— 遵循导师批复的公开层口径。

公开层 = 改写陈述(self_contained) + 元数据 + 溯源链接
排除：original_quote / quote_location / 内部质量字段 / 未验证状态判定

默认只放 real_open（可 --all 放开到全部 label，用于内部对比）。
每个 canonical 问题取一条代表改写陈述，避免同一问题重复展示。

用法：
    python export_public_view.py [db_path] [--all] [--out path]
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).parent
DEFAULT_DB = HERE.parent.parent / "open_problem_db" / "external_ingest" / "frontier_math_20261124" / "archive_preview_20261124.sqlite3"

# 状态展示文案（导师批复 2026-09-29：公开页必须写清"论文发表时的状态"）
STATUS_DISPLAY = {
    "open_at_paper_time": "论文发表时表述为未解决；当前状态未经验证",
    "background_open": "论文中作为已知未解决问题引用；当前状态未经验证",
    "solved_in_paper": "该命题在该论文中已被解决",
}


def label_ok(label, include_all):
    return include_all or label == "real_open"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db", nargs="?", default=str(DEFAULT_DB))
    ap.add_argument("--all", action="store_true", help="放开到全部 label（仅内部对比用）")
    ap.add_argument("--out", default=str(HERE / "public_view.jsonl"))
    args = ap.parse_args()

    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row

    # 每个 canonical 取一条代表改写陈述：优先 real_open、优先长陈述、确定排序
    rows = con.execute("""
        SELECT
            p.canonical_uid        AS uid,
            p.self_contained       AS statement,
            p.label                AS paper_label,
            p.paper_time_status    AS paper_time_status,
            p.journal              AS journal,
            p.pub_year             AS pub_year,
            p.arxiv_id             AS arxiv_id,
            cp.status              AS canonical_status,
            cp.msc_primary         AS msc_primary,
            cp.msc_secondary       AS msc_secondary,
            cp.origin_year         AS origin_year,
            cp.n_cards             AS n_cards,
            cp.n_distinct_papers   AS n_papers,
            cp.vitality_score      AS vitality
        FROM problems p
        JOIN canonical_problem cp ON cp.canonical_uid = p.canonical_uid
        WHERE cp.merged_into IS NULL
          AND length(p.self_contained) >= 100
          AND (p.flag_for_human IS NULL OR p.flag_for_human = '')
        ORDER BY p.canonical_uid,
                 CASE p.label WHEN 'real_open' THEN 0 ELSE 1 END,
                 length(p.self_contained) DESC
    """).fetchall()

    seen = set()
    out = []
    for r in rows:
        uid = r["uid"]
        if uid in seen or not label_ok(r["paper_label"], args.all):
            continue
        seen.add(uid)
        pts = r["paper_time_status"] or ""
        # 内部未验证的 current_status 不作为公开判定；只展示论文时点状态文案
        rec = {
            "uid": uid,
            "statement": r["statement"].strip(),
            "paper_label": r["paper_label"],
            "status_display": STATUS_DISPLAY.get(pts, "论文时点状态：" + pts if pts else "论文时点状态未记录"),
            "journal": (r["journal"] or "").upper(),
            "pub_year": r["pub_year"],
            "source_url": ("https://arxiv.org/abs/" + r["arxiv_id"]) if r["arxiv_id"] else None,
            "msc_primary": r["msc_primary"],
            "msc_secondary": json.loads(r["msc_secondary"]) if r["msc_secondary"] else [],
            "origin_year": r["origin_year"],
            "n_cards": r["n_cards"],
            "n_papers": r["n_papers"],
            "vitality": r["vitality"],
        }
        out.append(rec)

    with open(args.out, "w", encoding="utf-8") as f:
        for rec in out:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"[export] label={'(all)' if args.all else 'real_open'}  导出 {len(out)} 个规范问题")
    print(f"[export] 输出: {args.out}")
    print(f"[export] 红线字段(original_quote/内部质量/未验证状态)已排除")


if __name__ == "__main__":
    main()
