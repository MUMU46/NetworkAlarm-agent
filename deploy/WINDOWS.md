# Windows 环境部署使用指南 (v1.1.0)

> 适用范围: 在另一台 Windows 机器上部署「告警故障处理系统」(Web/API/CLI)。
> 运行时 **零第三方依赖** (纯 Python 标准库), pip 仅在 PDF 重建链/开发 CI 时需要。

## 0. 现状速览 (部署前必读)

| 事实 | 说明 |
|------|------|
| 运行时依赖 | 仅 Python 3.9+ (python.org 安装包); **不需要 pip install 任何东西** |
| 数据 | 步骤图/索引随 git 提交 (tools/sop_graph + tools/sop_graph_fw), 拷贝即用 |
| PDF 不入库 | 4 本手册 PDF 被 gitignore, 只保留在维护机 (换版重建/人工核对用) |
| 仓库体积 | 不含 PDF 约 50MB; 含 PDF 约 190MB |
| 分发方式 | 仓库无 remote: 用 git bundle / zip / 目录拷贝 |
| 常用命令差异 | 文档中的 python3 → Windows 用 py -3 或 python |

## 1. 一次性前置准备 (目标机)

```bat
rem 1) 安装 Python 3.9+ (https://www.python.org/downloads/), 勾选 "Add python.exe to PATH"
py -3 --version

rem 2) 启用长路径 (中文目录树较深)
git config --global core.longpaths true

rem 3) 获取代码 (三选一)
rem    A. git bundle (维护机制作: git bundle create drawio.bundle --all)
git clone drawio.bundle drawio
rem    B. zip 解压;  C. U 盘/共享目录直接拷贝整个仓库目录
```

## 2. 运行方式 (三选一)

### 方式 A: 直接运行 (单机值班, 最简)

```bat
cd drawio
set PYTHONIOENCODING=utf-8        rem 控制台中文/emoji 正常显示 (cmd 需先 chcp 65001)
py -3 tools\sop_web.py --port 8600 --token <强随机串>
```

浏览器访问: http://127.0.0.1:8600/?token=<强随机串>
局域网同事访问: http://<本机IP>:8600/?token=<强随机串> (防火墙放行 8600, 见 §5)

### 方式 B: 注册为 Windows 服务 (服务器长期运行, 开机自启)

用 [WinSW](https://github.com/winsw/winsw) (或 NSSM):

```xml
<!-- sop-web.xml (与 WinSW-x64.exe 同目录, 改名为 sop-web-service.exe) -->
<service>
  <id>alarm-fault-system</id>
  <name>告警故障处理系统</name>
  <description>OTN/FonsWeaver 告警诊断与处理向导 (sop_web v1.1.0)</description>
  <executable>py</executable>
  <arguments>-3 tools\sop_web.py --host 0.0.0.0 --port 8600 --no-open --token 你的强随机串</arguments>
  <workingdirectory>C:\srv\drawio</workingdirectory>
  <env name="PYTHONIOENCODING" value="utf-8"/>
  <onfailure action="restart" delay="5 sec"/>
</service>
```

```bat
sop-web-service.exe install
sop-web-service.exe start
```

### 方式 C: Docker Desktop

```bat
docker build -f deploy\Dockerfile -t otn-alarm-kb .
docker run -d -p 8600:8600 --name alarm-kb ^
  --entrypoint python otn-alarm-kb tools/sop_web.py --host 0.0.0.0 --port 8600 --no-open --token 你的强随机串
```

## 3. 部署后验证清单

```bat
rem 1) 存活探针 (Windows 自带 curl.exe)
curl -H "Authorization: Bearer 你的token" http://127.0.0.1:8600/healthz
rem   期望: {"status": "ok", "version": "1.1.0", "sops": 448, "alarms": 481}

rem 2) 诊断冒烟
curl -X POST -H "Content-Type: application/json" -d "{\"alarms\":\"OTU_LOF,ODU_AIS,SM_BDI\"}" http://127.0.0.1:8600/api/diagnose
rem   期望: candidates 首项 OTU_LOF, 含 severity 字段

rem 3) 命令行冒烟 (可选)
set PYTHONIOENCODING=utf-8
py -3 tools\sop_diagnose.py "OTU_LOF, ODU_AIS, SM_BDI, PM_BDI"
py -3 tools\sop_wizard.py OTU_LOF
py -3 tools\sop_assistant.py "支路盘报 ODU_AIS，对端还有 SM_BDI"

rem 4) 页面回归 (浏览器)
http://127.0.0.1:8600/?token=<token>&selftest=1
rem   期望: 页面 body[data-selftest=ok]; /api/docs 可查看 API 契约
```

## 4. 可选配置

| 配置 | 做法 |
|------|------|
| LLM (自然语言/报告总结) | 项目根 llm_config.json: {"api_key":"sk-...","base_url":"http://127.0.0.1:1234","model":"..."} (不配也能用, 走正则/字典回退) |
| 操作审计留痕 | 环境变量 SOP_AUDIT_LOG=D:\logs\sop-audit.jsonl (向导终态 JSONL) |
| 局域网共享 | --host 0.0.0.0 + 防火墙入站放行 8600; 务必带 --token |
| 端口冲突 | --port 8601 |

## 5. 最小运行文件集 (只部署运行、不维护数据时)

完整 clone 约 50MB 已很小, 推荐直接用。若必须精简, Web 运行只需要:

```
tools\*.py  tools\sop_web.html
tools\sop_graph\   tools\sop_graph_fw\
OTN告警性能知识库\06-告警处理流程SOP\
FonsWeaver告警性能知识库\06-告警处理流程SOP\
docs\api\
```

注意: 精简集 **不能跑 ci.bat/重生成数据**; 看流程图 (drawio) 需另拷两个图集 + 装 draw.io;
看知识库笔记需完整 Obsidian 库。维护机永远保留完整仓库 + PDF。

## 6. 后续更新 (数据/SOP 变更发布后)

```bat
rem 维护机打 tag 发布后, 部署机:
cd drawio
git fetch --tags
git checkout v1.2.0          rem 或直接 git pull 最新 main
py -3 tools\sop_web.py --port 8600 --no-open --token <token>   rem 重启服务 (服务方式: sc stop/start)
curl -H "Authorization: Bearer <token>" http://127.0.0.1:8600/healthz
```

数据全部随 git 提交 (步骤图/索引/统计), 部署机 **无需重生成**; 只有维护机做
SOP/流程图变更 + tools\ci.bat 全绿 + tag 发布。

## 7. 常见问题

| 现象 | 处理 |
|------|------|
| 控制台中文/emoji 乱码 | cmd: chcp 65001 + set PYTHONIOENCODING=utf-8 (ci.bat 已内置); 建议用 Windows Terminal/PowerShell |
| 无 token 访问 401 | 用 http://ip:8600/?token=<token> 打开, 或请求头 Authorization: Bearer <token> |
| 同事访问不了 | --host 0.0.0.0 + 防火墙入站规则放行端口; 确认同网段 |
| git 克隆报文件名过长 | git config --global core.longpaths true 后重新克隆 |
| 重生成报文件被占用 | 关闭 draw.io 中打开的图集 (Windows 文件锁); 部署机一般不需要重生成 |
| 找不到 python3 | 用 py -3 或 python; 确认安装时勾选 PATH |
| 启动慢/端口占用 | 换 --port; 首请求预热索引后正常 |

## 8. 与维护机的分工

| 角色 | 机器 | 内容 |
|------|------|------|
| 维护机 | 有完整仓库 + 4 本 PDF | SOP/流程图变更、tools\ci.bat 全绿、CHANGELOG、release.sh 打 tag |
| 部署机 | clone/bundle (无 PDF) | 只运行 sop_web/CLI, 按 tag 更新重启; 不做数据变更 |
