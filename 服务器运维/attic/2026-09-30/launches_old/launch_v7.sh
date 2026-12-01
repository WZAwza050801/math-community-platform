#!/bin/bash
# Scheduler v7 — stop paying for idle GLM lanes.
#
# Measured: qianfan lanes produce steadily (7/61 in 669s, 5/60 in 640s) while
# both GLM lanes sat silent for 15+ minutes with zero output AND zero errors —
# they were stuck behind the 98k "reasoning" plan. GLM quota is also shared with
# the M13 verifier, which is the more important consumer right now.
#
# Layout: 1x GLM (w=2, keeps the team/team2 quota warm without starving the
# verifier) + 3x qianfan (2x deepseek-v4-pro + 1x kimi-k2.6, w=5).
# Queue split goes 25% GLM / 75% qianfan.
# Total qianfan concurrency unchanged (3 lanes x 5 = 15), so no new rate risk.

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
if [ -z "$GLM_KEYS_VAL" ] || [ -z "$QF_KEY" ]; then echo "ABORT missing keys"; exit 1; fi

CAND=next_batch_v2_0929.json
COMMON="CANDIDATES_JSON_PATH=$CAND ARXIV_GAP=6"

setsid env GLM_KEYS="$GLM_KEYS_VAL" $COMMON ENGINE_SLICE=1/4 PILOT_WORKERS=2 \
  nohup python3 -u run_pilot.py > logs/nb7_l1_glm.log 2>&1 < /dev/null &
echo "l1 glm  1/4 w2"; sleep 5

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=2/4 PILOT_WORKERS=5 \
  nohup python3 -u run_pilot.py > logs/nb7_l2_dsv4.log 2>&1 < /dev/null &
echo "l2 dsv4 2/4 w5"; sleep 5

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=3/4 PILOT_WORKERS=5 \
  nohup python3 -u run_pilot.py > logs/nb7_l3_dsv4.log 2>&1 < /dev/null &
echo "l3 dsv4 3/4 w5"; sleep 5

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=kimi-k2.6 \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=4/4 PILOT_WORKERS=5 \
  nohup python3 -u run_pilot.py > logs/nb7_l4_kimi.log 2>&1 < /dev/null &
echo "l4 kimi 4/4 w5"

sleep 18
echo "--- running: $(ps -eo pid,cmd | grep run_pilot.py | grep -v grep | wc -l) lanes ---"
for f in logs/nb7_l1_glm.log logs/nb7_l2_dsv4.log logs/nb7_l3_dsv4.log logs/nb7_l4_kimi.log; do
  echo "  [$(basename $f)] $(grep -E 'todo=' $f | tail -1)"
done
