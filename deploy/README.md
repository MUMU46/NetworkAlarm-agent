# 部署说明 (P0 工程化)

三种部署方式, 按环境选一。运行前确认数据已就绪: `tools/sop_graph/alarm_index.json` 随 git 提交, 克隆即用。

## 1. 直接运行 (单机/值班)

```bash
python3 tools/sop_web.py --host 0.0.0.0 --port 8600 --token <强随机串>
```

浏览器访问 `http://<主机>:8600/?token=<强随机串>`。页面会携带 token 调用 API;
程序化接入用请求头 `Authorization: Bearer <强随机串>`。

## 2. systemd (Linux 服务器)

```bash
git clone <仓库> /opt/drawio
sudo cp /opt/drawio/deploy/sop-web.service /etc/systemd/system/
sudo systemctl edit sop-web   # 改 WorkingDirectory 与 SOP_WEB_TOKEN
sudo systemctl daemon-reload && sudo systemctl enable --now sop-web
curl -H "Authorization: Bearer $SOP_WEB_TOKEN" http://127.0.0.1:8600/healthz
```

## 2.5 Windows (本地值班 / 服务器)

> **完整指南**: `deploy/WINDOWS.md` (前置准备/三种运行方式/验证清单/最小文件集/更新流程/FAQ)。

- 安装 [python.org](https://www.python.org/downloads/) Python 3.9+（勾选 "Add python.exe to PATH"）后命令用 `py -3` 或 `python` 替代文档中的 `python3`；
- 克隆前启用长路径（中文目录树较深）: `git config --global core.longpaths true`；
- 控制台中文/emoji 输出: 在 cmd/PowerShell 先 `set PYTHONIOENCODING=utf-8`（`tools/ci.bat` 已内置）;
- 本地启动: `py -3 tools\sop_web.py --host 0.0.0.0 --port 8600 --token <串>`；
- 本机 CI: `tools\ci.bat`（与 Linux/macOS 的 `tools/ci.sh` 同链）；
- **注意**：重生成流程图（`gen_flow_library.py --force`）前关闭 draw.io 中打开的图集——Windows 会锁定打开中的文件导致写入失败；
- 注册为 Windows 服务: 用 [WinSW](https://github.com/winsw/winsw) 包装 `py -3 tools\sop_web.py ...`（systemd 模板仅限 Linux）；
- Docker Desktop 亦可直接使用下方 Docker 方式。

## 3. Docker

```bash
docker build -f deploy/Dockerfile -t otn-alarm-kb .
docker run -d -p 8600:8600 --name alarm-kb otn-alarm-kb
# 带 token:
docker run -d -p 8600:8600 --name alarm-kb -e SOP_WEB_TOKEN=xxx \
  --entrypoint python3 otn-alarm-kb tools/sop_web.py --host 0.0.0.0 --port 8600 --no-open --token xxx
```

## 生产加固要点 (已内置)

- 会话治理: 向导会话 30 分钟 TTL + 上限 1000, 终态即清理 (`tools/sop_api.py`)
- 认证: `--token` 启用 Bearer 认证, 常量时间比较, 日志不记录查询串
- 资源限制: POST 请求体上限 1MB (413), 每 IP 60s 120 次 POST (429)
- 探针: `GET /healthz` 返回 `{status, version, sops, alarms}` (Dockerfile HEALTHCHECK 已用)
- 数据只读: Web 服务不改任何数据文件, 步骤图/索引随 git 发布, 回滚 = 检出旧 tag 重启
- LLM 可选: 环境变量 `LLM_API_KEY/LLM_BASE_URL/LLM_MODEL` 或项目根 `llm_config.json` (chmod 600), 不配则自然语言输入走正则/字典回退
- 操作审计 (可选): 设置环境变量 `SOP_AUDIT_LOG=/var/log/sop/audit.jsonl` 后, 每个向导会话终态追加一条 JSONL 记录 (时间/会话/告警/终态/执行轨迹)
- API 契约: OpenAPI 3 描述见 `docs/api/openapi.json` (错误码稳定: UNAUTHORIZED/BAD_REQUEST/ALARM_NOT_FOUND/SOP_NOT_FOUND/SESSION_EXPIRED/PAYLOAD_TOO_LARGE/RATE_LIMITED/INTERNAL_ERROR)

## 变更发布流程

1. SOP/流程图变更后本地跑 `bash tools/ci.sh` 全绿 (14 步: 测试/lint/JS 语法/双门槛/产物一致性)
2. 更新 `CHANGELOG.md` (新增版本头 + 变更条目, 参照既有格式)
3. 发布: `bash tools/release.sh <x.y.z>` 预演 → 确认后 `--apply` (自动 bump `sop_web.py` SERVER_VERSION 与 `docs/api/openapi.json` info.version → commit → annotated tag); 版本一致性由脚本与 CI 双重校验
4. 现场 `git fetch && git checkout <tag>`, 重启服务 (`/healthz` 与 `/api/meta.version` 验证)

> 规模数字 (README 规模表) 由 `tools/readme_stats.py` 从 stats.json 自动生成, CI 强制一致性, 无需手改。
