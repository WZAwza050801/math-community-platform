#!/bin/bash
# Relaunch the 541-paper batch using the two keys that still have quota.
#
# Context: GLM_CODING_LITE_KEY is at its weekly cap (resets 2026-09-30 09:40),
# team + team2 are healthy (probed). The default key chain puts lite first and
# does not rotate off a 1310 weekly-cap error, so both lanes sat on HTTP 429.
# We therefore pass the two healthy keys explicitly -- read from .env inside
# this script so the key material never leaves the server.

cd /home/user/Wholeworks/wanganan/math_openproblem/pilot
mkdir -p logs

KEYS=$(python3 -c "
d = {}
for line in open('.env', encoding='utf-8'):
    line = line.strip()
    if not line or line.startswith('#') or '=' not in line:
        continue
    k, v = line.split('=', 1)
    d[k.strip()] = v.strip().strip('\"').strip(\"'\")
ks = [d.get('GLM_CODING_TEAM_KEY', ''), d.get('GLM_CODING_TEAM2_KEY', '')]
ks = [k for k in ks if k]
print(','.join(ks))
")
if [ -z "$KEYS" ]; then
  echo "ABORT: no team keys found in .env"
  exit 1
fi
echo "keys resolved: $(echo "$KEYS" | awk -F, '{print NF}') key(s)"

echo "--- stopping lanes stuck on 429 ---"
pkill -f "python3 -u run_pilot.py"
sleep 3
ps -eo pid,cmd | grep run_pilot | grep -v grep || echo "  (none left)"

echo "--- launching lane A (slice 1/2) ---"
setsid env GLM_KEYS="$KEYS" CANDIDATES_JSON_PATH=next_batch_v2_0929.json \
  ENGINE_SLICE=1/2 PILOT_WORKERS=3 ARXIV_GAP=4 \
  nohup python3 -u run_pilot.py >> logs/nb541_a_0929.log 2>&1 < /dev/null &
echo "  pid $!"

sleep 3

echo "--- launching lane B (slice 2/2) ---"
setsid env GLM_KEYS="$KEYS" CANDIDATES_JSON_PATH=next_batch_v2_0929.json \
  ENGINE_SLICE=2/2 PILOT_WORKERS=3 ARXIV_GAP=4 \
  nohup python3 -u run_pilot.py >> logs/nb541_b_0929.log 2>&1 < /dev/null &
echo "  pid $!"

sleep 10
echo "--- running ---"
ps -eo pid,etime,cmd | grep run_pilot | grep -v grep
