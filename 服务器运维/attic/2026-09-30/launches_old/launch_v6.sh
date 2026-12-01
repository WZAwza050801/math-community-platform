#!/bin/bash
# Scheduler v6 — retune after measuring v5.
#
# What v5 taught us:
#   * lanes whose papers hit latex_cache fly ("via cache-latex"); lanes that
#     must download stall 3-5 min/paper because node01 cannot reach arXiv
#     (export/e-print + arxiv/src both time out). The cache is now COMPLETE
#     for every remaining paper (_cache_diag_0929.py: 0 missing), but the
#     queue was sorted at STARTUP, so relaunching re-sorts and every paper
#     takes the cache path.
#   * qianfan deepseek-v4-pro / kimi-k2.6 are ~2x the throughput of GLM
#     (GLM runs the 98k "reasoning" plan, much slower per paper).
#   * GLM threw one 1302 (concurrency) at workers=4 -> back to 3.
#   * qianfan glm-5.3 produced 0 papers in 13 min (unvalidated combo) -> dropped.
#
# Net: 5 lanes, 2 GLM (w=3) + 2x deepseek-v4-pro (w=5) + 1x kimi-k2.6 (w=5).
# Qianfan now owns 3/5 of the queue.

cd /home/user/Wholeworks/wanganan/math_openproblem/pilot
mkdir -p logs

PIDS=$(ps -eo pid,cmd | grep 'run_pilot.py' | grep -v grep | awk '{print $1}')
if [ -n "$PIDS" ]; then
  echo "stopping: $(echo $PIDS | tr '\n' ' ')"
  kill $PIDS 2>/dev/null; sleep 8
  STILL=$(ps -eo pid,cmd | grep 'run_pilot.py' | grep -v grep | awk '{print $1}')
  [ -n "$STILL" ] && kill -9 $STILL 2>/dev/null && sleep 3
fi

GLM_KEYS_VAL=$(python3 -c "
d = {}
for line in open('.env', encoding='utf-8'):
    line = line.strip()
    if not line or line.startswith('#') or '=' not in line: continue
    k, v = line.split('=', 1)
    d[k.strip()] = v.strip().strip('\"').strip(\"'\")
ks = [d.get('GLM_CODING_TEAM_KEY',''), d.get('GLM_CODING_TEAM2_KEY','')]
print(','.join([k for k in ks if k]))
")
QF_KEY=$(cat .qianfan_key 2>/dev/null | tr -d '\r\n')
QF_BASE="https://qianfan.baidubce.com/v2/tokenplan/personal"
[ -z "$GLM_KEYS_VAL" ] || [ -z "$QF_KEY" ] && { echo "ABORT missing keys"; exit 1; }

CAND=next_batch_v2_0929.json
COMMON="CANDIDATES_JSON_PATH=$CAND ARXIV_GAP=6"

setsid env GLM_KEYS="$GLM_KEYS_VAL" $COMMON ENGINE_SLICE=1/5 PILOT_WORKERS=3 \
  nohup python3 -u run_pilot.py > logs/nb6_l1_glm.log 2>&1 < /dev/null &
echo "l1 glm 1/5 w3"; sleep 5

setsid env GLM_KEYS="$GLM_KEYS_VAL" $COMMON ENGINE_SLICE=2/5 PILOT_WORKERS=3 \
  nohup python3 -u run_pilot.py > logs/nb6_l2_glm.log 2>&1 < /dev/null &
echo "l2 glm 2/5 w3"; sleep 5

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=3/5 PILOT_WORKERS=5 \
  nohup python3 -u run_pilot.py > logs/nb6_l3_dsv4.log 2>&1 < /dev/null &
echo "l3 dsv4 3/5 w5"; sleep 5

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=4/5 PILOT_WORKERS=5 \
  nohup python3 -u run_pilot.py > logs/nb6_l4_dsv4.log 2>&1 < /dev/null &
echo "l4 dsv4 4/5 w5"; sleep 5

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=kimi-k2.6 \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=5/5 PILOT_WORKERS=5 \
  nohup python3 -u run_pilot.py > logs/nb6_l5_kimi.log 2>&1 < /dev/null &
echo "l5 kimi 5/5 w5"

sleep 18
echo "--- running: $(ps -eo pid,cmd | grep run_pilot.py | grep -v grep | wc -l) lanes ---"
for f in logs/nb6_l1_glm.log logs/nb6_l2_glm.log logs/nb6_l3_dsv4.log logs/nb6_l4_dsv4.log logs/nb6_l5_kimi.log; do
  echo "  [$(basename $f)] $(grep -E 'cache-missing|todo=' $f | tail -2 | tr '\n' ' ')"
done
