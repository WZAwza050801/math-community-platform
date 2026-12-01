#!/bin/bash
# Scheduler v5: retune the extraction lanes now that we know the real bottleneck
# is API concurrency, not compute (256 CPUs, loadavg ~24 => machine 90% idle).
#
# Changes vs v4:
#   * PILOT_WORKERS 3 -> 4 (GLM) / 5 (Qianfan). run_pilot.py documents WORKERS
#     as "the real speed lever"; default in source is 6, we were running 3.
#   * 4 lanes -> 5, adding qianfan/glm-5.3 (probed OK, previously unused).
#   * slice 1/5..5/5 keeps the queue disjoint (each lane recomputes todo from
#     done_ids at startup, so a restart never double-processes).
# Launch only -- kills by explicit PID, never a blanket pkill.

cd /home/user/Wholeworks/wanganan/math_openproblem/pilot
mkdir -p logs

# --- stop current lanes by PID (safe: no pattern that could match new ones) ---
PIDS=$(ps -eo pid,cmd | grep 'run_pilot.py' | grep -v grep | awk '{print $1}')
if [ -n "$PIDS" ]; then
  echo "stopping lanes: $PIDS"
  kill $PIDS 2>/dev/null
  sleep 8
  STILL=$(ps -eo pid,cmd | grep 'run_pilot.py' | grep -v grep | awk '{print $1}')
  if [ -n "$STILL" ]; then
    echo "force-stopping: $STILL"
    kill -9 $STILL 2>/dev/null
    sleep 3
  fi
fi

GLM_KEYS_VAL=$(python3 -c "
d = {}
for line in open('.env', encoding='utf-8'):
    line = line.strip()
    if not line or line.startswith('#') or '=' not in line:
        continue
    k, v = line.split('=', 1)
    d[k.strip()] = v.strip().strip('\"').strip(\"'\")
ks = [d.get('GLM_CODING_TEAM_KEY', ''), d.get('GLM_CODING_TEAM2_KEY', '')]
print(','.join([k for k in ks if k]))
")
QF_KEY=$(cat .qianfan_key 2>/dev/null | tr -d '\r\n')
QF_BASE="https://qianfan.baidubce.com/v2/tokenplan/personal"

if [ -z "$GLM_KEYS_VAL" ] || [ -z "$QF_KEY" ]; then
  echo "ABORT: missing keys (glm=${#GLM_KEYS_VAL} qf=${#QF_KEY})"
  exit 1
fi

CAND=next_batch_v2_0929.json
COMMON="CANDIDATES_JSON_PATH=$CAND ARXIV_GAP=6"

echo "--- lane 1/5 : glm (team,team2) W=4 ---"
setsid env GLM_KEYS="$GLM_KEYS_VAL" $COMMON ENGINE_SLICE=1/5 PILOT_WORKERS=4 \
  nohup python3 -u run_pilot.py > logs/nb5_l1_glm.log 2>&1 < /dev/null &
sleep 5

echo "--- lane 2/5 : glm (team,team2) W=4 ---"
setsid env GLM_KEYS="$GLM_KEYS_VAL" $COMMON ENGINE_SLICE=2/5 PILOT_WORKERS=4 \
  nohup python3 -u run_pilot.py > logs/nb5_l2_glm.log 2>&1 < /dev/null &
sleep 5

echo "--- lane 3/5 : qianfan deepseek-v4-pro W=5 ---"
setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=3/5 PILOT_WORKERS=5 \
  nohup python3 -u run_pilot.py > logs/nb5_l3_dsv4.log 2>&1 < /dev/null &
sleep 5

echo "--- lane 4/5 : qianfan kimi-k2.6 W=5 ---"
setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=kimi-k2.6 \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=4/5 PILOT_WORKERS=5 \
  nohup python3 -u run_pilot.py > logs/nb5_l4_kimi.log 2>&1 < /dev/null &
sleep 5

echo "--- lane 5/5 : qianfan glm-5.3 W=5 (new lane) ---"
setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=glm-5.3 \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=5/5 PILOT_WORKERS=5 \
  nohup python3 -u run_pilot.py > logs/nb5_l5_qglm.log 2>&1 < /dev/null &

sleep 20
echo "--- running ---"
ps -eo pid,etime,cmd | grep run_pilot | grep -v grep
echo "--- slice headers ---"
for f in logs/nb5_l1_glm.log logs/nb5_l2_glm.log logs/nb5_l3_dsv4.log logs/nb5_l4_kimi.log logs/nb5_l5_qglm.log; do
  echo "  [$(basename $f)] $(grep -E 'slice|candidates' $f | tail -1)"
done
