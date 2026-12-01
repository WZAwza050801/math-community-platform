#!/bin/bash
# Scheduler v8 — give the queue to the engines that actually finish it.
#
# Measured throughput over the same ~33 min window (2026-09-30 00:1x):
#   deepseek-v4-pro w5 : 39 papers/h
#   deepseek-v4-pro w5 : 37 papers/h
#   kimi-k2.6       w5 : 26 papers/h
#   glm-5.3         w2 :  7.8 papers/h   <-- healthy, just slow (reasoning plan,
#                                            ~31k output tokens per paper)
# GLM is NOT broken -- an earlier "silent lane" reading was my own monitoring
# bug (I tailed nb6_* logs after v7 had moved to nb7_*). It has been producing
# steadily the whole time. It is simply ~5x slower per paper, so letting it hold
# 25% of the queue puts a 9-hour tail behind a 1.3-hour qianfan run.
#
# Layout (slice stride = every N-th paper of the todo, so each slice is an
# even mix, not a contiguous block):
#   4x qianfan (3x deepseek-v4-pro + 1x kimi-k2.6)  slices 1/5..4/5  = 80%
#   1x GLM team+team2                               slice  5/5       = 20%
# Concurrency: qianfan 4x4 = 16 (v7 ran 3x5 = 15 cleanly, so no new rate risk);
# GLM w=3 on a 2-key chain.
#
# Follow-up: when the qianfan lanes drain, ops_watchdog.py re-launches them
# onto slice 5/5 so the GLM tail is finished by the fast engines instead.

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

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=1/5 PILOT_WORKERS=4 \
  nohup python3 -u run_pilot.py > logs/nb8_l1_dsv4.log 2>&1 < /dev/null &
echo "l1 dsv4 1/5 w4"; sleep 5

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=2/5 PILOT_WORKERS=4 \
  nohup python3 -u run_pilot.py > logs/nb8_l2_dsv4.log 2>&1 < /dev/null &
echo "l2 dsv4 2/5 w4"; sleep 5

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=3/5 PILOT_WORKERS=4 \
  nohup python3 -u run_pilot.py > logs/nb8_l3_dsv4.log 2>&1 < /dev/null &
echo "l3 dsv4 3/5 w4"; sleep 5

setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=kimi-k2.6 \
  ENGINE_FLAVOR=qianfan $COMMON ENGINE_SLICE=4/5 PILOT_WORKERS=4 \
  nohup python3 -u run_pilot.py > logs/nb8_l4_kimi.log 2>&1 < /dev/null &
echo "l4 kimi 4/5 w4"; sleep 5

setsid env GLM_KEYS="$GLM_KEYS_VAL" $COMMON ENGINE_SLICE=5/5 PILOT_WORKERS=3 \
  nohup python3 -u run_pilot.py > logs/nb8_l5_glm.log 2>&1 < /dev/null &
echo "l5 glm  5/5 w3"

sleep 20
echo "--- running: $(ps -eo pid,cmd | grep run_pilot.py | grep -v grep | wc -l) lanes ---"
for f in logs/nb8_l1_dsv4.log logs/nb8_l2_dsv4.log logs/nb8_l3_dsv4.log logs/nb8_l4_kimi.log logs/nb8_l5_glm.log; do
  echo "  [$(basename $f)] $(grep -E 'todo=' $f | tail -1)"
done
