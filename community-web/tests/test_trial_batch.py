"""S01: reproduce an approved input batch without accepting stale editions."""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from scripts.check_trial_batch import check_batch, main as check_main
from site_app.trial_editions import content_digest

RELEASE_FIELDS = ["规范题号", "代表来源卡", "内测发布版本", "内测正文SHA256", "绑定来源SHA256"]


def _sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def make_inputs(root: Path, count=3):
    (root / "archive").mkdir(exist_ok=True)
    archive = root / "archive" / "archive.sqlite"
    release = root / "release.csv"
    candidate = root / "candidate.json"
    eligibility = root / "eligibility.json"
    with closing(sqlite3.connect(archive)) as db:
        db.execute("""CREATE TABLE questions(
            uid TEXT, original_card TEXT, source_statement TEXT, source_sha256 TEXT,
            release_version INTEGER, release_title TEXT, release_body TEXT, release_sha256 TEXT)""")
        release_rows = []
        candidate_items = []
        eligibility_items = []
        for number in range(1, count + 1):
            uid = f"syn-{number:06d}"
            card = f"card-{number:06d}"
            statement = f"Synthetic source {number}"
            title = f"Synthetic title {number}"
            body = f"Synthetic release {number}\n第二行"
            version = 2
            release_sha = content_digest(title, body)
            source_sha = _sha(statement)
            row = (uid, card, statement, source_sha, version, title, body, release_sha)
            db.execute("INSERT INTO questions VALUES (?,?,?,?,?,?,?,?)", row)
            release_rows.append([uid, card, version, release_sha, source_sha])
            candidate_items.append({
                "uid": uid,
                "original_card": card,
                "source_statement": statement,
                "source_sha256": source_sha,
                "release_version": version,
                "release_title": title,
                "release_body": body,
                "release_sha256": release_sha,
            })
            eligibility_items.append({
                "uid": uid,
                "decision": "allow",
                "evidence": "synthetic-approved-scope",
            })
        db.commit()
    with release.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(RELEASE_FIELDS)
        writer.writerows(release_rows)
    _write_json(candidate, {
        "schema": "mathesis-trial-candidate-v1",
        "batch_id": "synthetic-batch-v1",
        "items": candidate_items,
    })
    _write_json(eligibility, {
        "schema": "mathesis-trial-eligibility-v1",
        "batch_id": "synthetic-batch-v1",
        "items": eligibility_items,
    })
    return archive, release, candidate, eligibility


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    _write_json(path, value)


def input_hashes(paths):
    return [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths]


def mismatch_codes(report):
    return {item["code"] for item in report["mismatches"]}


def assert_cli_rejected(inputs, tmp_path, name):
    report_path = tmp_path / "cli-rejections" / f"{name}.json"
    status = check_main([
        "--archive", str(inputs[0]), "--release-index", str(inputs[1]),
        "--candidate", str(inputs[2]), "--eligibility", str(inputs[3]),
        "--report", str(report_path),
    ])
    assert status == 1
    assert read_json(report_path)["result"] == "rejected"


def test_three_synthetic_questions_pass_and_inputs_are_unchanged(tmp_path):
    inputs = make_inputs(tmp_path)
    before = input_hashes(inputs)
    report = check_batch(*inputs)
    assert report["result"] == "passed"
    assert (report["expected"], report["matched"], report["blocked"]) == (3, 3, 0)
    assert report["mismatches"] == [] and report["input_unchanged"] is True
    assert input_hashes(inputs) == before


def test_same_source_with_an_older_release_is_rejected(tmp_path):
    inputs = make_inputs(tmp_path)
    document = read_json(inputs[2])
    old = document["items"][0]
    old["source_sha256"] = _sha(old["source_statement"])
    old["release_version"] = 1
    old["release_body"] = "Synthetic old release 1"
    old["release_sha256"] = content_digest(old["release_title"], old["release_body"])
    write_json(inputs[2], document)
    report = check_batch(*inputs)
    assert report["result"] == "rejected"
    assert "version_drift" in mismatch_codes(report)
    assert "digest_error" in mismatch_codes(report)
    assert (report["expected"], report["matched"], report["blocked"]) == (3, 2, 1)
    assert all(set(item) == {"uid", "code", "where"} for item in report["mismatches"])
    assert "Synthetic old release" not in json.dumps(report, ensure_ascii=False)
    assert_cli_rejected(inputs, tmp_path, "older-release")


@pytest.mark.parametrize("field", [
    "release_title", "release_body", "release_newline", "release_version",
    "source_statement", "source_sha256", "original_card",
])
def test_each_content_source_and_version_drift_is_rejected(tmp_path, field):
    inputs = make_inputs(tmp_path)
    document = read_json(inputs[2])
    item = document["items"][0]
    if field == "release_version":
        item[field] = 3
    elif field == "source_sha256":
        item[field] = "0" * 64
    elif field == "release_newline":
        item["release_body"] += "\n"
    else:
        item[field] += "\nchanged"
    write_json(inputs[2], document)
    report = check_batch(*inputs)
    assert report["result"] == "rejected"
    if field in {"original_card", "source_statement", "source_sha256"}:
        assert "source_drift" in mismatch_codes(report)
    elif field == "release_version":
        assert "version_drift" in mismatch_codes(report)
    else:
        assert "digest_error" in mismatch_codes(report)
    assert_cli_rejected(inputs, tmp_path, field)


@pytest.mark.parametrize("mutation,code", [
    ("missing", "missing"),
    ("extra", "extra"),
    ("duplicate", "duplicate"),
    ("restricted", "restricted"),
])
def test_scope_and_duplicate_failures_are_distinct(tmp_path, mutation, code):
    inputs = make_inputs(tmp_path)
    if mutation == "restricted":
        document = read_json(inputs[3])
        document["items"][1]["decision"] = "restrict"
        write_json(inputs[3], document)
    else:
        document = read_json(inputs[2])
        if mutation == "missing":
            document["items"].pop()
        elif mutation == "extra":
            item = copy.deepcopy(document["items"][0])
            item["uid"] = "syn-999999"
            document["items"].append(item)
        else:
            document["items"].append(copy.deepcopy(document["items"][0]))
        write_json(inputs[2], document)
    report = check_batch(*inputs)
    assert report["result"] == "rejected"
    assert code in mismatch_codes(report)
    assert_cli_rejected(inputs, tmp_path, mutation)


def test_pending_or_incomplete_eligibility_blocks_the_batch(tmp_path):
    inputs = make_inputs(tmp_path)
    document = read_json(inputs[3])
    document["items"][0]["decision"] = "pending"
    document["items"].pop()
    write_json(inputs[3], document)
    report = check_batch(*inputs)
    assert report["result"] == "rejected"
    assert {"pending", "missing"}.issubset(mismatch_codes(report))
    assert report["matched"] == 1 and report["blocked"] == 2
    assert_cli_rejected(inputs, tmp_path, "pending-and-missing-eligibility")


def test_multiple_sources_remain_one_question_without_duplicate_uid_rows(tmp_path):
    inputs = make_inputs(tmp_path)
    document = read_json(inputs[2])
    document["items"][0]["related_sources"] = [
        {"original_card": "card-other-a", "source_sha256": _sha("Other source A")},
        {"original_card": "card-other-b", "source_sha256": _sha("Other source B")},
    ]
    write_json(inputs[2], document)
    report = check_batch(*inputs)
    assert report["result"] == "passed"
    assert (report["expected"], report["matched"]) == (3, 3)


def test_two_hundred_synthetic_questions_pass(tmp_path):
    inputs = make_inputs(tmp_path, 200)
    report = check_batch(*inputs)
    assert report["result"] == "passed"
    assert (report["expected"], report["matched"], report["blocked"]) == (200, 200, 0)


def test_release_index_may_be_a_superset_but_its_selected_rows_must_match(tmp_path):
    inputs = make_inputs(tmp_path)
    with inputs[1].open("a", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerow(["syn-999999", "other-card", 1, "0" * 64, "1" * 64])
    report = check_batch(*inputs)
    assert report["result"] == "passed"
    with inputs[1].open("a", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerow(["syn-000001", "card-000001", 1, "0" * 64, "1" * 64])
    report = check_batch(*inputs)
    assert report["result"] == "rejected"
    assert mismatch_codes(report) == {"duplicate"}


def test_cli_returns_nonzero_writes_only_a_sanitized_report_and_preserves_inputs(tmp_path):
    inputs = make_inputs(tmp_path)
    before = input_hashes(inputs)
    document = read_json(inputs[2])
    document["items"][0]["release_body"] += "\nold newline"
    write_json(inputs[2], document)
    before = input_hashes(inputs)
    report_path = tmp_path / "isolated-output" / "report.json"
    root = Path(__file__).resolve().parent.parent
    result = subprocess.run([
        sys.executable, "-B", "-m", "scripts.check_trial_batch",
        "--archive", str(inputs[0]), "--release-index", str(inputs[1]),
        "--candidate", str(inputs[2]), "--eligibility", str(inputs[3]),
        "--report", str(report_path),
    ], cwd=root, capture_output=True, text=True, encoding="utf-8", check=False)
    assert result.returncode == 1, result.stderr
    cli_report = json.loads(result.stdout)
    saved_report = read_json(report_path)
    assert cli_report == saved_report
    assert saved_report["result"] == "rejected"
    assert "digest_error" in mismatch_codes(saved_report)
    assert "old newline" not in report_path.read_text(encoding="utf-8")
    assert input_hashes(inputs) == before
    assert [path.name for path in report_path.parent.iterdir()] == ["report.json"]


def test_cli_never_overwrites_an_existing_report(tmp_path):
    inputs = make_inputs(tmp_path)
    report_path = tmp_path / "out" / "report.json"
    report_path.parent.mkdir()
    report_path.write_text("keep", encoding="utf-8")
    root = Path(__file__).resolve().parent.parent
    result = subprocess.run([
        sys.executable, "-B", "-m", "scripts.check_trial_batch",
        "--archive", str(inputs[0]), "--release-index", str(inputs[1]),
        "--candidate", str(inputs[2]), "--eligibility", str(inputs[3]),
        "--report", str(report_path),
    ], cwd=root, capture_output=True, text=True, encoding="utf-8", check=False)
    assert result.returncode == 2
    assert report_path.read_text(encoding="utf-8") == "keep"
