"""Validate one annotation JSONL file against its exact input and frozen catalogue."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
BENCHMARK_INPUT = HERE / "benchmark-input.jsonl"
BENCHMARK_EXPECTED = HERE / "benchmark-expected.jsonl"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key}")
        obj[key] = value
    return obj


def reject_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys,
                      parse_constant=reject_constant)


def read_rows(path):
    with path.open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            where = f"{path}:{line_no}"
            try:
                row = json.loads(line, object_pairs_hook=unique_keys, parse_constant=reject_constant)
            except ValueError as error:
                raise ValueError(f"{where}: {error}") from error
            if not isinstance(row, dict):
                raise ValueError(f"{where}: expected a JSON object")
            yield where, row


def frozen_validator():
    schema = read_json(HERE / "annotation.schema.json")
    catalog = read_json(HERE / "skill-catalog.json")
    pending = read_json(HERE / "pending-candidates.json")
    catalog_ids = {item["id"] for item in catalog["skills"]}
    candidate_ids = {item["id"] for item in pending["candidates"]}
    if len(catalog["skills"]) != len(catalog_ids) or len(catalog_ids) != 292:
        raise ValueError("expected 292 unique catalogue IDs")
    if len(pending["candidates"]) != len(candidate_ids) or len(candidate_ids) != 5:
        raise ValueError("expected five unique pending candidate IDs")
    if catalog_ids & candidate_ids or pending["review_status"] != "pending":
        raise ValueError("pending candidates must stay outside the catalogue")
    if (pending["catalogue_version"] != catalog["version"]
            or pending["baseline_version"] != catalog["upstream"]["baseline"]):
        raise ValueError("pending candidates have a different catalogue or benchmark version")
    if any(not item["near"] or set(item["near"]) - catalog_ids for item in pending["candidates"]):
        raise ValueError("pending candidate references a skill outside the catalogue")
    catalog_hash = digest(json.dumps(catalog, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
    if (schema["properties"]["catalogue_sha256"]["const"] != catalog_hash
            or schema["properties"]["catalogue_version"]["const"] != catalog["version"]
            or set(schema["$defs"]["skill_id"]["enum"]) != catalog_ids
            or set(schema["$defs"]["candidate_id"]["enum"]) != candidate_ids):
        raise ValueError("JSON schema and frozen catalogue or candidate IDs disagree")
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def input_hashes(path):
    hashes = {}
    for where, row in read_rows(path):
        uid = row.get("canonical_uid")
        statement = row.get("statement")
        if not isinstance(uid, str) or not uid or uid != uid.strip() or not isinstance(statement, str):
            raise ValueError(f"{where}: expected canonical_uid and statement strings")
        if uid in hashes:
            raise ValueError(f"{where}: duplicate input UID {uid}")
        if row.get("statement_sha256") != digest(statement):
            raise ValueError(f"{where}: statement_sha256 does not match input statement for {uid}")
        hashes[uid] = row["statement_sha256"]
    if not hashes:
        raise ValueError(f"{path}: input has no rows")
    return hashes


def normalized(value):
    return " ".join(value.split()).casefold()


def gap_key(gap):
    if gap["kind"] == "pending_candidate":
        return gap["kind"], gap["candidate_id"]
    return gap["kind"], normalized(gap["proposal"]["name"])


def check_unique(values, label, where):
    seen = set()
    for value in values:
        if value in seen:
            raise ValueError(f"{where}: duplicate {label}: {value}")
        seen.add(value)


def validate(input_path, output_path, validator):
    hashes = input_hashes(input_path)
    outputs = {}
    for where, row in read_rows(output_path):
        error = next(validator.iter_errors(row), None)
        if error:
            description = f"violates {error.validator}"
            if error.validator in {"required", "additionalProperties"}:
                description = error.message[:200]
            if error.validator == "not" and "required" in error.validator_value:
                description = f"forbidden fields: {', '.join(error.validator_value['required'])}"
            raise ValueError(f"{where}: {error.json_path}: {description}")
        uid = row["canonical_uid"]
        if uid in outputs:
            raise ValueError(f"{where}: duplicate output UID {uid}")
        if uid not in hashes or row["statement_sha256"] != hashes[uid]:
            raise ValueError(f"{where}: UID or statement_sha256 differs from input: {uid}")
        check_unique((match["skill_id"] for match in row["skill_matches"]), "skill_id", where)
        check_unique((gap_key(gap) for gap in row["core_gaps"]), "core gap", where)
        check_unique((normalized(tag) for tag in row["tags"]), "tag", where)
        outputs[uid] = row
    missing = sorted(hashes.keys() - outputs.keys())
    if missing:
        raise ValueError(f"{output_path}: missing {len(missing)} UIDs, starting with {', '.join(missing[:5])}")
    return outputs


def summarize(rows):
    skills = [match for row in rows for match in row["skill_matches"]]
    pending = Counter(gap["candidate_id"] for row in rows for gap in row["core_gaps"]
                      if gap["kind"] == "pending_candidate")
    return {
        "rows": len(rows),
        "statuses": Counter(row["status"] for row in rows),
        "skill_links_by_role_and_coverage": Counter(f"{item['role']}/{item['coverage']}" for item in skills),
        "distinct_skills": len({item["skill_id"] for item in skills}),
        "rows_with_core_gaps": sum(bool(row["core_gaps"]) for row in rows),
        "pending_candidate_links": pending,
        "lookup_notes_by_kind": Counter(note["kind"] for row in rows for note in row["lookup_notes"]),
    }


def compare(outputs, expected):
    differences = {}
    for uid, row in outputs.items():
        reference = expected[uid]
        fields = []
        if row["status"] != reference["status"]:
            fields.append("status")
        for key, signature in (
            ("skill_matches", lambda item: (item["skill_id"], item["role"], item["coverage"])),
            ("core_gaps", gap_key),
            ("lookup_notes", lambda item: (item["kind"], normalized(item["name"]))),
            ("tags", normalized),
        ):
            if {signature(item) for item in row[key]} != {signature(item) for item in reference[key]}:
                fields.append(key)
        if fields:
            differences[uid] = fields
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=BENCHMARK_INPUT)
    parser.add_argument("--output", type=Path, default=BENCHMARK_EXPECTED)
    parser.add_argument("--compare-benchmark", action="store_true",
                        help="Report structural differences against the 20 locked reference rows")
    args = parser.parse_args()
    try:
        validator = frozen_validator()
        outputs = validate(args.input, args.output, validator)
        report = summarize(list(outputs.values()))
        if args.compare_benchmark:
            if input_hashes(args.input) != input_hashes(BENCHMARK_INPUT):
                raise ValueError("--compare-benchmark requires the benchmark input UID and statement hashes")
            expected = validate(BENCHMARK_INPUT, BENCHMARK_EXPECTED, validator)
            report["benchmark_differences"] = compare(outputs, expected)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
