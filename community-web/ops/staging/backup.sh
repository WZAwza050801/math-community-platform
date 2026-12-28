#!/usr/bin/env bash
set -euo pipefail
umask 077
base="$HOME/math-research-platform"
store="$base/backups/staging"
install -d -m 700 "$store"
exec 9>"$store/.backup.lock"
flock -n 9
database="$(sed -n 's/^COMMUNITY_DB=//p' "$base/deploy/staging.env" | tail -n 1)"
if [ -z "$database" ] || [ ! -f "$database" ]; then
  echo "staging COMMUNITY_DB is missing or unreadable" >&2
  exit 1
fi
name="community-$(date -u +%Y%m%dT%H%M%SZ).sqlite"
if grep -Fxq 'PROBLEM_TRIAL_FULL_CATALOG=1' "$base/deploy/staging.env"; then
  exec .venv/bin/python -B -m ops.staging.campus_bundle backup "$database" "$store/$name"
fi
exec .venv/bin/python ops/staging/snapshot.py "$database" "$store/$name"
