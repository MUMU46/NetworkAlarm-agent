#!/usr/bin/env bash
# ci.sh — 本地 CI 链 (与 .github/workflows/ci.yml 同链; 门槛全绿才算通过)
# 用法: bash tools/ci.sh     (需 Python 3.9+; 测试零依赖, PDF 解析链需 pip install -r requirements.txt)
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== [1/15] 语法编译 =="
python3 -m py_compile tools/*.py tools/flows/*.py tests/*.py

echo "== [2/15] lint (pyflakes; ruff 未装则跳过, CI 强制) =="
if python3 -m ruff --version >/dev/null 2>&1; then
  python3 -m ruff check --select F tools tests
else
  echo "(ruff 未安装, 跳过 lint; pip install -r requirements-dev.txt 可启用)"
fi

echo "== [3/15] 页面 JS 语法校验 (esprima) =="
if python3 -c "import esprima" 2>/dev/null; then
  python3 tools/js_check.py
else
  echo "(esprima 未安装, 跳过; pip install -r requirements-dev.txt 可启用)"
fi

echo "== [4/15] 单元/集成测试 =="
python3 -m unittest discover -s tests

echo "== [5/15] SOP schema 校验 (sop_lint: ERROR 必须 0) =="
python3 tools/sop_lint.py
python3 tools/sop_lint.py --sop-dir FonsWeaver告警性能知识库/06-告警处理流程SOP
python3 tools/sop_lint.py --sop-dir CiTRANS600告警性能知识库/06-告警处理流程SOP
python3 tools/sop_lint.py --sop-dir CiTRANSR800告警性能知识库/06-告警处理流程SOP

echo "== [6/15] SOP 步骤图重建 (双门槛 1: 未解析/悬空 0) =="
python3 tools/sop_graph_build.py --all

echo "== [6b/15] 合并索引规模断言 (四库全覆盖; 防单库 build 覆盖合并索引) =="
python3 tools/check_merged_index.py

echo "== [7/15] OTN 流程图重生成 (硬性门禁六项全量) =="
python3 tools/gen_flow_library.py --force

echo "== [8/15] FW/CT/R800 流程图重生成 =="
python3 tools/fw_flow_gen.py
python3 tools/ct_flow_gen.py
python3 tools/r800_flow_gen.py

echo "== [9/15] drawio↔py 漂移 + 连线遮挡检查 =="
python3 tools/flowlib_diff.py
python3 tools/check_edges.py

echo "== [10/15] 全分支逻辑审查 (双门槛 2: ERROR 0; 直驱) =="
python3 tools/sop_audit.py --direct --ci

echo "== [11/15] 全分支逻辑审查 (HTTP 真实起服链路) =="
python3 tools/sop_audit.py --ci

echo "== [12/15] 不变量门禁 (六轮彻查口径: 合并表/丢行/引用漂移/隔离走查/联动) =="
python3 tools/sop_invariants.py --ci

echo "== [13/15] 网管清单提取 + 产物一致性 =="
python3 tools/sop_netops_extract.py
python3 tools/sop_netops_extract.py --graph-dir tools/sop_graph_fw
python3 tools/sop_netops_extract.py --graph-dir tools/sop_graph_ct
python3 tools/sop_netops_extract.py --graph-dir tools/sop_graph_r800
if ! git diff --exit-code -- tools/sop_graph tools/sop_graph_fw tools/sop_graph_ct tools/sop_graph_r800 docs; then
  echo "✗ 生成产物与 git 不一致 (步骤图/网管清单有漂移, 先重建并提交)" >&2
  exit 1
fi

echo "== [14/15] README 规模表一致性 (stats.json 单一来源) =="
python3 tools/readme_stats.py --check

echo "== [15/15] 流程图产物可复现 =="
if ! git diff --exit-code -- "OTN告警性能知识库/05-流程图/告警处理流程图集.drawio" "FonsWeaver告警性能知识库/05-流程图/FonsWeaver告警处理流程图集.drawio" "CiTRANS600告警性能知识库/05-流程图/CiTRANS600告警处理流程图集.drawio" "CiTRANSR800告警性能知识库/05-流程图/CiTRANSR800告警处理流程图集.drawio"; then
  echo "✗ drawio 与 py/步骤图生成预期不一致 (--force 重生成后提交)" >&2
  exit 1
fi

echo ""
echo "✓ CI 全绿 (测试/重建/双门槛/不变量/产物一致性/可复现性)"
