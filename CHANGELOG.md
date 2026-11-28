# Changelog

本文件按发布版本记录变更。版本号约定:
- `x.y.z` = 重大功能扩展.工程化/数据批次.缺陷修复 (Web 服务与 API 版本随之更新)
- 发布流程见 `deploy/README.md` 与 `tools/release.sh` (版本一致性检查 + 打 tag)

## 未发布 — 2026-08-28c (CiTRANS R800/R8000 第四库全链接入)

《CiTRANS R800 R8000 系列产品 告警与性能参考 中文 A02》(558 页, 285 告警 + 196 性能, 无事件章) 照 CT600 第三库工程模式接入为第四库, 七阶段各一 commit:
- **阶段0**: `docs/CiTRANSR800手册研究-适配评估.md` —— A02 与 D05 同 Arbortext 管线条目骨架逐字同构, build_kb 配置驱动接入成立不写新解析器; 撞码 240/285 常态化 (45 全新码 FLEXE 族 18 个)
- **阶段1**: `build_kb.py` 注册 `R800-A02` (alarm_ch=4/perf_ch=5、severity_tokens/subhead_variant、vault_layout=ct600、concept_chapters 1概述+3基本操作) + `R800_BIZ_EXTRA` 族表 (FLEXE/路由L3/交换主控等) + `biz_extra_tables` 通用表清单机制 (旧 `biz_extra=True` 键与 B08/FW/D05 行为逐字节不变); 解析对账 285+196 全成功
- **阶段2**: `generate_kb.py` MOC/README 生成器参数化 (display_name/product_line/concept_blurb/collision_note 经 CFG, 章号取配置, 事件行条件输出, 01-告警信号流章号动态化) —— CT 库重生成 830 md 与快照 diff 0 行零回归; R800 vault 490 md (285 告警/196 性能/4 信号流); 四方同名告警比对清单 (四库同码 45/三库 94/双库 102/R800 独有 44) + 数据抽查备案 (8 代表条目核验全过)
- **阶段3**: `tools/r800_sop_gen.py` (骨架复制 ct_sop_gen, 机制件复用 fw_sop_gen; 四库撞码 `-R800` 后缀 222 份) → 283 份 SOP (跳过 2 个无需处理型 PTP_TEST/VS_L)
- **阶段4**: `sop_graph_build --all` 加 R800 循环; R800 步骤图 283 图/1121 步骤/3504 分支未解析 0 悬空 0; `tools/r800_flow_gen.py` → 图集 285 页 (页名 `R800-{code}-主流程`)
- **阶段5**: `fw_integrate_index.py` 库表化四方合并 (682 告警码/1050 SOP/多库同码 303, 覆盖序 OTN>FW>CT>R800; 首跑 449 系 OTN 输入被旧三方合并产物污染的虚高值, CI 全量重建后定版 303); `kb_registry` LIBS 追加 R800; `sop_invariants` 四库同检 + report_auto_endok lib 归桶修正 (CT 此前误归 OTN 桶); G0 首跑 4 违例 (A02 无显式续步条件步骤只产终态分支成向导黑洞) 修源头——r800_sop_gen 补 `[结构推进]` 分支 (多分段段末步除外防跨段漏接), 复检归零
- **阶段6**: 周边工具注册表化收尾——sop_diagnose `R800_LAYER_ANCHOR` (1.5 抑制关系为位图不转录 SUPPRESSION)、flow_mermaid `_graph_for_sop`/`_sop_has_step` 改走 registry (修漏 CT 目录旧坑)、sop_web OTN 字面分支消掉、sop_netops_extract R800 清单 (docs/网管接口需求清单-R800.md)、readme_stats 四库行、ci.sh 五处、selftest_walk 默认四库; tests +9 (test_r800_sop_gen 6 + sop_api 四库候选 + flow_mermaid TestStepLocR800)
- **校验**: 双门槛归零 (sop_audit --direct 1050 SOP ERROR 0/WARN 0; sop_invariants 四库全绿, R800 自动END_OK 15.5% 监控基线内); README 规模表/stats 单一来源更新

## 未发布 — 2026-08-28b (向导行交互 UX 三点打磨: OTU_LOF 4-E 轨迹复查产出)

用户走 OTU_LOF 多波现象1 全链后提出的三个体验点, 全部引擎侧修复 + 回归测试锁定:
- **重复执行动作提示**: 行内处置动作回检仍存在后再选同动作, 选项带「已执行 N 次仍存在；若复查仍不满足，建议改选『是 → 第 3 项』」——计数按 (子流程, 行, 动作) 跟踪, 指名当前视图的真实推进出口, 防无限重复执行
- **分流卡防呆标注**: 经行分支负向条件 (仍存在/未消除) 离开的子流程, 回到多波/现象分流卡时其入口选项带「（已排查·未消除）」(正向出口如「正常 → 返回主流程」不标), 引导改选其他现象
- **行推进应答词分型**: 纯检查/无条件推进行 (分支「→ 下一步判断」) 的默认出口由「仍存在 → 第 N 项」改为「本项完成 → 第 N 项」; 行分支含负向极性或行内有处置动作时保持「仍存在」
- 测试 +4 (TestRowUxAnnotations); AGENTS 规则 10-5 契约同步; 走查复验三库 A1/A2/A3 保持全零 (OTN 视图 1800/分支 4593)

## 未发布 — 2026-08-28 (全量分支走查 selftest + 语义缺陷归零批次)

### selftest 式全量分支走查器 (tools/selftest_walk.py + selftest_scan_semantics.py)
- 三库 767 SOP 全告警×全去重分支 BFS 走查, 每条分支经 WizardEngine 真实 answer() 推进到 endcase/终态: 最终 OTN 218份/1787唯一视图/4517边, FW 233份/993视图/2058边, CT 316份/1182视图/2601边, 无超预算
- 语义扫描口径: A1 空动作卡 / A2 裸结果确认→空壳配对 / A3 无动词 action 分支; 修复后三库 A1/A2/A3 全部归零 (OTN 起点 A1=53/A2=16/A3=18, 其中大量为跨SOP标签错标假阳性)
- 走查器自身缺陷修复: 跨 SOP 跳转后视图归属按引擎链最内层 (eng.active()) 如实标注, 此前一律挂会话 SOP 标签产生幻影状态

### 引擎/解析器设计缺陷修复 (走查发现, 全部回归闭环)
- **容器步组直通** (sop_wizard._is_group 放开 risk 限制): 「4-A 本端排查【下站·高危】」类分层容器步此前渲染零上下文空卡, 现引擎组直通+分组横幅 (OTN 25 个容器步, RLOS/LINK_DOWN/FEC 等家族); 配套 parse_sop 孤儿正文分型 (_prose 标记, 有子步回空/叶子保留)
- **孤儿正文兜底** (sop_parser.parse_step): 无标签行步骤的引语/自由要点此前整段丢弃 (GFP_RDI 4-1/单盘脱管 4-C 编排链等 14 步零上下文), 现收为操作内容; 散文不派生分支 (防「→售后」误归一 END_ESCALATE/[[CC]] 误判跨SOP)
- **标签行括注容忍** (BULLET_RE): 「操作内容（原文分两级…）：」词后括注此前致整组标签行丢失 (9 份 SOP 10 行, FEC_C_SD/GFP_LFD/IOP_HIGH_LOW 等), 现正确采集; 空值行不再产空动作条目
- **步骤级表格下发** (sop_wizard 视图 + sop_web stepHtml 渲染): 告警→操作映射表此前解析收藏但向导卡不渲染 (LOOP 族 4-2 复位/更换机盘等), 现表格入卡
- **跨 SOP 上下文跟随** (sop_api sop_meta + sop_web S.sop/S.alarm/rootSop + 步骤卡「已转入」条): 跳转后前端仍按原告警定位流程图/无任何提示, 现右侧流程图与上下文条跟随真实 SOP, 返回父层自动还原
- **CT 多分段段首错位** (ct_sop_gen): 分流首步分支按段内 parse 步数累加游标, 升级步过滤后实际位次前移 → AU_AIS/AU_LOP/MS_SD/MS_SES 线路盘段首全部错一位成孤岛 (G0 三库纳管后抓到); 现按 main_steps 枚举位次推导
- **ct_sop_gen P1 批** (评审子代理): 非连续编号行并入内容不再丢行 (P1-2, 实测嵌套 1) 子枚举消失); 悬空跨段 ➔步骤N 去箭头化不参与路由 (P1-3, 防 resolve_gotos 全局坐标系误配) + 生成期计数告警
- **数据修复**: 单盘脱管 4-C/4-D 头部补【·高危】(散文高危链 G3 联动); MS_LIMIT 4-B-3 注记行移出分支子项 (子代理裁决唯一真缺陷, A3 6→0)

### 门禁/评审强化
- **sop_invariants 三库纳管** (评审 P0): _load_graphs 纳入 sop_graph_ct —— 此前 CT 318 图完全不在 G0/G3/G4 等任何门禁内; G4 扩为 OTN/FW/CT 三库同名互斥; G1 扩展拦截无分支纯空叶子
- **引擎 peek 子引擎委托 + active() 访问器**: 跨 SOP 子引擎活动期外层 peek 不再返回外层旧步骤 (会话恢复/走查器场景)
- **_make_child 经 load_sop 三库寻址** (评审 P1-5): 跨 SOP goto 引用 FW/CT 图 id 不再误报未找到
- 评审子代理 P2 项: sop_web._sop_info 重复赋值清理; sop_wizard _GRAPH_FW_DIR 死变量删除; 其余 P2 (build_kb 章头正则泄漏面/ct_flow_gen 双读等) 备案后续跟进

### 回归证据
- sop_graph_build --all 三库校验通过 (未解析 0/悬空 0); sop_audit --direct 767 SOP ERROR 0/WARN 0; sop_invariants 三库全绿; pytest 163 全过; ci.sh 全链绿
- 页面自测 ?selftest=1 与 ?selftest=escalate 双 ok (body.dataset.selftest); API 实测 CSF→RLOS 跨 SOP 跳转 sop_meta 正确切换、容器步直通后落 RLOS 4-A-1
- 子代理裁决: 剩余 A3 全部为扫描器词表盲区 (计算/补偿/回检/进入 已补词), 无真实语义缺陷残留

## 未发布 — 2026-08-27 (CiTRANS 600 D05 手册接入: 独立第三库全链)

### 新库落盘（FW 式数据驱动全自动链, 8 阶段分批提交）
- 解析器: build_kb MANUALS 注册 `CT600-D05`(alarm_ch=6/event_ch=7/perf_ch=8); 四项手册级开关(subhead_variant 处理步骤后缀变体归一多段合并/severity_tokens 多级提取含「通信中断」原印级别与家族条目一条多级/biz_extra 业务类型族表 SPN·L3·CES 等 其他桶360→44/normalize_entry_name_ws 斜杠四合一命名) —— 老手册走逐字节等价 legacy 分支(git stash 基线 cmp 一致)
- 笔记库: generate_kb 库目录改 MANUALS.vault 映射注册表; ct600 布局(概念章配置/A缩略语表格化/B-MTN开销简介/07-事件处理独立目录/专属 MOC+README); 落盘 `CiTRANS600告警性能知识库/` 共 514 笔记(告警318+事件6+性能178+概念4+信号流4+附录2)
- SOP/流程图: ct_sop_gen 忠实转换 316 份(D05 多分段【处理步骤-支路盘/-线路盘】跨段全局重编号+段内➔步骤N重映射, 嵌套 1) 子枚举顺序守卫, 三库撞码 -CT 后缀45份防遮蔽); ct_flow_gen 图集 318 页(跳转零失配)
- 撞码决策门: docs/CiTRANS600同名告警比对清单.md —— CT318码 ∩OTN94/∩FW116/三库同码53/独有161, 决策三库存并列不改名
- 手册研究/抽查备案: docs/CiTRANS600手册研究-适配评估.md + docs/CiTRANS600数据抽查备案.md

### Web/向导三库化（二元枚举 → 注册表）
- 新建 tools/kb_registry.py(OTN>FW>CT 单一事实源: graph/md 目录、drawio 真相源、页名前缀); sop_wizard.load_sop 覆盖优先+注册表回退(--graph-dir 注入兼容), 根因修复审计 FileNotFoundError; sop_api._sop_lib 多库斜杠串; sop_web._sop_info 图所在库定位正文+精确同名优先(修 CT 图挂 OTN 正文的错配); sop_diagnose 增 CT_LAYER_ANCHOR(MTN/CES/ISIS 族→锚点层); flow_mermaid 全面多库化(_lib_graphs/_lib_drawio_pages/_lib_alarm_pages/pseudo(prefix)/<告警>-CT 路由/loc.lib 字段); fw_integrate_index 三方合并(severity 序 OTN>FW>CT, stats{otn,fw,ct,merged} 读扁平兼容包裹防二次运行 KeyError); readme_stats STATS 表三列扩展

### 门禁收编
- SEV_VOCAB/sop_parser.SEVERITY_ORDER 增「通信中断」—— D05 属性表原印级别值(CARD_ABSENT/COMFAIL/MCOMFAIL/NECOMFAIL 4 条), 忠实收录不归级改写(备案抽查文档 §二)

### 校验
- build --all 三链未解析0/悬空0(218+233+316=767); 合并索引 640 告警/767 SOP/205 多库同码; audit --direct ERROR 0/WARN 0; invariants 全绿(G0-G7 含 G7 收编后0违例); pytest 156 全过(test_sop_api 双库断言扩三库契约); readme_stats 一致; B08/FW 两库产物对干净基线逐字节回归通过(阶段1/2 各设快照门); 浏览器实跑 ?selftest=1 ok + escalate ok; healthz sops=767/alarms=640; CT 向导 AU_AIS choice3 END_OK 终态闭环, /api/flow lib=CT 渲染正常

## 未发布 — 2026-08-22 (P1/P2 数据准确性批次: 挂账语义清洗 / G3·G5·G7 门禁 / 表述净化)

### P1 语义清洗 (挂账中危, 全部对照手册笔记修复)
- ODU_AIS 4-A「仍存在」改进步骤 4-C(查维护信号下插), 不再越过原文步骤4直接升级; SW_FAIL 4-2 双去向拆三行(消除→验证/仍存在→4-1 重新分流/再仍存在→升级), 消除标签-去向-回检矛盾
- K1K2_MISMATCH 3.2 修正: 「OLP 盘故障」→步骤 4-2 换盘(原误指 4-3 升级跳过换盘); 「无误码」→4-1 承载 OLP 状态检查; FLEXO_LOM 4-2 分支按过低/过高极性锚定 IOP_LOW/IOP_HIGH(原两选项同为「不正常」)
- SHUT_DOWN_48V 4-A 补「存在 POWER_LOW/HIGH_48V → 转入对应 SOP」跨SOP分支(原文「优先处理此类告警」落空); MSIM 3.2 删不可路由占位行(原文无配置核查分支)
- 引擎 SM_TIM 修复: _sub_view IOP token 搜索越界 —— 子流程目标非 IOP 族时(如 SM_BIP8_SD)行文引用 IOP_LOW 会把逃脱口错标, 现仅当 sub_alarm 本身是 IOP 族才做行段区分
- AU_LOP 4-A-1 误码类告警表补行级 to_sop(「上报该告警 → 转入 [[RS_SD]] 处理」, 规则 6b 行级引用), 消 RS_SD 条件错位
- FEC_C_SD / FEC_D_SD 补 6.1/6.2 验证清单与 7.2 售后交接清单(原为空)
- 挂账核验: BAK_5V_FAIL/POWERALM/POWER_MODULE_INPUT_FAIL 高危、ETH_RDI END_NOP、PK_LOS/CRC_ERR 过高分支等 ≈15 条经引擎实跑确认已被先前轮次消解(清单原样保留未销号)

### P1 新增门禁 (sop_invariants 常驻)
- G3 高危语义漏标: 动作含高危动词(换盘/环回/拔插/光缆抢修, 与 flowlib HIGH_RISK_RULES 同源)但 risk=False = 0 违例(wrapper 步白名单 2 条附原因)
- G5 分支边渲染覆盖: 可达步骤每条非 yn 分支必须产出引擎选项(拦解析/引擎层静默丢边, 与 G0 可达性互补)
- G7 severity 索引完整性: 值必须落受控词表(空值=数据损坏 ERROR); 缺键数 ≤ 基线 48(全部为 B08/FW 手册原文未标注, A2 清单备案; 新增告警必须带级别)

### P2 表述净化 (忠实转换, 不编造)
- 解析器全等分支去重: 同 cond 同去向/同动作(链尾多写/双向环回同尾)合并为单选项, 同 cond 异去向保留 —— 消 ODU_LOF/ODU_LOM 4-E-A、OSC_BER 4-B-1、LASER_TF 4-A 共 5 组重复选项; 新增回归测试 2 项(全等去重/异去向保留)
- ack 伪条件清零: 「继续/完成后」占位选项 36→0 —— FW 生成器无条件句兜底改中性执行确认「已按操作内容执行」(P0 描述性条件修复顺带消解 19, 本轮清零余 17+OTN 3), 不声称任何观察结果
- FW 生成器 PDF 页眉行内残片清洗: 「(自动交换光网络节点设备)告警与性能参考」拼入正文行中部的残片剔除(整行页眉删除逻辑保留并收紧为仅整行匹配, 防误删含正文长行)
- 自动 END_OK 出口占比监控(INFO 非门禁): OTN 25.1% / FW 8.1%(基线 OTN≈31%), 无回检背书出口占比上升时评审关注

### 挂账销号机制
- 挂账清单头部新增「销号状态」块: 本轮已修条目逐类列出(引擎实跑核验), 剩余 open 三分类 —— 边覆盖类由 G0/G5 门禁接管、FW 忠实转换类待手册换版、语义缺口类待 [运维补充] 人工补写

### 校验
- build --all 未解析0/悬空0; audit --direct 与 HTTP 双模式 451 SOP ERROR 0/WARN 0; invariants(A1-A11+G0/G1/G3/G4/G5/G7)全绿; 156 测试全过(新增2); sop_lint 双库 ERROR 0; readme_stats 一致; flowlib_diff 0 漂移; FW 图集幂等重生成(边标签「继续」→真实条件)

## 未发布 — 2026-08-22 (P0 数据准确性批次: 不可达链 / 高危归一 / G 门禁)

### S1 向导不可达链清零 (引擎真规则可达性)
- 修复模式 A「链尾提前升级」: FW 生成器 fw_sop_gen 无极性多 goto 退化「继续」后被 keep-first 规则丢弃第二条分发边
  (TF 原文步骤3「部分接口→步骤7」丢失, 4-G..4-K 含 2 个高危换盘步整链不可达 = 过早升级);
  多 goto 改用子句描述性条件并保留互异边 (+PDF 噪声前缀清洗), 重跑 FW 生成链 (22 份 SOP 分支更忠实原文, FW 引擎真规则不可达 1→0)
- 修复模式 B「孤儿步骤」(9 份 OTN SOP 数据修复, 全部对照原文/自身说明, 无编造):
  FP_RP_LASER_OFF 4-A 补「仍存在→4-B 告警链」边(原文步骤2); ADC_ALM 删「### 4-D 流程图对应」伪步骤;
  OTU_AIS 4-A/4-B 两路已排查改汇聚到 4-C(原文步骤4); SWR 3.2 拆行补 P_TO_W/W_TO_P→4-2 入口;
  RS_LOF 3.2 修复坏表格行补「线路接口盘→4-E-A」入口; OSC_BER 4-A-3-b/4-B-3 备注升标准步骤标签;
  PM_BEI 4-A 补逐项 goto 入口(规则6b wrapper 断头); TCMi 4-E 补「进入子流程 4-E-1」入口; 单盘脱管 4-G 补标准标签
- OTN 不可达 19 份→11 份 (余 11 份为设计使然: 3 个指针/变体步骤 + 8 个现象入口调度族, 见 G0 白名单附原因)

### S2 高危三通道归一 + Web 强制二次确认
- sop_wizard._sub_view: 子流程行 risk 并入 position「下站·高危」通道 (15 行高危曾只标 position 不渲染, 如 MS_RDI 换告警机盘)
- sop_web: 高危步骤未勾选「已知晓风险并获授权」前禁用全部选项按钮 (原仅视觉红框无强制确认); 自测脚本 __riskAck 代确认
- 新增引擎回归测试 test_subflow_row_risk_from_position (154 项全过)

### G 门禁 (sop_invariants 常驻, CI 拦截回潮)
- G0 向导可达性: 引擎真实规则 BFS (重放 answer, 含 action 回检/子流程行/链尾/组直通), 不可达步骤/子流行 = 0 违例;
  REACH_WL 白名单 11 份设计使然豁免(附原因, 重构对应 SOP 时删除)
- G1 空壳步骤: 有分支但无操作内容且无判断标准 = 0 (OSC_BER 4-B-3 已修)
- G4 双库同名遮蔽: OTN/FW sop_id 交集 = 0
- 校验: sop_graph_build --all 未解析0/悬空0; sop_audit --direct 451 SOP ERROR 0/WARN 0; invariants 全绿; 154 测试全过;
  sop_lint 双库 ERROR 0; flowlib_diff 0 漂移 (OTN drawio 未动); js_check 全过

## v1.1.0 — 2026-08-16 (工程化批次)

### 工程化基线 (P0)
- 依赖声明: pyproject.toml / requirements(.dev).txt (Python 3.9+, 运行时零依赖, PDF 链 PyMuPDF)
- 测试套件 85 项 (stdlib unittest): parser/向导引擎/诊断/flowlib/API 契约/HTTP 集成
- CI 流水线 14 步 (linux + windows 矩阵): 测试/lint/JS 语法/双门槛/产物一致性/密钥扫描; 本地 tools/ci.sh / ci.bat 同链
- 门禁退出码: gen 内置校验六项全量 (id重复/emoji/无效跳转/页名/边穿越/边方向冲突), sop_audit --ci, check_edges 四类 (A/B/C/X)
- Web 生产加固: --token Bearer 认证、请求体 1MB 上限、回环豁免限流、/healthz、会话 30 分钟 TTL、结构化访问日志
- 部署模板 deploy/ (systemd + Dockerfile + Windows 指引)

### Windows 适配
- 文件名/编码/路径全量审计通过; sync_from_drawio 显式 UTF-8; .gitattributes LF 归一; tools/ci.bat; CI windows-latest 矩阵

### P1 数据治理与接口工程
- flow_pages 白名单清洗 (节点文字污染 211→0); severity 受控词表 (紧急/主要/次要/提示/未标注, 重要→主要 别名, 覆盖 446/481);
- sop_lint 校验器 (ERROR/WARN/INFO 分级, --report 导出); stats.json 单一规模来源; lookup 归一键预计算 (O(1) 查找)
- 稳定错误码 9 枚举 + docs/api/openapi.json (OpenAPI 3) + /api/docs 查看页; 向导终态审计日志 (SOP_AUDIT_LOG, CLI/API 双路径)
- pre-commit/pre-push 门禁 + CODEOWNERS; MON1～6 成为正式告警键 (索引 480→481)

### B 组布局清理
- 边穿越第三方节点 43→0、边方向冲突 17→0 (26 个 builder 修复); check_edges 修复两处正则笔误并新增 X 类检查;
- gen 内置校验「边穿越/边方向冲突」恢复硬性门禁

### A3 + C 组
- 171 份 SOP「流程图对应」源数据清理 (页 key 换标准页签名); ETH_LCK/PTP_TEST 节编号归一;
- 67 份 OTN SOP 告警级别按笔记权威回填; docs/A2-告警级别补全清单.md (33 项待人工对照 PDF)
- 前端 severity 徽章/级别覆盖/版本号/错误码提示; esprima 页面 JS 语法检查; README 规模表由 stats.json 自动生成

## v1.0.0 — 2026-08-15 (初始系统)

- 告警与性能知识库 (OTN 328 告警/191 性能 + FonsWeaver 235 告警/165 性能)
- 流程图集 OTN 286 页 + FW 235 页 (py 真相源 + flowlib_diff/sync_from_drawio/regen_safe 三件套)
- SOP 448 份 → 步骤图 → 统一索引 (480 告警) → 确定性向导引擎 (WizardEngine)
- Web 告警故障处理系统 (诊断→向导→报告) 与 sop_audit 全分支审查 (ERROR 0 基线)
- 网管接口需求清单 (1298 条 / 987 能力)
