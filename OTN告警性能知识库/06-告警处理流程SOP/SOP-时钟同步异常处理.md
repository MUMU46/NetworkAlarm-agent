---
告警代码: MCLK_FAIL 等(时钟/同步大类)
告警名称: 时钟/同步异常处理
所属层次: 时钟/同步层(频率同步 + 时间同步)
源文档章节: 6.1/6.13/6.14/6.26/6.142/6.159/6.169/6.235/6.239-6.251/6.263/6.272/6.273/6.309/6.310
告警级别: 混合(紧急/主要/次要/提示)
适用产品: 烽火 OTN/POTN 系列产品
SOP版本: v1.0
tags: [SOP, 告警处理, 时钟, 同步, PTP, 频率, 时间]
---

# 时钟/同步异常处理 SOP（症状驱动诊断总入口）

> 本 SOP 是时钟/同步类告警（26 个）的症状驱动总入口，结构与 [[SOP-单盘异常光模块激光器处理]] 一致（同模板）。
> 内容全部源自《OTNPOTN 系列产品 告警与性能参考 B08》各章节原文；运维推断以「运维补充」标注，不编造。

---

## 0. 文档使用说明

- **操作位置标签**：每步标注【网管】（远程网管操作）或【下站】（现场操作）。
- **可追溯标记**：`[原文 6.X]` 对应原文章节；`[运维补充]` 为运维经验。
- **流程图对应**：每节末尾标注 告警处理流程图集.drawio 对应页面，便于双向完善。
- **高危操作**：插拔/更换时钟盘/机盘中断业务，标注「高危」。

---

## 1. 时钟/同步概述

### 1.1 含义与触发机制

本大类覆盖时钟/同步域 26 个告警，按性质分四类：

| 类别 | 告警（章节） | 触发机制 |
|---|---|---|
| 频率同步-时钟盘/系统时钟 | MCLK_FAIL(6.142)、SCLK_FAIL(6.273)、CLKIN_LOS(6.26)、SCK_LOS(6.272)、REF_SWITCH(6.263)、OOCR(6.169) | 网管盘收不到主/备时钟盘信号、机盘收不到 CCU 8K 时钟、光口系统时钟丢失、参考源切换、锁定源频率超限 |
| 时间同步-时间服务器/TOD 接口 | 1PPS_LOS(6.1)、PPS_ALM(6.235)、TOD_LOS(6.310)、TOD_CRC_ERR(6.309)、BMC_LOS(6.13)、BMC_SW(6.14) | TOD 接口秒脉冲丢失/异常、日时间丢失/校验错、外部时间源丢失、时间同步路径切换 |
| 网管校时 | NTPCLOCK_LIMIT(6.159) | 网元时间与网管时间差值越限 |
| PTP 时间同步（IEEE 1588v2） | PTP_LOS(6.247)、PTP_LOS_SYNC_PACKET(6.250)、PTP_LOS_ANNOUNCE_PACKET(6.248)、PTP_LOS_DELAY_RESP_PACKET(6.249)、PTP_CLOCK_UNLOCK(6.244)、PTP_ALM(6.241)、PTP_CLK_ALM(6.242)、PTP_INPUT_DEGRADATION(6.246)、PTP_1PPS_TOD_INPUT_DEGRADATION(6.239)、PTP_1PPS_TOD_INPUT_LOS(6.240)、PTP_GM_CLOCK_SWITCH(6.245)、PTP_CLOCK_STATUS_SWITCH(6.243)、PTP_TEST(6.251) | PTP 时钟信号/报文丢失、时间失锁、时间/频率同步异常、输入劣化、GM/状态切换、测试模式 |

> 源:各告警笔记含义章节。

### 1.2 对系统的影响

- **频率同步类**：MCLK_FAIL 伴随 SCLK_FAIL 时系统时钟信号**均丢失，数分钟后将造成全部业务中断** `[原文 6.142]`；CLKIN_LOS 主备 CCU 时钟均中断业务维持数分钟后中断；OOCR 长期保持状态运行产生丢包和误码；REF_SWITCH 新时钟源质量下降导致指针调整产生少量误码。
- **时间输入类**：影响时间同步（1PPS_LOS/BMC_LOS）或时间同步稳定性（PPS_ALM/TOD_LOS/TOD_CRC_ERR）。
- **网管校时**：影响系统长期稳定运行。
- **PTP 类**：精确时间同步信号丢失（PTP_LOS）、时间同步稳定（PTP_ALM）、GM 倒换引起整个时钟域倒换（PTP_GM_CLOCK_SWITCH）；PTP_TEST 对系统无影响。

### 1.3 告警级别

混合：紧急（1PPS_LOS/OOCR/PTP_LOS/PTP_CLOCK_UNLOCK/PTP_1PPS_TOD_INPUT_LOS）、主要（PPS_ALM/SCK_LOS/TOD_LOS/TOD_CRC_ERR/PTP_CLK_ALM/PTP_INPUT_DEGRADATION/PTP_1PPS_TOD_INPUT_DEGRADATION/报文丢失三兄弟）、次要（NTPCLOCK_LIMIT/PTP_ALM）、提示（BMC_LOS/BMC_SW/REF_SWITCH/SCLK_FAIL/PTP_GM_CLOCK_SWITCH/PTP_CLOCK_STATUS_SWITCH/PTP_TEST）；MCLK_FAIL/CLKIN_LOS 原文未标注级别。

### 1.4 排查原理（时钟同步链路）

设备时钟体系分频率同步（时钟盘/CCU 分配 8K 系统时钟、外时钟参考源）与时间同步（PTP/1PPS+TOD/外部时间服务器）两个域。排查顺序：**伴随告警优先排除**（MCLK+SCLK 同现→系统时钟全丢最高优先；PTP_LOS 伴随 RLOS→线路故障优先；PTP_CLOCK_UNLOCK 伴随报文丢失→报文丢失为根因；REF_SWITCH 伴随 OOCR→外时钟劣化为根因）→ 外部源/配置类排查（时间服务器、外时钟源参数、PTP 端口配置、报文超时配置、校时设置）→ 硬件复位/插拔 → 更换时钟盘/机盘 → 售后。

### 1.5 可能原因（按检查类别分组）`[原文]`

- 时钟盘类：主用时钟盘未插/故障/槽位故障（MCLK_FAIL）、备用时钟盘故障（SCLK_FAIL）、机盘时钟模块故障（SCK_LOS/OOCR）。
- 外部源/线缆类：时间服务器工作状态异常（1PPS_LOS/PPS_ALM）、未发送时间信号（TOD_LOS）、外部时间源异常（BMC_LOS）、上游未输出 1PPS/TOD（PTP_1PPS_TOD_INPUT_LOS）、传输线缆故障。
- 配置类：外时钟源参数配置错误（OOCR）、TOD 校验方式配置错误（TOD_CRC_ERR）、PTP 功能未开启/工作模式 Master-Slave 不对应（PTP_LOS）、报文超时系数/检测时间配置不合理、线路引入不固定时延（PTP_CLOCK_STATUS_SWITCH）、网元网管时间差越限（NTPCLOCK_LIMIT）。
- 切换/状态类：时间源切换、时间同步路径切换（BMC_SW）、GM 时钟源规划改变（PTP_GM_CLOCK_SWITCH）、时间状态跟踪/非跟踪切换（PTP_CLOCK_STATUS_SWITCH）。
- 上游质量类：上游输出时钟等级低于质量等级门限（PTP_INPUT_DEGRADATION）、秒脉冲状态低于门限（PTP_1PPS_TOD_INPUT_DEGRADATION）。
- 测试态：系统正在进行时间同步测试（PTP_TEST，无需处理）。

---

## 2. 排查前准备

### 2.1 权限与信息准备【网管】

- [ ] 网管查看权限（告警查询 + 时钟配置/校时操作权限）
- [ ] 明确告警网元/机盘/槽位/定位信息，确认告警域（频率同步/时间输入/PTP）
- [ ] 网管盘与时钟盘对应关系（原文表 6-5：FONST 5000=EMVU+CAIF1/CAIF2、FONST 4000=EMU+XCU2、FONST 3000=EMU+XCU、FONST 1000=EMU 集成、WDM=EMU+PWR(2933289)）`[原文 6.142]`

### 2.2 现场工具清单【下站】`[运维补充]`

- [ ] 备件：与在用型号一致的时钟盘/机盘、时间源信号线
- [ ] 防静电手环、机盘插拔工具

### 2.3 注意事项【高危】`[运维补充]`

- 插拔/更换时钟盘/机盘中断业务，下站前确认授权并通知业务方。
- MCLK_FAIL 伴随 SCLK_FAIL 时系统时钟信号均丢失，数分钟内将全部业务中断，须最高优先处理 `[原文 6.142]`。

---

## 3. 第一步：告警定位与初步判断【网管】

### 3.1 确认告警现象与范围

1. 【网管】登录网管，在当前告警列表中确认告警代码，对应四大类：
   - 频率同步类（MCLK/SCLK/CLKIN/SCK_LOS/REF_SWITCH/OOCR）
   - 时间输入类（1PPS_LOS/PPS_ALM/TOD_LOS/TOD_CRC_ERR/BMC_LOS/BMC_SW）
   - 网管校时类（NTPCLOCK_LIMIT）
   - PTP 类（PTP_*）
2. 【网管】确认告警范围：单盘级还是多盘/多网元并发；是否伴随其他告警（见 4-B 降噪）。

### 3.2 第一分叉判断：告警域

| 现象 | 判定 | 去向 |
|---|---|---|
| 时钟盘失效/系统时钟丢失/参考源切换/频率超限 | 频率同步类 | → 步骤 4-C 分发 |
| 秒脉冲/日时间/时间源丢失异常/网管校时 | 时间输入类 | → 步骤 4-D 分发 |
| PTP 信号/报文/锁定/劣化/切换/测试 | PTP 类 | → 步骤 4-E 分发 |

### 3.3 记录告警清单

【网管】记录告警名、级别、网元/机盘/槽位、上报时间；重点记录伴随告警组合（MCLK_FAIL+SCLK_FAIL、PTP_LOS+RLOS、PTP_CLOCK_UNLOCK+报文丢失、REF_SWITCH+OOCR）。

---

## 4. 核心排查流程

### 步骤 4-A：确认范围【网管】 `[运维补充]`

- 操作内容：确认告警影响范围（单盘/多盘/多网元）与告警域。
- 分支：频率同步 → 4-C；时间输入 → 4-D；PTP → 4-E。
- **流程图对应**：`时钟/同步排查-总入口`「确认告警类别与范围」节点。

### 步骤 4-B：告警收集与降噪【网管】 `[原文 各笔记联动]`

- 操作内容：
  1. 按网元/机盘归类告警，标记域（频率/时间输入/PTP）与并发组合。
  2. 判断伴随告警（优先处理根因）：
     - **MCLK_FAIL 伴随 SCLK_FAIL**：主备时钟信号均丢失，数分钟内全部业务中断，最高优先 `[原文 6.142]`。
     - **PTP_LOS 伴随 RLOS**：链路信号中断为根因，先参照 RLOS 处理 `[原文 6.247]`。
     - **PTP_CLOCK_UNLOCK 伴随报文丢失（SYNC/ANNOUNCE 等）**：报文丢失为根因，先处理报文丢失 `[运维补充]`。
     - **REF_SWITCH 伴随 OOCR**：外时钟源频率超限导致参考源切换，先处理 OOCR `[运维补充]`。
  3. 判断切换/测试态嫌疑（时间同步路径切换是否正常需求、GM 时钟源规划是否改变、是否处于时间同步测试模式）。
- **流程图对应**：`时钟/同步排查-告警收集与降噪`（page_cs_denoise）。

### 步骤 4-C：频率同步类分发【网管 + 下站】 `[原文 6.X]`

按告警进入对应独立 SOP/流程页：

- 时钟盘失效：`MCLK_FAIL/SCLK_FAIL-主流程`（插拔/更换时钟盘）、`CLKIN_LOS-主流程`（已有页：多盘→CCU 盘/槽位、单盘→机盘/槽位）
- 系统时钟/参考源：`SCK_LOS-主流程`（硬复位/插拔→查对端时钟输出→换盘）、`REF_SWITCH-主流程`（修复原参考源→换盘）、`OOCR-主流程`（外时钟源参数→频率→换盘）

### 步骤 4-D：时间输入类分发【网管 + 下站】 `[原文 6.X]`

- `PPS_ALM/1PPS_LOS-主流程`（公共-时间服务器检查→换盘）
- `TOD_LOS/TOD_CRC_ERR-主流程`（服务器发送/校验配置→信号线→换盘）
- `BMC_LOS-主流程`（外部时间源→输入电缆→换盘）、`BMC_SW-主流程`（正常需求判断→非需转 BMC_LOS）
- `NTPCLOCK_LIMIT-主流程`（网管「配置→校时→自动校时」）

### 步骤 4-E：PTP 类分发【网管 + 下站】 `[原文 6.X]`

- 端口/报文丢失：`PTP_LOS-主流程`（RLOS→PTP 功能→Master/Slave→换本对端线路接口盘→换本端机盘）、`PTP_LOS_SYNC/ANNOUNCE/DELAY_RESP-主流程`（上游发送→端口连接→超时配置→换盘）、`PTP_CLOCK_UNLOCK-主流程`（线路连接及 Master 节点→换盘）
- 质量劣化/同步异常：`PTP_INPUT_DEGRADATION/1PPS_TOD_DEGRADATION-主流程`（Master 锁定/更换输入时间源）、`PTP_ALM/PTP_CLK_ALM-主流程`（外接时钟源状态→频率锁定→换盘）
- 输入丢失：`PTP_1PPS_TOD_INPUT_LOS-主流程`（上游输出→传输线缆→接口→换盘）
- 状态切换/测试：`PTP_GM_CLOCK_SWITCH-主流程`（规划改变自动消除/网线光纤→换盘）、`PTP_CLOCK_STATUS_SWITCH-主流程`（线路时钟配置）、`PTP_TEST-主流程`（无需处理）

### 步骤 4-F：处理后回检【网管】

- 操作内容：对照各告警页的「告警消除?」判断逐级回检。
- 分支：消除 → 第 6 节验证；未消除 → 进入下一动作或第 7 节升级兜底。

---

## 5. 公共子流程

### 5.1 公共-时间服务器检查（pub_timesrv）`[原文 6.1/6.235/6.310/6.240 步骤 2]`

进入（时间输入类告警）→ 检查时间服务器工作状态/输出是否正常 → 异常则对时间服务器进行维护或更换 → 返回调用方。被 `PPS_ALM/1PPS_LOS-主流程`、`TOD_LOS/TOD_CRC_ERR-主流程`、`PTP_1PPS_TOD_INPUT_LOS-主流程` 复用。

### 5.2 复用已有页面

- `RLOS-主流程`（PTP_LOS 伴随 RLOS 时跳转，已有页）
- `BMC_LOS-主流程`（BMC_SW 非正常需求时跳转，本批新建）

---

## 6. 告警消除验证

### 6.1 告警回检【网管】

- [ ] 【网管】当前告警列表中无该告警。
- [ ] `[运维补充]` 关联伴随告警（MCLK/SCLK、RLOS、报文丢失、OOCR 等）一并确认消除。

### 6.2 恢复确认【网管】

- [ ] 【网管】时钟/时间同步状态恢复正常（跟踪状态、锁定状态）。
- [ ] `[运维补充]` 持续观察 15~30 分钟无复发，无指针调整/误码衍生告警。

---

## 7. 升级与兜底

### 7.1 升级条件

各告警页处理链走完仍存在 → 联系**烽火通信售后维护工程师**。降噪后仍无法定位告警类别（总入口「降噪后定位到告警类别?」为否）→ 直接联系售后。

### 7.2 交付售后信息清单 `[运维补充]`

- 网元名/ID、告警机盘槽位、告警代码与定位信息
- 已执行处理：配置修改/校时/插拔/换盘情况（备件型号、处理后现象）
- 告警截图、时钟配置/同步状态记录、伴随告警清单

---

## 8. 附录

### 8.1 相关告警速查表（26 个，按类别）

| 类别 | 告警 | 流程页 | 关键动作 |
|---|---|---|---|
| 频率-时钟盘 | MCLK_FAIL | MCLK_FAIL/SCLK_FAIL-主流程 | 插拔/更换时钟盘 |
| 频率-时钟盘 | SCLK_FAIL | MCLK_FAIL/SCLK_FAIL-主流程 | 更换子框时钟盘 |
| 频率-时钟盘 | CLKIN_LOS | CLKIN_LOS-主流程(已有) | 多盘→CCU 盘/槽位、单盘→机盘/槽位 |
| 频率-系统时钟 | SCK_LOS | SCK_LOS-主流程 | 硬复位/插拔→查对端→换盘 |
| 频率-参考源 | REF_SWITCH | REF_SWITCH-主流程 | 修复原参考源→换盘 |
| 频率-频率超限 | OOCR | OOCR-主流程 | 外时钟源参数→频率→换盘 |
| 时间输入 | 1PPS_LOS | PPS_ALM/1PPS_LOS-主流程 | 时间服务器检查→换盘 |
| 时间输入 | PPS_ALM | PPS_ALM/1PPS_LOS-主流程 | 时间服务器检查→换盘 |
| 时间输入 | TOD_LOS | TOD_LOS/TOD_CRC_ERR-主流程 | 服务器发送→信号线→换盘 |
| 时间输入 | TOD_CRC_ERR | TOD_LOS/TOD_CRC_ERR-主流程 | 校验配置→信号线→换盘 |
| 时间输入 | BMC_LOS | BMC_LOS-主流程 | 外部时间源→电缆→换盘 |
| 时间输入 | BMC_SW | BMC_SW-主流程 | 正常需求?→非需转 BMC_LOS |
| 网管校时 | NTPCLOCK_LIMIT | NTPCLOCK_LIMIT-主流程 | 配置→校时→自动校时 |
| PTP-端口 | PTP_LOS | PTP_LOS-主流程 | RLOS→PTP 功能→Master/Slave→换盘 |
| PTP-报文 | PTP_LOS_SYNC_PACKET | PTP_LOS_SYNC/ANNOUNCE/DELAY_RESP-主流程 | 上游发送→端口→超时→换盘 |
| PTP-报文 | PTP_LOS_ANNOUNCE_PACKET | PTP_LOS_SYNC/ANNOUNCE/DELAY_RESP-主流程 | 上游发送→端口→超时→换盘 |
| PTP-报文 | PTP_LOS_DELAY_RESP_PACKET | PTP_LOS_SYNC/ANNOUNCE/DELAY_RESP-主流程 | 端口→超时→换盘(原文无查上游步) |
| PTP-锁定 | PTP_CLOCK_UNLOCK | PTP_CLOCK_UNLOCK-主流程 | 线路连接/Master→换盘 |
| PTP-异常 | PTP_ALM | PTP_ALM/PTP_CLK_ALM-主流程 | 频率锁定同一时间源→换盘 |
| PTP-异常 | PTP_CLK_ALM | PTP_ALM/PTP_CLK_ALM-主流程 | 外接时钟源→频率锁定→换盘 |
| PTP-劣化 | PTP_INPUT_DEGRADATION | PTP_INPUT_DEGRADATION/1PPS_TOD_DEGRADATION-主流程 | 查 Master 节点锁定 |
| PTP-劣化 | PTP_1PPS_TOD_INPUT_DEGRADATION | PTP_INPUT_DEGRADATION/1PPS_TOD_DEGRADATION-主流程 | 更换输入时间源 |
| PTP-输入丢失 | PTP_1PPS_TOD_INPUT_LOS | PTP_1PPS_TOD_INPUT_LOS-主流程 | 上游输出→线缆→接口→换盘 |
| PTP-切换 | PTP_GM_CLOCK_SWITCH | PTP_GM_CLOCK_SWITCH-主流程 | 规划改变自动消除/网线光纤→换盘 |
| PTP-切换 | PTP_CLOCK_STATUS_SWITCH | PTP_CLOCK_STATUS_SWITCH-主流程 | 线路时钟配置 |
| PTP-测试 | PTP_TEST | PTP_TEST-主流程 | 无需处理 |

### 8.2 引用文档与流程图页面

- **知识库原文**：02-告警处理/ 下各告警笔记（章节见 8.1）
- **流程图页面**（`05-流程图/告警处理流程图集.drawio`）：
  - `时钟/同步排查-总入口` / `时钟/同步排查-告警收集与降噪` / `时钟/同步排查-分类定位与分发`
  - `公共-时间服务器检查`；复用已有页 `CLKIN_LOS-主流程`、`RLOS-主流程`
  - 各告警主流程页（按 4-C/4-D/4-E 分发）

### 8.3 高危操作清单

- 重新插拔/更换时钟盘（MCLK_FAIL/SCLK_FAIL）
- 硬复位或插拔告警机盘（SCK_LOS）
- 更换告警机盘/线路接口盘（各告警页换件步骤，PTP_LOS 需先后更换本端和对端）

---

> **数据来源声明**：本 SOP 主体来自《告警与性能参考 B08》各告警章节（见 8.1 章节号）。原文**未提供**的部分（网管菜单路径细节、观察时长、工具清单）一律功能性描述或以「运维补充」标注，未编造菜单、命令或数值；NTPCLOCK_LIMIT 网管菜单路径（配置→校时→自动校时）为原文已给；MCLK_FAIL/SCLK_FAIL 原文未标注告警级别，未虚构。
