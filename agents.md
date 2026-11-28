# agents.md — AI Agent 协作手册

本文件是仓库根目录的 agent 操作手册。在本仓库做任何修改前先读本文件, 尤其是「硬性规则」。

## 项目定位

烽火通信 OTN/POTN + FonsWeaver 780 + CiTRANS 600 系列产品的**告警处理总库**, 数据管道:

```
《B08》PDF → (build_kb.py --manual B08 / generate_kb.py) → OTN 知识库笔记 (328 告警)
          → (otn-alarm-flowchart 技能 + tools/flows/*.py) → OTN 流程图集 (286 页)
          → (otn-alarm-sop 技能) → OTN SOP (217 份)
FonsWeaver 三手册 → (build_kb --manual 780CD/CDE/B → fw_merge_kb 并集 → generate_kb FW-UNION)
          → FonsWeaver告警性能知识库/ (235 告警 + 165 性能 + 中文全称 150)
          → (fw_sop_gen.py) → FW SOP (233 份) → (fw_flow_gen.py) → FW 流程图集 (235 页)
          → (sop_graph_build --sop-dir → sop_graph_fw) → (fw_integrate_index.py 同库合并)
CiTRANS 600 手册 (D05) → (build_kb --manual CT600-D05) → CiTRANS600告警性能知识库/
          (318 告警 + 6 事件 + 178 性能; 07-事件处理为 D05 特有章型)
          → (ct_sop_gen.py) → CT SOP (316 份) → (ct_flow_gen.py) → CT 流程图集 (318 页)
          → (sop_graph_build --all 含 CT 循环)
CiTRANS R800/R8000 手册 (A02) → (build_kb --manual R800-A02) → CiTRANSR800告警性能知识库/
          (285 告警 + 196 性能; 无事件章)
          → (r800_sop_gen.py) → R800 SOP (283 份) → (r800_flow_gen.py) → R800 流程图集 (285 页)
          → (sop_graph_build --all 含 R800 循环)
统一索引: tools/sop_graph/alarm_index.json (692 告警 / 1054 SOP, 多库同码 304 个可选型号);
四库注册表: tools/kb_registry.py (目录/图集/优先级单一事实源, 新增第五库从这里扩)
```

流程图集是告警处理总库(非仅业务中断): 索引按分层+字母序覆盖所有类别告警; 现象入口页面用「<现象>-总入口」命名且只含关联告警。误码/性能劣化、光路/光缆中断、单盘脱管/通信异常等后续扩展均遵守此架构。

另有平级的 **网管故障知识库/** (网管 EMS/NMS 侧故障, 与上述网元侧告警库不同域): 软件升级/北向连接/历史性能查询/数据库 4 主题 12 页流程图, 遵循库内《智能体SOP流程图设计规范》(5 节点类型/双结束出口/risk_level:high 高危标记), 详见该库 README。

## 真相源

- **drawio 的真相源是 py**: `tools/flows/**/*.py` + `tools/flowlib.py` + `tools/gen_flow_library.py`。drawio 文件是生成产物, 手工改 drawio 必须导回 py (`sync_from_drawio.py`)。
- **网管故障知识库的真相源是 drawio 本身**: 手工维护, 直接编辑后 commit。它不属于 tools/flows py 体系——勿对其运行 gen_flow_library / sync_from_drawio / flowlib_diff (规范不同、文件不互通), 也不进 alarm_index 统一索引。
- **知识库笔记的真相源是《B08》原文**: 笔记是忠实结构化拆解, 不改写内容。
- **SOP 的真相源是「笔记 + 流程图」二者**, 必须一致。

## 硬性规则

### 1. 改 drawio 相关文件前先 sync, 改完及时 git commit
- 动 drawio 或 py 构建脚本前, 先跑 `python3 tools/flowlib_diff.py` 确认 drawio 里有没有未导回的手动改动; 有则先 `sync_from_drawio.py` 导回 py 再动手。
- 每完成一轮 drawio 相关修改, 及时 git commit, 保持 drawio 与 py 提交对齐 (参照 git log 既有提交节奏)。

### 2. 改 py 源码后重生成的正确方式 (regen_safe 陷阱)
- drawio 已 git 提交且工作区干净 → 先 `cp` 备份 drawio, 然后**直接 `python3 tools/gen_flow_library.py --force`**。
- ⚠️ **勿用 `regen_safe.py`** —— 它的 sync 步骤会把旧 drawio 内容反向同步回 py, 覆盖你刚改的 py 源码 (历史教训 1)。
- 只有 drawio 里确实存在手工改动需要保留时, 才走 `regen_safe.py`。
- 反过来: 若你是手工在 drawio 里改的, 改完必须 `sync_from_drawio.py` 导回 py, 再 commit。

### 3. 高危动作节点文字必须命中 HIGH_RISK_RULES
`flowlib.py` 的 `HIGH_RISK_RULES` 按关键词匹配给节点加高危红框。换措辞后要确认关键词仍命中 (历史教训: 「更换告警机盘」不命中「更换机盘」, 需加关键词或改措辞)。

### 4. SOP 双向校验不可跳过
生成或修改任何 SOP, **必须**对照该告警在 drawio 中的流程图逐节双向校验 (流程图↔SOP 缺漏互补):
- 流程图有、SOP 缺 → 补 SOP
- SOP 有、流程图缺/错 → 改 py 重生成流程图
- 校验清单见 `skills/otn-alarm-sop/references/cross-check-checklist.md`。

### 5. 流程图规范与引用展开
- 所有新流程图遵循 `05-流程图/_drawio生成规范.md` (颜色/编号/连线/多页面/校验), 逻辑清晰优先于节点精简, 不压缩判断→处理→回检结构。
- 引用必须展开: 原文「参照X处理」→ 跳转节点到对应子流程页, 不得压成文字节点。
- **注册表存在即跳转**: `flows/__init__.py` 注册表里已有目标告警页面的, 一律用 `STYLE_JUMP`, 不得用「暂无流程页/见告警原文」的 action 承载 (历史教训: ~25 处文档漂移)。确实无页面的才允许 action, 且文字必须写「暂无独立流程页(待补)」。

### 6. 页面命名
引用 drawio 页面一律用**标准页签名** (如「LINK_LOS-主流程」「OTU_LOF-本端排查」), 不用 page key (`ll_main`) 或代码简称。

### 7. SOP 防编造红线
原文未提供的网管菜单路径 / CLI 命令 / 具体光功率数值**不得编造**, 用功能性描述 («查询X»「修改Y配置») 替代。运维经验 (工具清单/观察时长/交付清单) 可写但必须标 `[运维补充]`。

### 8. SOP 模板格式是步骤图的结构化契约
`tools/sop_parser.py` 把 SOP 解析为步骤图 JSON (`tools/sop_graph/`, 由 `sop_graph_build.py` 一键重建+校验, 未解析/悬空非零即失败)。新增或修改 SOP 必须保持模板格式: 步骤头 `### 步骤 4-X：标题【位置】`, 标签行 `- 判断标准：` / `- 分支：` (分支用「条件 → 步骤 4-X/结束/第 6 节/第 7 节」), 子流程 `#### 子流程 4-X-N` + 表格。链式写法「先 4-B-1 → 回检 → 仍存在 → 4-C」受支持但渲染器必须合并为单选项。改 SOP 后跑 `python3 tools/sop_graph_build.py` 重建索引 (向导/诊断依赖)。

### 9. FW 相关变更走统一重建链与双门槛
- FW SOP/流程图是**生成产物** (fw_sop_gen.py / fw_flow_gen.py), 直接改产物无效——改数据源头 (FW 知识库笔记/合并数据) 后重跑生成链。
- SOP 数据变更后统一跑 `python3 tools/sop_graph_build.py --all` (OTN 图 → FW 图 → 同库索引合并一条命令), 再跑 `python3 tools/sop_audit.py --direct` (全分支遍历) —— 两道门槛均须归零 (未解析/悬空 0, ERROR 0)。
- **合并索引守卫** (2026-08-29): OTN 单库 build (默认 out-dir 即 `tools/sop_graph`) 曾把合并索引覆盖成本库索引 (692告警/1054SOP → 218/218, 并行会话两次踩坑); 现 build 末尾自动断言 (`tools/check_merged_index.py`, 注册表驱动四库全覆盖), 覆盖缺失即自动重跑同库索引合并恢复; CI 第 6b 步独立断言。单库 build 后不再需要手动跟 `--all`。
- FW 手册换版时: `build_kb.py --manual <手册>` 出中间数据 → `fw_merge_kb.py` 并集 → `generate_kb.py --manual FW-UNION` 生成知识库 → 重跑 SOP/流程图生成链。
- 780B 书签变体代码 (如 `FAIL/FAIL./FAIL_P`) 由 fw_merge_kb.norm_code 归一, 勿在数据里保留变体名。

### 9b. CT 库 (CiTRANS600) 与 FW 同为全生成产物链
- SOP (`06-告警处理流程SOP/`)、流程图集 (`05-流程图/`) 均由 `ct_sop_gen.py` / `ct_flow_gen.py` 从 `_kb_data_ct.json` + 步骤图重跑产出, **改产物无效**; 数据源头是 PDF 解析中间数据 + `docs/CiTRANS600手册研究-适配评估.md` 记载的开关配置。
- 三库同名同码走向导多库候选; CT 侧 SOP 文件名与 OTN/FW 撞码时自动加 `-CT` 后缀 (kb_registry 回退链防遮蔽), 勿手工去后缀。
- 级别值「通信中断」为 D05 属性表原印事实值, 已收编 G7 受控词表; 见闻此类条目勿"纠正"为四级之一。

### 9c. R800 库 (CiTRANS R800/R8000) 与 CT 同为全生成产物链
- SOP (`06-告警处理流程SOP/`)、流程图集 (`05-流程图/`) 均由 `r800_sop_gen.py` / `r800_flow_gen.py` 从 `_kb_data_r800.json` + 步骤图重跑产出, **改产物无效**; 数据源头是 PDF 解析中间数据 + `docs/CiTRANSR800手册研究-适配评估.md` 记载的开关配置 (A02 与 D05 同 Arbortext 管线, 条目版式同构, 无事件章)。
- 四库同名同码走向导多库候选; R800 侧 SOP 文件名与 OTN/FW/CT 撞码时自动加 `-R800` 后缀 (kb_registry 回退链防遮蔽), 勿手工去后缀。
- A02 个别步骤无显式续步条件 (仅「仍存在→升级」终态分支): `r800_sop_gen` 自动补「本步处置完成→进入下一步」结构推进分支防向导黑洞 (G0), 多分段段末步除外 (段间并列, 补推进会跨段漏接); `[结构推进]` 标记即此类, 复查时勿当编造删除。

### 10. 分支句式写法契约 (引擎路由能力对齐)
2026-08-16/17 Web 全分支审计后, 引擎/解析器新增了一批路由能力 (详见 `docs/Web全分支审计-20260816/`)。新写或修改 SOP 分支必须落在以下可解析形态, 否则向导会出现动作丢失/误路由:

1. **单句单义 + 选项只含结果确认**: `- 条件 → 去向`。**选项标签只承载「结果确认 + 去向」**——处理动作必须写进步骤的「操作内容」子项 (选中后视图展示完整动作), **不得折入分支条件括注** (2026-08-17 选项净化: 括注折入动作既污染选项语义, 又会造成动作执行点丢失——如「未消失(更换本端光模块)→ 4-B-5」选中后直接跳门限, 更换动作从未执行; 全库 43 处已归位); 判断标准补充括注 (如「仍存在(确认非客户侧引入)」「或更换后仍存在」) 属结果确认的边界细化, 可保留。动作后回检的括注续写如「…（换盘后仍存在 → 第 7 节）」会被识别为 action 回检句式, 不会折叠。
2. **链式**: 「先 4-B-1 → 回检 → 仍存在 → 4-C」合并为单选项, 子流程走完自动续走链尾——处置后需要继续排查的一律用链式, 勿写成裸跳转 (会吞掉处置动作) 或直达终态。
3. **环回/自环诊断步**: 「消失/消除」侧去向必须写继续定位/处置 (解除环回/按原文排查/转下一步), **不得落「处理结束」**——引擎对环回诊断步自动抑制「告警已消除→结束」出口并补「消失→按原文继续」兜底, 显式 END_OK 与诊断语义矛盾会被复审打回; 「取消/撤销/解除/关闭环回」治理型步骤按普通回检步骤写, 不套诊断模板。
4. **条件适用步骤**: 步骤内容以「当/若…上报/产生/出现」开头 (仅特定场景执行) 时, 必须配一条「非该场景 → 进入下一步」分支, 否则其他场景被强制执行该步骤 (含高危)。
5. **子流程表格**: `#` 列在整块子流程内**全局连续编号** (多张物理表不得各自从 1 重排, 否则行伪 id 冲突只剩 #1/#2 死循环); 行分支列支持可路由写法「正常 → 步骤 4-X」「过高 → 第 N 项」; **末行「仍存在 → 步骤 4-X」会把「仍存在」默认出口指向该步骤** (续查链, 不再兜底升级); 来源行写 `> 来源：[[告警笔记]]` 可启用「伴随告警已消除、主告警仍存在 → 返回主流程续查」逃脱出口 (子流程内排查未穷尽**不得**直接升级兜底); 行推进选项由引擎渲染为「应答词 → 第 N 项」纯编号——应答词按行语义分型 (2026-08-28): 行分支原文含「仍存在/未消除」或行内有处置动作 → 「仍存在」; 纯检查/无条件推进行 (如「→ 下一步判断」) → 「本项完成」; **不得在分支列括注里预览下一行动作** (2026-08-17 已去 695 处 brief 括注, 选中后视图自展示该行操作内容)。**行级处置动作条款可交互化** (2026-08-27): 行分支列写「条件 → 处置动作[，回检步骤N]」(如「**否** → 清洁光纤连接器或更换光纤，回检步骤2」) 引擎会渲染为动作回检选项——选中后 ask「执行动作【X】后回检」, 已消除→结束, 仍存在→回落「回检步骤N」指定行复查 (缺省本行); **同动作回检仍存在后再选时选项带重复执行提示并指名推进出口** (如「已执行 2 次仍存在；若复查仍不满足，建议改选『是 → 第 3 项』」, 2026-08-28); 对向显式条件 («是 → 下一步») 同步渲染为带条件的行推进选项并抑制通用「仍存在」出口; 条款含「高危」字样联动行卡高危红标+二次确认。此前的静默丢弃曾致 OTU_LOF 4-E-1 清洁/换纤/光缆抢修动作全程不可见 (14 文件 53 行同型); 复发由 sop_invariants A12「行分支处置动作丢失」门禁拦截。**多波/现象分流卡防呆** (2026-08-28): 经行分支负向条件 (仍存在/未消除) 离开的子流程, 其入口所在分流卡上的 goto 选项自动带「（已排查·未消除）」标注 (正向出口如「正常 → 返回主流程」不标), 引导改选其他现象。
6b. **引用型子流程须可路由**: 子流程表格必须展开为 `|数字|` 行(解析器只收表格行; 步骤式标签写在 #### 子流程 下会 rows 空成断头——要么改 `### 步骤` 要么转表格行); 「与 X 完全相同不重复」的引用壳会同名覆盖真表, 禁写(直接引用目标子流程 id 或删壳); 引用他告警处理用分支「→ 转入 [[告警]]」(to_sop 跨 SOP 跳转), 勿用空壳子流程; 子流程 id 不得与步骤 id 同名(引擎 _goto 步骤优先, 同 id 自环)。**行级引用他告警**(根因告警逐项消除模式, 如「检查是否上报 X; 是则按 X 处理方法消除」)分支列必须加「上报该告警 → 转入 [[X]] 处理」——引擎将其渲染为跨 SOP 选项, 目标 SOP 终态后回本行回检主告警(不闭合会话); 2026-08-17 已补 41 处(11 份 SOP)。**wrapper 步骤引用子流程**(操作内容「按下表子流程 X 逐项执行」)必须有「进入子流程 X」分支入口, 否则 next 顺序推进直接跳过子流程(断头); 逐层/逐项排查型 wrapper 应给出每层一个 goto 选项(参照 GFP_LFD 4-A 六层 / OTU_LOF 4-E 五现象)。
7. **第 5 节旁路排查须可交互**: 凡 3.2/分支指向「第 5 节」的, 必须把该节内容建成第 4 节内的路由步骤+子流程 (参照 OTU_LOF 4-E 多波样板: 分流步骤 + 逐现象子流程表格, 复用 pub_linefault/pub_lpwr 公共子流程); 不得留下「进第 5 节即结束」的断链 (2026-08-17 已按此改造全部 16 份: OTU_LOF/LOM、ODU_LOF/LOM、RS_LOF/OOF、AU_LOP、RLOS、LOS、FEC_C_SD/FEC_D_SD、FLEXO_LOF、SW_FAIL、OPU_MSIM、OSC_BER、PM_LOM, 新增 50 个线路/多波子流程块, 全库 SECTION5 残留 0)。
6. **3.2 第一分叉**: 每行一个分叉; 去向主句直接写 步骤 4-X / 第 N 节 / 无需处理——引用勿埋在括号里, 终态词勿与句尾「升级/售后」等词混写同一去向格 (会被抢先归一成 END_ESCALATE)。可解析的分叉会被引擎渲染为向导首问, 解析不了仅作展示。
7. **无需处理类告警**: 分支写「→ 无需处理」即得 END_NOP 终态 (正常提示), 提示类告警勿落 END_OK/END_ESCALATE。
8. **高危标注**: 步骤头 `【位置·高危】` 与「操作位置」值行含「高危」两种写法都会被采集; 条件从句里的「更换/拔插」(若…则/对应处理/参见类) 不算本步高危。
9. **容器步与孤儿正文** (2026-08-27): `### 步骤 4-A` 下直接写 `#### 4-A-1` 子步、本步只有引语的分层写法——容器步解析后回空, 引擎按组直通 (标题挂成子步卡片的分组横幅, 不渲染零上下文空卡), 容器头部的「高危」标注不再挡直通 (高危语义由子步各自承载); 无子步的编排/分发步正文若是自由要点 (适用/通用链/分发列表等非五标签行), 解析器兜底收为本步操作内容 (忠实原文), 但**散文不派生分支** (叙述箭头按路由硬解必误配); 标签行允许词后带一个括注 (`- 操作内容（原文分两级）：`)。违反形态由 sop_invariants G1 扩展门禁拦截 (无分支无内容且无子步 = 违规)。

## 任务路由

| 任务 | 入口 | 说明 |
|------|------|------|
| 新增/修改告警处理流程图 | `skills/otn-alarm-flowchart` 技能 | 新建 `tools/flows/<告警>.py` + `flows/__init__.py` 注册 → `--force` 生成 → 两道校验 → 知识库登记 |
| 生成/修改处理 SOP | `skills/otn-alarm-sop` 技能 | 0–8 节模板 + 与流程图双向逐节校验 |
| 通用 drawio 编辑 (非告警流程图) | `draw-io-diagram-generator` 技能 | `.agents/skills/` 下的上游通用技能 |
| 重建知识库笔记 | `tools/build_kb.py` → `tools/generate_kb.py` | 仅 PDF 换版时使用 |
| 智能向导工具链 (诊断/向导/助手) | `tools/sop_diagnose.py` / `sop_wizard.py` / `sop_assistant.py` | 路由走确定性步骤图引擎; LLM 只做输入理解, 不碰路由 |
| Web 告警故障处理系统 | `python3 tools/sop_web.py -start [--token <串>]` / `-stop` | 深/浅色主题, 诊断→SOP 全文抽屉→向导→报告; `/api/sop/{id}` 返回 SOP 全文; `/healthz` 探针; `-stop` 发 `/api/shutdown` 优雅关闭 (仅本机回环可调); 局域网共享加 --token |
| 流程图 mermaid 渲染 | `tools/flow_mermaid.py` + Web「图」按钮 | 从 py 真相源解析告警流程图(含子流程递归), 生成 mermaid; Web 弹层单页下钻/面包屑/全景标签/缩放; `/api/flow/{alarm}[?page=key|all=1|theme=dark]`; `python3 tools/flow_mermaid.py RLOS [--main-only]` CLI 直出 |
| 全分支逻辑审查 | `python3 tools/sop_audit.py [--direct] [--ci]` | Web 链路全路径遍历, ERROR 归零; SOP 变更后必跑; --ci 不落盘报告 |
| FW 知识库/SOP/流程图生成 | `fw_merge_kb.py` / `fw_sop_gen.py` / `fw_flow_gen.py` | 三手册并集→知识库→SOP→流程图, 全生成产物 |
| CT 知识库/SOP/流程图生成 (CiTRANS 600) | `build_kb.py --manual CT600-D05` / `ct_sop_gen.py` / `ct_flow_gen.py` | D05 手册→知识库笔记(含07-事件处理)→SOP→流程图, 全生成产物; 改产物无效须改源头重跑 |
| R800 知识库/SOP/流程图生成 (CiTRANS R800/R8000) | `build_kb.py --manual R800-A02` / `r800_sop_gen.py` / `r800_flow_gen.py` | A02 手册→知识库笔记→SOP→流程图, 全生成产物 (骨架同 CT 链); 改产物无效须改源头重跑 |
| 网管接口需求归拢 | `python3 tools/sop_netops_extract.py [--graph-dir tools/sop_graph_fw]` | 从 SOP 步骤图提取网管操作分类清单 (接口对接素材); 默认 OTN, `--graph-dir` 出 FW/CT 库; 汇总报告 `docs/网管接口需求分析汇总.md` |
| SOP 步骤表述 AI 润色 | `python3 tools/sop_expr_gen.py [--all|--lib OTN] 前缀 [--concurrency 5]` | LLM 离线改写步骤 actions → `tools/sop_graph_expr/{库}/{sop}.json` 缓存; 确定性校验器 (数字/标记/引用/高危词/条数零漂移) 不过即回落原文; Web `sop_api` 层 overlay, 卡面直接显示润色 (无标注无切换), 报告始终原文可溯源; 路由字段 (分支/goto/选项) 一律不送 LLM 不替换; GLM-5.3 系列需 `reasoning_effort:low` (强制思考, 默认 max 会吃光 max_tokens) |
| SOP 语义/逻辑 LLM 审计 | `python3 tools/sop_logic_audit.py [--all] 前缀 [--lib OTN] [--effort high]` | 选项歧义/复合条件/顺序/冗余等语义层审查 (只报不改, 与确定性门禁分工: 规则管「对不对」此管「顺不顺」); findings 经确定性后处理 (kind/severity 归一+定位幻觉过滤+结构推进豁免) 落 docs/SOP语义审计-*/ 供人工裁决; 审计用 high 档思考+max_tokens 8000; 裁决后改 SOP 源数据走重生成链 |
| 网管故障库合并自查 | `python3 tools/nms_kb_check.py` | 网管故障知识库 (独立库, drawio 即真相源) 合并同事发回文件后的五项自查: 备份残留/流程规范与高危标注/子流程引用/MOC/README 规模; ERROR 归零再 commit, WARN 为人工确认项 |

任务匹配到技能时, 先读技能 `SKILL.md` 全文再动手, 并按其工作流逐步执行。

## 关键文件

- `OTN告警性能知识库/02-告警处理/<告警>.md` — 告警原文笔记 (流程内容来源, 必读全文)
- `OTN告警性能知识库/05-流程图/_drawio生成规范.md` — 流程图强制规范
- `OTN告警性能知识库/06-告警处理流程SOP/SOP编写规范.md` — SOP 模板规范
- `OTN告警性能知识库/06-告警处理流程SOP/SOP-OTU_LOF-OTU帧丢失告警处理.md` — SOP 样例
- `tools/flowlib.py` — Page 类 / STYLE_* / ANCHOR / HIGH_RISK_RULES
- `tools/flows/public.py` — 公共子流程 (`pub_*`), 新建告警前先查能否复用
- `tools/flows/__init__.py` — 模块注册表 (`_MODULES` 顺序 = drawio 页序 = 索引导航序)
- `tools/gen_flow_library.py` — 生成入口, 新增告警**不改此文件**
- `tools/sop_parser.py` / `sop_graph_build.py` — SOP → 步骤图 解析与构建 (`tools/sop_graph/` 为产物)
- `tools/sop_diagnose.py` / `sop_wizard.py` / `sop_assistant.py` — 智能向导三步链路
- `tools/sop_expr.py` / `sop_expr_gen.py` — AI 表述缓存层 (试点): 缓存 overlay + 确定性校验器 + 批量生成 CLI; 只改写 actions 表述, 路由/结构字段不动, 缓存按原文 hash 键控 (SOP 数据变更自动失效回落原文)
- `FonsWeaver告警性能知识库/` — FW 知识库 (235 告警/165 性能/235 SOP/237 页流程图)
- `tools/sop_graph_fw/` — FW 步骤图 (sop_graph_build --sop-dir 产物)
- `CiTRANS600告警性能知识库/` — CT 知识库 (318 告警/178 性能/6 事件笔记/318 SOP/320 页流程图)
- `CiTRANSR800告警性能知识库/` — R800 知识库 (285 告警/196 性能/283 SOP/285 页流程图; 无事件章)
- `tools/sop_graph_r800/` — R800 步骤图 (sop_graph_build --all 产物)
- `tools/sop_graph_ct/` — CT 步骤图 + 三方合并后统一索引
- `tools/kb_registry.py` — **四库注册表** (OTN/FW/CT/R800 的 graph·md·drawio 目录与优先级; 引擎寻址/Web 定位/mermaid 路由单一事实源, 新增第五库先扩此表)
- `tools/ct_sop_gen.py` / `tools/ct_flow_gen.py` — CT 忠实转换器与流程图渲染 (改产物无效, 改源头重跑)
- `网管故障知识库/` — 网管侧故障流程图 (4 主题, 手工 drawio 即真相源, 设计规范图例在库内 01-流程图/)
- `tools/fw_*` — FW 并集/转换/渲染/索引合并工具链
- `tools/sop_audit.py` — 全分支逻辑审查 (--graph-dir 可指向 FW 图目录)
- `tools/sop_invariants.py` — 不变量门禁 (2026-08-21 六轮彻查口径固化: 合并块信号/物理子表/行号重复/跨子流程行跳/链混串/旧 id 残留/路由静默丢弃/markdown↔图行数/第3节小节归属/阴性空去向 + 过低过高子流程隔离走查(标题语义识别,68 个) + step_loc 联动; 2026-08-22 新增 G0 向导可达性(引擎真规则 BFS, 不可达=0, 现象入口调度族等设计使然走 REACH_WL 白名单附原因) + G1 空壳步骤 + G4 双库同名遮蔽; 已知豁免 WHITELIST/REACH_WL 表内附原因)
- `docs/Web全分支审计-20260816/` — 审计底账 (总报告/挂账清单/review_final_all.json 537+255 条问题明细/遍历器 walk.py), SOP 语义问题分类与修复史实依据

## 常用命令

```bash
# 生成/校验
python3 tools/gen_flow_library.py --force            # 全量重生成 (改 py 后; 先备份 drawio; 硬性校验六项: id重复/emoji/无效跳转/页名/边穿越/边方向冲突, 非零即失败)
python3 tools/gen_flow_library.py --update <key>...  # 只重生成指定页
python3 tools/check_edges.py                         # 深度遮挡检查 (四库同检: OTN/FW/CT/R800; --lib/--file 可指定子集)

# 手动改动管理
python3 tools/flowlib_diff.py            # 全量报告有改动的页 (只读; 退出码 1=有改动)
python3 tools/flowlib_diff.py <页key>    # 看指定页详细 diff
python3 tools/sync_from_drawio.py <页key|--all> [--dry]   # 手动改动导回 py
python3 tools/regen_safe.py [--dry|--strict]               # 安全重生成 (drawio 有手工改动时)

# 智能向导/审查 (SOP 数据变更后)
python3 tools/sop_graph_build.py --all   # OTN 图 + FW 图 + CT 图 + 三方索引合并 (一条命令)
# CiTRANS600 手册换版: build_kb --manual CT600-D05 --out _kb_data_ct.json → 生成笔记
#   → ct_sop_gen.py → sop_graph_build(CT循环) → ct_flow_gen.py → 双门槛
python3 tools/sop_audit.py --direct      # 全分支逻辑审查 (ERROR 归零)
python3 tools/sop_invariants.py          # 不变量门禁 (合并表/丢行/引用漂移/隔离走查/联动; CI 第 12 步)
python3 tools/sop_web.py                 # 告警故障处理系统 Web UI

# FonsWeaver 生成链
python3 tools/build_kb.py --manual 780B-C --out _kb_data_b.json   # 单手册解析
python3 tools/fw_merge_kb.py             # 三手册并集 → _kb_data_fw.json
python3 tools/generate_kb.py --manual FW-UNION --data _kb_data_fw.json
python3 tools/fw_sop_gen.py              # FW SOP (233 份)
python3 tools/fw_flow_gen.py             # FW 流程图集 (235 页)
```

## 校验门槛 (流程图改动后必须全 0)

本地 CI 一键全链: `bash tools/ci.sh` (语法→测试→重建→双门槛→**不变量**→产物一致性)。

1. **gen 内置校验**: `python3 tools/gen_flow_library.py --force` — 硬性门禁六项全量 (id重复/emoji/无效跳转/页名数字前缀/边穿越/边方向冲突), 任一项非零即失败
2. **check_edges.py**: A 边穿入源/目标节点、B 边共线重叠、C 标签压节点、X 边穿第三方节点 — 四类问题均须 0 (X 与 gen 内置校验同模型同口径; **2026-08-28 起四库同检** —— 注册表驱动, CI 第 9 步覆盖 OTN/FW/CT/R800 四个流程图集, 此前 FW/CT/R800 产物不在任何遮挡门禁内)
3. **sop_invariants.py 不变量门禁** (CI 第 12 步, SOP 数据变更后必跑): A1-A12 静态 (合并块/物理子表/行号/行跳/链混串/旧 id/路由丢弃/丢行/小节归属/空去向/行分支处置动作丢失) + B 过低过高隔离走查 + C step_loc 联动 + **G0/G1/G4** (向导可达性 BFS / 空壳步骤 / 同名遮蔽, 2026-08-22; **2026-08-27 起三库同检** —— _load_graphs 纳入 sop_graph_ct, 此前 CT 318 图不在任何门禁内; **2026-08-28 起四库同检** —— 纳入 sop_graph_r800; G1 扩展: 无分支无内容且无子步的纯空叶子同判空壳, 有直接子步的分组头放行; G4 扩为 OTN/FW/CT/R800 多库同名互斥), 全部 0 违例。误报源走 WHITELIST 显式豁免 (带原因), 重构对应 SOP 时删豁免项; 新增过低/过高子流程无需登记, 按标题语义自动纳入走查; **G0 白名单仅限「设计使然」(指针/变体步骤、现象入口调度族), 新增不可达步骤一律修数据、不得新增白名单**

## 提交规范

- 提交信息用中文, 风格参照 git log: 描述「做了什么 + 覆盖范围 + 校验结果」, 例如 `SOP 组4 光层诊断补充 16 份: ...; 组4 完成(16份覆盖30告警), 双链校验0缺失`。
- 不要把 PDF、`_kb_data.json`、`.agents/.claude/.zcode`、`__pycache__`、`llm_config.json` (LLM 密钥) 提交入库 (已在 `.gitignore`)。
