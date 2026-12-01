#!/bin/bash
# Launch 2 disjoint Qianfan extraction lanes on node01 (night 2026-09-28)
# Lane A: deepseek-v4-pro on slice 1/2; Lane B: kimi-k2.6 on slice 2/2
cd /home/user/Wholeworks/wanganan/math_openproblem/pilot
mkdir -p logs
QK=$(cat .qianfan_key)
QF="https://qianfan.baidubce.com/v2/tokenplan/personal"

setsid env GLM_BASE_URL=$QF GLM_KEYS=$QK GLM_MODEL=deepseek-v4-pro \
  ENGINE_FLAVOR=qianfan ENGINE_SLICE=1/2 PILOT_WORKERS=2 \
  CANDIDATES_JSON_PATH=batch400.json \
  nohup python3 -u run_pilot.py >> logs/xf_lane_dsv4pro.log 2>&1 < /dev/null &
echo "lane A (dsv4pro) pid $!"

sleep 3

setsid env GLM_BASE_URL=$QF GLM_KEYS=$QK GLM_MODEL=kimi-k2.6 \
  ENGINE_FLAVOR=qianfan ENGINE_SLICE=2/2 PILOT_WORKERS=2 \
  CANDIDATES_JSON_PATH=batch400.json \
  nohup python3 -u run_pilot.py >> logs/xf_lane_kimi26.log 2>&1 < /dev/null &
echo "lane B (kimi26) pid $!"
