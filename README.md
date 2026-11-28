# 告警与性能知识库（OTN + FonsWeaver）

烽火通信 OTN/POTN 与 FonsWeaver 780 系列产品的告警与性能知识库、告警处理流程图集、处理 SOP 与智能处理系统的一体化仓库。

数据来源:
- 《OTNPOTN 系列产品 告警与性能参考 B08》(704 页)
- 《FonsWeaver 780 CD / 780B / 780CDE 告警与性能参考》(三手册并集, 235 个唯一告警)
（原始 PDF 不入库, 见 `.gitignore`）

## 数据管道

```
《B08》PDF (704 页)
   │ tools/build_kb.py --manual B08 + tools/generate_kb.py
   ▼
OTN告警性能知识库/          328 告警 + 191 性能 (Obsidian 库)
   │ otn-alarm-flowchart 技能 + tools/flows/*.py
   ▼
05-流程图/告警处理流程图集.drawio   (286 页)
   │ otn-alarm-sop 技能 (双向逐节校验)
   ▼
06-告警处理流程SOP/        217 份可执行处理 SOP
   │ tools/sop_graph_build.py (--sop-dir 支持多库)
   ▼
tools/sop_graph/            OTN 步骤图 + 合并索引
        ┌────────────────────────────┐
FonsWeaver 三手册 (780CD/CDE/B)       │
   │ build_kb --manual + fw_merge_kb 并集 (235 告警)
   ▼                                │
FonsWeaver告警性能知识库/  235 告警 + 165 性能 (中文全称 150)
   │ fw_sop_gen.py → 233 份 SOP     │
   │ fw_flow_gen.py → 流程图集 235 页│
   ▼                                │
tools/sop_graph_fw/         FW 步骤图
        └──────────► fw_integrate_index.py 同库合并
   ▼                                │
CiTRANS 600 手册 (D05, 595 页)        │
   │ build_kb --manual CT600-D05     │
   ▼ (318 告警 + 6 事件 + 178 性能)    │
CiTRANS600告警性能知识库/             │
   │ ct_sop_gen.py → 316 份 SOP      │
   │ ct_flow_gen.py → 流程图集 318 页 │
   ▼                                │
tools/sop_graph_ct/         CT 步骤图
        └──────────► 四方统一索引
   ▼                                │
CiTRANS R800/R8000 手册 (A02, 558 页) │
   │ build_kb --manual R800-A02      │
   ▼ (285 告警 + 196 性能)            │
CiTRANSR800告警性能知识库/             │
   │ r800_sop_gen.py → 283 份 SOP    │
   │ r800_flow_gen.py → 流程图集 285 页│
   ▼                                │
tools/sop_graph_r800/       R800 步骤图
        └──────────► 四方统一索引
   ▼
tools/sop_graph/alarm_index.json   682 告警 / 1050 SOP 统一索引 (四库)
   │ sop_api (diagnose/wizard/assistant) + sop_web (告警故障处理系统)
   ▼
告警 → 根因诊断 → 多库候选选型 → 逐步执行 → SOP 全文关联 → 闭环报告
```

## 目录结构

```
.
├── OTN告警性能知识库/          Obsidian 知识库 (用 Obsidian 打开本目录)
│   ├── MOC-首页索引.md          总导航入口 (从这里开始)
│   ├── 00-概述/                 告警基础概念 / 级别 / 抑制关系 / 线路号 / 监控操作
│   ├── 01-告警信号流/           SDH/OTN/GE/10GE/MPLS-TP 信号流 + 术语 + 业务指纹速查
│   ├── 02-告警处理/             328 个告警笔记 (每告警一文件, 双向链接)
│   ├── 03-性能处理/             191 个性能笔记
│   ├── 04-附录/                 ALS / 保护倒换 / 以太网断业务 / 线路排查 / OTN开销 / 缩略语(169)
│   ├── 05-流程图/               告警处理流程图集.drawio (286 页) + _drawio生成规范.md
│   ├── 06-告警处理流程SOP/      217 份处理 SOP + SOP编写规范.md
│   └── 业务中断告警排查优先级.md  业务中断类告警排查优先级导航
│
├── tools/                       工具链 (真相源: 流程图由 py 脚本生成)
│   ├── build_kb.py              PDF → _kb_data.json 解析
│   ├── generate_kb.py           _kb_data.json → 知识库笔记
│   ├── flowlib.py               流程图共享库 (Page 类 / 样式 / ANCHOR / 高危规则)
│   ├── flows/                   98 个告警模块 (每告警一个 builder 文件) + public.py 公共子流程
│   ├── gen_flow_library.py      入口: 聚合注册表 → 生成 drawio + 内置校验
│   ├── check_edges.py           连线遮挡深度检查 (补内置校验盲区)
│   ├── flowlib_diff.py          drawio ↔ py 只读比对报告 (手动改动检测)
│   ├── sync_from_drawio.py      drawio 手动改动导回 py
│   ├── regen_safe.py            安全重生成 (diff → sync → 重生成)
│   ├── sop_parser.py            SOP markdown → 步骤图 JSON (结构化解析)
│   ├── sop_graph_build.py       SOP 全量结构化构建 + 校验 (一键重建)
│   ├── sop_graph/               步骤图 JSON + alarm_index (338 告警代码) + 指纹/伴随关系
│   ├── sop_diagnose.py          多告警根因诊断 (抑制过滤/分层视图/指纹匹配/评分)
│   ├── sop_wizard.py            告警逐步处理向导 (确定性路由)
│   ├── sop_assistant.py         自然语言入口 (LLM 提取+解读, 路由仍走图引擎)
│   ├── sop_api.py               JSON API 引擎 (diagnose/wizard/assistant, 供程序与 agent 调用)
│   ├── sop_web.py + sop_web.html  告警故障处理系统 Web UI (深/浅色主题, SOP 全文抽屉, LLM 状态灯)
│   ├── sop_audit.py             Web 入口驱动的全分支遍历审查 (逻辑合理性, ERROR 归零)
│   ├── sop_netops_extract.py    网管操作归拢提取 (接口需求清单)
│   ├── fw_merge_kb.py           FonsWeaver 三手册并集合并 (含 780B 变体代码归一)
│   ├── fw_sop_gen.py            FW SOP 忠实转换生成器
│   ├── fw_flow_gen.py           FW 流程图集自动渲染 (235 页)
│   ├── fw_integrate_index.py    OTN+FW+CT 三方同库索引合并
│   ├── fw_compare_alarms.py     同名告警语义比对 (合并决策门)
│   ├── ct_sop_gen.py            CiTRANS600 SOP 忠实转换生成器 (多分段处理步骤/嵌套子枚举守卫)
│   ├── ct_flow_gen.py           CT 流程图集自动渲染 (318 页)
│   ├── kb_registry.py           四库注册表 (OTN/FW/CT/R800 目录·图集·优先级 单一事实源)
│   └── sop_graph_ct/            CT 步骤图 + 索引/审查报告
│
├── FonsWeaver告警性能知识库/      FW Obsidian 库: 235 告警 + 165 性能 + 233 SOP + 235 页流程图
├── CiTRANS600告警性能知识库/     CT Obsidian 库: 318 告警 + 178 性能 + 6 事件笔记 + 316 SOP + 318 页流程图
│
├── tests/                       测试套件 (stdlib unittest, 零依赖; pytest 兼容)
├── deploy/                      部署模板 (systemd / Dockerfile / 说明)
├── .github/workflows/ci.yml     CI 流水线 (push/PR 全门槛)
├── requirements.txt / requirements-dev.txt / pyproject.toml   依赖声明 (运行时仅 PDF 链需 PyMuPDF)
├── skills/                      项目技能 (AI agent 使用)
│   ├── otn-alarm-flowchart/     增量生成告警处理流程图
│   ├── otn-alarm-sop/           生成处理 SOP (含流程图双向校验)
│   └── otn-alarm-wizard/        告警故障处理系统说明书 (CLI/API/Web 三用法)
│
└── 智能体SOP流程图设计规范（建议）.pdf   流程图设计规范原始文档
```

## 当前规模

<!-- STATS:BEGIN -->
| 内容 | 数量 |
|------|------|
| 告警代码（统一索引） | 692（OTN 339 + FonsWeaver 237 + CiTRANS600 338 + CiTRANSR800 289 并集去重；多库同码 304 个可选型号） |
| 处理 SOP | 1054 份（OTN 218 + FW 235 + CT 318 + R800 283；FW/CT/R800 为手册忠实转换版） |
| 流程图集 | OTN 300 页 + FW 237 页 + CT 320 页 + R800 285 页（含导航/索引页） |
| SOP 步骤图 | OTN 840 步骤/2300 分支 + FW 1000 步骤/3359 分支 + CT 1158 步骤/4013 分支 + R800 1124 步骤/3928 分支（校验归零） |
| 全分支逻辑审查 | 1054 SOP 全路径遍历 ERROR 0 / WARN 0（sop_audit，CI 双模式强制） |
| 告警级别覆盖 | 678 / 692（受控词表 紧急/主要/次要/提示/通信中断/未标注；笔记 frontmatter 权威；缺口见 docs/A2-告警级别补全清单.md 与 docs/CiTRANS600数据抽查备案.md） |
| FW 中文全称 | 150 个（780B 相关信息表提取，中文识别增强） |
| 缩略语 | OTN 169 + FW 170 + CT 148 + R800 148 |
<!-- STATS:END -->

## 如何使用

### 查告警怎么处理
用 Obsidian 打开 `OTN告警性能知识库/`, 从 `MOC-首页索引` 进入, 或直接搜索告警名 (如 `AU_AIS`)。每个告警笔记含含义、级别、影响、可能原因、处理步骤、关联告警, 并链接到对应流程图页面与 SOP。

### 看告警处理流程图
用 draw.io (drawio) 打开 `OTN告警性能知识库/05-流程图/告警处理流程图集.drawio`。首屏为导航页 (说明 → 场景入口 → 分层索引 → 字母序索引), 可按告警名或业务场景定位到具体流程图页。

### 按 SOP 执行现场处理
`06-告警处理流程SOP/` 下每份 SOP 按 0–8 节固定模板编写, 每步标注【网管】/【下站】与来源标记, 高危操作 (环回/换盘/换光模块/光缆抢修) 有专门标注。

### 用告警故障处理系统处理网管告警 (Web 页面, 推荐)
```
python3 tools/sop_web.py          # 打开浏览器 http://127.0.0.1:8600, 点选式诊断+逐步处理
```
> Windows 部署完整指南见 `deploy/WINDOWS.md`; 局域网共享加 `--token`

### 用告警故障处理系统处理网管告警 (命令行)
```
python3 tools/sop_assistant.py "支路盘报 ODU_AIS，对端还有 SM_BDI"   # 自然语言入口
python3 tools/sop_diagnose.py "OTU_LOF, ODU_AIS, SM_BDI, PM_BDI"    # 多告警根因诊断
python3 tools/sop_wizard.py OTU_LOF                                  # 单告警逐步向导
```
`assistant/diagnose/wizard` 三步链路: 告警组 → 根因诊断 (抑制过滤/分层视图/指纹匹配/伴随评分) → 逐步执行 (确定性路由, LLM 只做输入理解与解读)。LLM 配置见 `sop_assistant.py` 头部 (环境变量或项目根 `llm_config.json`, 后者已 gitignore)。

## 工具链速查

| 工具 | 用途 | 命令 |
|------|------|------|
| 重新生成流程图 | 全量重生成 drawio + 校验 | `python3 tools/gen_flow_library.py --force` |
| 只更新指定页 | 按页 key 增量更新 | `python3 tools/gen_flow_library.py --update <key>...` |
| 遮挡深度检查 | 校验连线不穿节点/不重叠 | `python3 tools/check_edges.py` |
| 手动改动检测 | 比对 drawio 与 py (只读) | `python3 tools/flowlib_diff.py [页key\|--all]` |
| 手动改动导回 | drawio 手动修改同步回 py | `python3 tools/sync_from_drawio.py [页key\|--all]` |
| 安全重生成 | diff → sync → 重生成一条龙 | `python3 tools/regen_safe.py [--dry\|--strict]` |
| 重建知识库 | PDF 换版时使用 | `python3 tools/build_kb.py` → `python3 tools/generate_kb.py` |
| 重建步骤图 | SOP 变更后重结构化 (OTN 单库; 会覆盖合并索引, 日常勿用) | `python3 tools/sop_graph_build.py --sop-dir <目录>` |
| 根因诊断 | 多告警 → 候选根因 | `python3 tools/sop_diagnose.py "<告警组>"` |
| 逐步向导 | 单告警逐步执行 | `python3 tools/sop_wizard.py <告警代码>` |
| 自然语言助手 | 描述式入口 | `python3 tools/sop_assistant.py "..."` |
| Web 向导页面 | 浏览器点选式诊断+处理 (局域网建议 --token) | `python3 tools/sop_web.py [--host 0.0.0.0] [--port 8600] [--token <串>]` |
| 全库重建链 (日常入口) | OTN 图 + FW 图 + 同库索引一条命令 | `python3 tools/sop_graph_build.py --all` |
| 全分支逻辑审查 | 走网页链路遍历所有分支 (HTTP/direct; CI 加 --ci 免落盘) | `python3 tools/sop_audit.py [--direct] [--ci]` |
| FW 知识库生成 | 三手册并集 → 完整 FW 库 | `build_kb --manual 780B-C 等 → fw_merge_kb → generate_kb --manual FW-UNION` |
| FW SOP/流程图 | 忠实转换/自动渲染 | `python3 tools/fw_sop_gen.py` / `python3 tools/fw_flow_gen.py` |
| 网管接口需求归拢 | 从 SOP 提取网管操作清单 | `python3 tools/sop_netops_extract.py` |
| SOP schema 校验 | frontmatter/级别/节完整性/页名白名单 (只读) | `python3 tools/sop_lint.py` |
| 本地 CI 全链 | 测试+重建+双门槛+产物一致性一条命令 | `bash tools/ci.sh` (Windows: `tools\ci.bat`) |

> ⚠️ 日常重生成用 `regen_safe.py` 或直接 `gen_flow_library.py --force`, 不要盲目 `--force` 覆盖你(或他人)在 drawio 里做过的手工调整——先跑 `flowlib_diff.py` 确认。

## 规范文档

- `OTN告警性能知识库/05-流程图/_drawio生成规范.md` — 所有新流程图的强制标准 (颜色/编号/连线/多页面/校验/引用展开)
- `OTN告警性能知识库/06-告警处理流程SOP/SOP编写规范.md` — SOP 0–8 节模板与防编造红线
- `智能体SOP流程图设计规范（建议）.pdf` — 设计规范原始文档
- 样例:SOP 模板样例见 `SOP-OTU_LOF-OTU帧丢失告警处理.md`; 流程图构建模板见 `tools/flows/odu_lof.py`

## 开发约定

- **本地 CI**: `bash tools/ci.sh` 一条命令跑全链 (语法编译 → 测试 → 步骤图重建 → 双图重生成 → 双门槛 → 产物一致性); 与 `.github/workflows/ci.yml` 同链。
- **门禁退出码**: `gen_flow_library.py` 硬性校验 (id重复/emoji/无效跳转/页名数字前缀) 非零即失败; `sop_audit.py --ci` 不落盘 report (保持工作区干净)。

- **真相源**: drawio 文件由 `tools/flows/*.py` 生成, py 是唯一真相源; 手工改 drawio 后必须用 `sync_from_drawio.py` 导回 py。
- **校验门槛**: 流程图改动后两道校验 (gen 内置校验 + `check_edges.py`) 必须全 0。
- **双向链接**: 知识库内告警笔记 ↔ 流程图 ↔ SOP 三者互相引用, 任何一侧变更需同步登记。
- **重建链**: SOP 变更后 `python3 tools/sop_graph_build.py --all`（OTN 图 → FW 图 → 同库索引合并三步一条命令）；FW 步骤图/SOP 变更后同步重跑 `fw_sop_gen.py` / `fw_flow_gen.py`。
- **逻辑审查**: 任何 SOP 数据变更后跑 `python3 tools/sop_audit.py --direct`（全分支遍历, ERROR 归零）与 `sop_graph_build.py`（未解析/悬空归零）双门槛。
- **版本管理**: PDF、`_kb_data.json`、技能缓存 (`.agents/.claude/.zcode`) 不入 git; 改完及时 commit。

## 给 AI Agent 的说明

仓库根目录的 `agents.md` 是 AI agent 协作手册: 任务路由 (什么任务用什么技能)、硬性规则 (sync 纪律、SOP 双向校验、防编造红线)、常用命令与校验门槛。Agent 在动手前应先读它。
