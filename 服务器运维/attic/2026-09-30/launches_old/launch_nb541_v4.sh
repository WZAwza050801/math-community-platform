#!/bin/bash
# Start the 4 disjoint lanes (GLM x2 + Qianfan x2). Launch only -- no pkill.
#
# Slice 1/4..4/4 makes each lane recompute todo from done_ids, so the ~459
# remaining papers split with zero overlap.
# Providers: GLM team+team2 (lite is at its weekly cap), Qianfan token plan
# (deepseek-v4-pro, kimi-k2.6). Subscription quota only.

cd /home/user/Wholeworks/wanganan/math_openproblem/pilot
mkdir -p logs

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

echo "--- lane 1/4 : glm ---"
setsid env GLM_KEYS="$GLM_KEYS_VAL" CANDIDATES_JSON_PATH=next_batch_v2_0929.json \
  ENGINE_SLICE=1/4 PILOT_WORKERS=3 ARXIV_GAP=6 \
  nohup python3 -u run_pilot.py > logs/nb541_l1_glm.log 2>&1 < /dev/null &
sleep 6

echo "--- lane 2/4 : glm ---"
setsid env GLM_KEYS="$GLM_KEYS_VAL" CANDIDATES_JSON_PATH=next_batch_v2_0929.json \
  ENGINE_SLICE=2/4 PILOT_WORKERS=3 ARXIV_GAP=6 \
  nohup python3 -u run_pilot.py > logs/nb541_l2_glm.log 2>&1 < /dev/null &
sleep 6

echo "--- lane 3/4 : qianfan deepseek-v4-pro ---"
setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan CANDIDATES_JSON_PATH=next_batch_v2_0929.json \
  ENGINE_SLICE=3/4 PILOT_WORKERS=3 ARXIV_GAP=6 \
  nohup python3 -u run_pilot.py > logs/nb541_l3_dsv4.log 2>&1 < /dev/null &
sleep 6

echo "--- lane 4/4 : qianfan kimi-k2.6 ---"
setsid env GLM_BASE_URL="$QF_BASE" GLM_KEYS="$QF_KEY" GLM_MODEL=kimi-k2.6 \
  ENGINE_FLAVOR=qianfan CANDIDATES_JSON_PATH=next_batch_v2_0929.json \
  ENGINE_SLICE=4/4 PILOT_WORKERS=3 ARXIV_GAP=6 \
  nohup python3 -u run_pilot.py > logs/nb541_l4_kimi.log 2>&1 < /dev/null &

sleep 15
echo "--- running ---"
ps -eo pid,etime,cmd | grep run_pilot | grep -v grep
for f in logs/nb541_l1_glm.log logs/nb541_l2_glm.log logs/nb541_l3_dsv4.log logs/nb541_l4_kimi.log; do
  echo "  [$(basename $f)]"; grep -E 'slice|candidates' "$f" | tail -2 | sed 's/^/     /'
done
