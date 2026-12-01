#!/usr/bin/env bash
set -euo pipefail
umask 077
base="$HOME/Wholeworks/wanganan/math-research-platform"
store="$base/backups/staging"
install -d -m 700 "$store"
exec 9>"$store/.backup.lock"
flock -n 9
name="community-$(date -u +%Y%m%dT%H%M%SZ).sqlite"
exec .venv/bin/python ops/staging/snapshot.py "$base/data/staging/community.sqlite" "$store/$name"
