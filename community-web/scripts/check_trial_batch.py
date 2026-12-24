"""Reject incomplete, restricted, stale, or drifted isolated-trial batch inputs.

Run from community-web with Python 3.12:
    python -B -m scripts.check_trial_batch --archive ARCHIVE.sqlite \
        --release-index RELEASE.csv --candidate CANDIDATE.json \
        --eligibility ELIGIBILITY.json --report OUTPUT/report.json

The four inputs are never modified. A report is created only with exclusive-create
semantics and contains identifiers and digests, not problem titles or statements.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from site_app.trial_editions import content_digest

REPORT_SCHEMA = "mathesis-trial-batch-report-v1"
CANDIDATE_SCHEMA = "mathesis-trial-candidate-v1"
ELIGIBILITY_SCHEMA = "mathesis-trial-eligibility-v1"
BATCH_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
UID = re.compile(r"[a-z0-9][a-z0-9-]{0,127}")
SHA256 = re.compile(r"[0-9a-f]{64}")
ARCHIVE_FIELDS = (
    "uid", "original_card", "source_statement", "source_sha256",
    "release_version", "release_title", "release_body", "release_sha256",
)
RELEASE_FIELDS = {
    "规范题号", "代表来源卡", "内测发布版本", "内测正文SHA256", "绑定来源SHA256",
}
CANDIDATE_FIELDS = set(ARCHIVE_FIELDS)
ELIGIBILITY_FIELDS = {"uid", "decision", "evidence"}


def _file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _source_sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _json_document(path: Path, schema: str) -> dict:
    with path.open(encoding="utf-8-sig") as stream:
        value = json.load(stream, object_pairs_hook=_unique_object)
    if (not isinstance(value, dict)
            or set(value) != {"schema", "batch_id", "items"}
            or value.get("schema") != schema
            or not isinstance(value.get("batch_id"), str)
            or not BATCH_ID.fullmatch(value["batch_id"])
            or not isinstance(value.get("items"), list)):
        raise ValueError(f"{path.name} must match {schema}")
    return value


def _archive_rows(path: Path) -> list[dict]:
    for suffix in ("-wal", "-shm", "-journal"):
        if Path(str(path) + suffix).exists():
            raise ValueError("archive must be a frozen snapshot without SQLite sidecars")
    uri = path.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            f"SELECT {','.join(ARCHIVE_FIELDS)} FROM questions"
        ).fetchall()
    if not rows:
        raise ValueError("archive questions must not be empty")
    return [dict(row) for row in rows]


def _release_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames
        if (not fields or len(fields) != len(set(fields))
                or not RELEASE_FIELDS.issubset(fields)):
            raise ValueError("release index is missing required columns or has duplicate columns")
        rows = list(reader)
    if not rows or any(None in row or None in row.values() for row in rows):
        raise ValueError("release index contains a malformed row")
    return rows


def _input_paths(archive, release_index, candidate, eligibility) -> dict[str, Path]:
    supplied = {
        "archive": archive,
        "release_index": release_index,
        "candidate": candidate,
        "eligibility": eligibility,
    }
    paths = {}
    for name, value in supplied.items():
        path = Path(value)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{name} must be a regular, non-symlink file")
        paths[name] = path.resolve(strict=True)
    if len(set(paths.values())) != len(paths):
        raise ValueError("the four input roles must use distinct files")
    return paths


def _add(issues: list[dict], uid: str, code: str, where: str) -> None:
    issues.append({"uid": uid, "code": code, "where": where})


def _uid_label(value) -> str:
    return value if isinstance(value, str) and UID.fullmatch(value) else "*"


def _group_rows(rows: list[dict], key: str, where: str, issues: list[dict]) -> dict[str, list[dict]]:
    groups = {}
    for row in rows:
        if not isinstance(row, dict):
            _add(issues, "*", "schema_error", where)
            continue
        uid = row.get(key)
        if not isinstance(uid, str) or not UID.fullmatch(uid):
            _add(issues, "*", "schema_error", f"{where}.{key}")
            continue
        groups.setdefault(uid, []).append(row)
    for uid, matching in groups.items():
        if len(matching) > 1:
            _add(issues, uid, "duplicate", where)
    return groups


def _check_candidate_shape(item: dict, issues: list[dict]) -> None:
    uid = _uid_label(item.get("uid"))
    missing = CANDIDATE_FIELDS - set(item)
    for field in sorted(missing):
        _add(issues, uid, "field_missing", f"candidate.{field}")
    for field in sorted(set(item) - CANDIDATE_FIELDS - {"related_sources"}):
        _add(issues, uid, "schema_error", f"candidate.{field}")
    if "related_sources" in item:
        related = item["related_sources"]
        if not isinstance(related, list):
            _add(issues, uid, "schema_error", "candidate.related_sources")
        else:
            cards = set()
            for source in related:
                if (not isinstance(source, dict)
                        or set(source) != {"original_card", "source_sha256"}
                        or not isinstance(source.get("original_card"), str)
                        or not source["original_card"]
                        or not isinstance(source.get("source_sha256"), str)
                        or not SHA256.fullmatch(source["source_sha256"])):
                    _add(issues, uid, "schema_error", "candidate.related_sources")
                    continue
                if source["original_card"] in cards:
                    _add(issues, uid, "duplicate", "candidate.related_sources")
                cards.add(source["original_card"])


def _check_eligibility_shape(item: dict, issues: list[dict]) -> None:
    uid = _uid_label(item.get("uid"))
    for field in sorted(ELIGIBILITY_FIELDS - set(item)):
        _add(issues, uid, "field_missing", f"eligibility.{field}")
    for field in sorted(set(item) - ELIGIBILITY_FIELDS):
        _add(issues, uid, "schema_error", f"eligibility.{field}")
    if item.get("decision") not in {"allow", "restrict", "pending"}:
        _add(issues, uid, "schema_error", "eligibility.decision")
    evidence = item.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip() or len(evidence) > 1000:
        _add(issues, uid, "schema_error", "eligibility.evidence")


def _compare_release_baseline(archive: dict, release: dict, uid: str, issues: list[dict]) -> None:
    try:
        version = int(release["内测发布版本"])
    except (TypeError, ValueError):
        version = None
    if version is None or version < 1 or str(version) != str(release["内测发布版本"]).strip():
        _add(issues, uid, "version_drift", "release_index.内测发布版本")
    elif version != archive["release_version"]:
        _add(issues, uid, "version_drift", "release_index.内测发布版本")
    for field, column, code in (
        ("original_card", "代表来源卡", "source_drift"),
        ("source_sha256", "绑定来源SHA256", "source_drift"),
        ("release_sha256", "内测正文SHA256", "digest_error"),
    ):
        if release[column] != str(archive[field]):
            _add(issues, uid, code, f"release_index.{column}")


def _compare_candidate(archive: dict, candidate: dict, uid: str, issues: list[dict]) -> None:
    for field in ("original_card", "source_statement"):
        if candidate.get(field) != archive[field]:
            _add(issues, uid, "source_drift", f"candidate.{field}")
    if candidate.get("source_sha256") != archive["source_sha256"]:
        _add(issues, uid, "source_drift", "candidate.source_sha256")
    statement = candidate.get("source_statement")
    source_sha = candidate.get("source_sha256")
    if (isinstance(statement, str) and isinstance(source_sha, str)
            and SHA256.fullmatch(source_sha) and _source_sha256(statement) != source_sha):
        _add(issues, uid, "digest_error", "candidate.source_sha256")

    version = candidate.get("release_version")
    if type(version) is not int or version < 1 or version != archive["release_version"]:
        _add(issues, uid, "version_drift", "candidate.release_version")
    release_sha = candidate.get("release_sha256")
    if release_sha != archive["release_sha256"]:
        _add(issues, uid, "digest_error", "candidate.release_sha256")
    title, body = candidate.get("release_title"), candidate.get("release_body")
    if (isinstance(title, str) and isinstance(body, str)
            and isinstance(release_sha, str) and SHA256.fullmatch(release_sha)
            and content_digest(title, body) != release_sha):
        _add(issues, uid, "digest_error", "candidate.release_content")


def verify_batch(archive, release_index, candidate, eligibility) -> tuple[dict, dict[str, dict]]:
    """Return the report and, only on success, the approved projection keyed by UID."""
    paths = _input_paths(archive, release_index, candidate, eligibility)
    before = {name: _file_sha256(path) for name, path in paths.items()}
    issues: list[dict] = []

    candidate_doc = _json_document(paths["candidate"], CANDIDATE_SCHEMA)
    eligibility_doc = _json_document(paths["eligibility"], ELIGIBILITY_SCHEMA)
    if candidate_doc["batch_id"] != eligibility_doc["batch_id"]:
        _add(issues, "*", "batch_mismatch", "batch_id")

    archive_groups = _group_rows(_archive_rows(paths["archive"]), "uid", "archive", issues)
    release_groups = _group_rows(_release_rows(paths["release_index"]), "规范题号", "release_index", issues)
    candidate_items = candidate_doc["items"]
    eligibility_items = eligibility_doc["items"]
    for item in candidate_items:
        if isinstance(item, dict):
            _check_candidate_shape(item, issues)
        else:
            _add(issues, "*", "schema_error", "candidate.items")
    for item in eligibility_items:
        if isinstance(item, dict):
            _check_eligibility_shape(item, issues)
        else:
            _add(issues, "*", "schema_error", "eligibility.items")
    candidate_groups = _group_rows(candidate_items, "uid", "candidate", issues)
    eligibility_groups = _group_rows(eligibility_items, "uid", "eligibility", issues)

    expected = set(archive_groups)
    for uid in sorted(expected - set(candidate_groups)):
        _add(issues, uid, "missing", "candidate")
    for uid in sorted(set(candidate_groups) - expected):
        _add(issues, uid, "extra", "candidate")
    for uid in sorted(expected - set(eligibility_groups)):
        _add(issues, uid, "missing", "eligibility")
    for uid in sorted(set(eligibility_groups) - expected):
        _add(issues, uid, "extra", "eligibility")

    for uid in sorted(expected):
        archived = archive_groups[uid][0]
        statement = archived.get("source_statement")
        if (not isinstance(statement, str) or not statement
                or archived.get("source_sha256") != _source_sha256(statement)):
            _add(issues, uid, "digest_error", "archive.source_sha256")
        title, body = archived.get("release_title"), archived.get("release_body")
        if (not isinstance(title, str) or not title or not isinstance(body, str) or not body
                or archived.get("release_sha256") != content_digest(title, body)):
            _add(issues, uid, "digest_error", "archive.release_content")
        if type(archived.get("release_version")) is not int or archived["release_version"] < 1:
            _add(issues, uid, "version_drift", "archive.release_version")

        if uid not in release_groups:
            _add(issues, uid, "missing", "release_index")
        else:
            _compare_release_baseline(archived, release_groups[uid][0], uid, issues)
        if uid in candidate_groups:
            _compare_candidate(archived, candidate_groups[uid][0], uid, issues)
        if uid in eligibility_groups:
            decision = eligibility_groups[uid][0].get("decision")
            if decision == "restrict":
                _add(issues, uid, "restricted", "eligibility")
            elif decision == "pending":
                _add(issues, uid, "pending", "eligibility")

    after = {name: _file_sha256(path) for name, path in paths.items()}
    unchanged = before == after
    if not unchanged:
        _add(issues, "*", "input_changed", "inputs")
    issues.sort(key=lambda item: (item["uid"], item["code"], item["where"]))
    affected = {item["uid"] for item in issues}
    matched = sum(uid not in affected for uid in expected)
    report = {
        "schema": REPORT_SCHEMA,
        "batch_id": candidate_doc["batch_id"],
        "mode": "reproduce",
        "source_digests": before,
        "expected": len(expected),
        "matched": matched,
        "blocked": len(expected) - matched,
        "mismatches": issues,
        "input_unchanged": unchanged,
        "result": "passed" if not issues and matched == len(expected) else "rejected",
    }
    approved = ({uid: matching[0] for uid, matching in candidate_groups.items()}
                if report["result"] == "passed" else {})
    return report, approved


def check_batch(archive, release_index, candidate, eligibility) -> dict:
    """Return a deterministic report; only a report with no mismatches passes."""
    report, _ = verify_batch(archive, release_index, candidate, eligibility)
    return report


def _write_report(path: Path, report: dict, archive: Path) -> None:
    if path.exists() or path.is_symlink():
        raise FileExistsError("report must be a new, non-symlink file")
    destination = path.resolve(strict=False)
    if destination.is_relative_to(archive.resolve(strict=True).parent):
        raise ValueError("report must be outside the read-only archive directory")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("archive", "release-index", "candidate", "eligibility", "report"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = check_batch(args.archive, args.release_index, args.candidate, args.eligibility)
        _write_report(args.report, report, args.archive)
    except (OSError, ValueError, TypeError, sqlite3.Error, csv.Error) as error:
        print(json.dumps({"schema": REPORT_SCHEMA, "result": "error", "error": str(error)},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
