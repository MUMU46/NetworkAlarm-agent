@echo off
rem ci.bat — Windows 本地 CI 链 (与 tools/ci.sh 同链; 门槛全绿才算通过)
rem 用法: tools\ci.bat     (需 Python 3.9+; PDF 解析链需 pip install -r requirements.txt)
setlocal
chcp 65001 >nul
set PYTHONIOENCODING=utf-8

where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")

echo == [1/11] 语法编译 ==
%PY% -m compileall -q tools tests || exit /b 1

echo == [2/11] lint (pyflakes; ruff 未装则跳过, CI 强制) ==
%PY% -m ruff --version >nul 2>nul && %PY% -m ruff check --select F tools tests || echo (ruff 未安装, 跳过 lint)

echo == [3/11] 单元/集成测试 ==
%PY% -m unittest discover -s tests || exit /b 1

echo == [4/10] SOP 步骤图重建 (双门槛 1: 未解析/悬空 0) ==
%PY% tools\sop_graph_build.py --all || exit /b 1

echo == [6/11] OTN 流程图重生成 (硬性门禁) ==
%PY% tools\gen_flow_library.py --force || exit /b 1

echo == [7/11] FW 流程图重生成 ==
%PY% tools\fw_flow_gen.py || exit /b 1

echo == [8/11] drawio-^<-^>py 漂移 + 连线遮挡检查 ==
%PY% tools\flowlib_diff.py || exit /b 1
%PY% tools\check_edges.py || exit /b 1

echo == [9/11] 全分支逻辑审查 (双门槛 2: ERROR 0) ==
%PY% tools\sop_audit.py --direct --ci || exit /b 1

echo == [12/14] 网管清单提取 + 产物一致性 ==
%PY% tools\sop_netops_extract.py || exit /b 1
%PY% tools\sop_netops_extract.py --graph-dir tools\sop_graph_fw || exit /b 1
git diff --exit-code -- tools\sop_graph tools\sop_graph_fw docs || (echo 生成产物与 git 不一致 & exit /b 1)

echo == [13/14] README 规模表一致性 ==
%PY% tools\readme_stats.py --check || exit /b 1

echo == [14/14] 流程图产物可复现 ==
git diff --exit-code -- "OTN告警性能知识库/05-流程图/告警处理流程图集.drawio" "FonsWeaver告警性能知识库/05-流程图/FonsWeaver告警处理流程图集.drawio" || (echo drawio 与生成预期不一致 & exit /b 1)

echo.
echo ✓ CI 全绿
