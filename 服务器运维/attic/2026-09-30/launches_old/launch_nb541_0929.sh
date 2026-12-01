#!/bin/bash
# Relaunch the 541-paper batch on node01 with the pub_year fix in place.
#
# Why: the two lanes started at 14:26 (nextbatch_glm / nextbatch_team2) produced
# ZERO cards -- every paper died on `KeyError: 'pub_year'` (next_batch.json stores
# the year under "year"). run_pilot.py was patched at 15:2x, but a running
# process keeps its already-loaded code, so the fix only takes effect on restart.
#
# Keys: deliberately NOT passed. run_pilot falls back to .env
# (GLM_CODING_LITE_KEY + GLM_CODING_TEAM_KEY) with automatic rotation, and the
# coding endpoint errors out on quota exhaustion instead of billing the balance.

cd /home/user/Wholeworks/wanganan/math_openproblem/pilot
mkdir -p logs

echo "--- stopping zero-yield lanes ---"
pkill -f "python3 -u /home/user/Wholeworks/wanganan/math_openproblem/pilot/run_pilot.py"
pkill -f "python3 -u run_pilot.py"
sleep 3
ps -eo pid,cmd | grep run_pilot | grep -v grep || echo "  (none left)"

echo "--- launching lane A (slice 1/2) ---"
setsid env CANDIDATES_JSON_PATH=next_batch_v2_0929.json \
  ENGINE_SLICE=1/2 PILOT_WORKERS=3 ARXIV_GAP=4 \
  nohup python3 -u run_pilot.py >> logs/nb541_a_0929.log 2>&1 < /dev/null &
echo "  pid $!"

sleep 3

echo "--- launching lane B (slice 2/2) ---"
setsid env CANDIDATES_JSON_PATH=next_batch_v2_0929.json \
  ENGINE_SLICE=2/2 PILOT_WORKERS=3 ARXIV_GAP=4 \
  nohup python3 -u run_pilot.py >> logs/nb541_b_0929.log 2>&1 < /dev/null &
echo "  pid $!"

sleep 8
echo "--- running now ---"
ps -eo pid,etime,cmd | grep run_pilot | grep -v grep
echo "--- lane A head ---"
head -5 logs/nb541_a_0929.log
