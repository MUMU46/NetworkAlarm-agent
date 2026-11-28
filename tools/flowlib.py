# -*- coding: utf-8 -*-
"""
flowlib.py — 告警处理流程图共享库。

供 flows/ 下各告警模块与 gen_flow_library.py 入口共用:
  - STYLE_* 固定语义色常量(规范固定, 不可改色值)
  - ANCHOR 出入锚点字典(含错位左入 l_a/l_b/l_c/l_d)
  - Page 单页构建器类

PAGE_IDS / PAGE_NAMES 为占位, 由 gen_flow_library.py 入口在生成前
(聚合各模块 PAGES 之后)注入, 供 Page 解析 diagram id / 页名 / 跨页跳转。
"""

import re
import xml.etree.ElementTree as ET

# ============================================================
# 样式（规范固定色值）
# ============================================================
STYLE_START   = "ellipse;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=13;fontStyle=1;"
STYLE_END_OK  = "ellipse;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=12;fontStyle=1;"
STYLE_END_BAD = "ellipse;whiteSpace=wrap;html=1;fillColor=#f8cecc;strokeColor=#b85450;fontSize=12;fontStyle=1;"
STYLE_ACTION  = "rounded=1;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=12;"
STYLE_DECISION= "rhombus;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656;fontSize=12;"
# 跨页跳转: process 框图(左右双侧双竖线, 对应《智能体SOP流程图设计规范》子流程节点标准,
# 即流程图"预定义流程/子程序"符号), 保留紫色语义色
STYLE_JUMP    = "shape=process;whiteSpace=wrap;html=1;fillColor=#e1d5e7;strokeColor=#9673a6;fontSize=12;"
# 高危操作: 动作节点(浅蓝填充) + 醒目红色粗边框 + 加粗(对应《智能体SOP流程图设计规范》第4章),
# 区别于失败结束节点(红色填充椭圆); 用法: add_node(..., STYLE_HIGH_RISK, attrs={"risk_level": "high", "risk_note": "..."})
STYLE_HIGH_RISK = "rounded=1;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#b85450;strokeWidth=2;fontSize=12;fontStyle=1;"
STYLE_WARN    = "rounded=1;whiteSpace=wrap;html=1;fillColor=#ffe6cc;strokeColor=#d79b00;fontSize=11;"
STYLE_TITLE   = "text;html=1;strokeColor=none;fillColor=none;align=center;verticalAlign=middle;whiteSpace=wrap;rounded=0;fontSize=18;fontStyle=1;"
STYLE_NOTE    = "text;html=1;strokeColor=none;fillColor=none;align=left;verticalAlign=middle;whiteSpace=wrap;rounded=0;fontSize=11;fontColor=#666666;"

ANCHOR = {
    "top":    ("exitX=0.5;exitY=0;",  "entryX=0.5;entryY=0;"),
    "bottom": ("exitX=0.5;exitY=1;",  "entryX=0.5;entryY=1;"),
    "left":   ("exitX=0;exitY=0.5;",  "entryX=0;entryY=0.5;"),
    "right":  ("exitX=1;exitY=0.5;",  "entryX=1;entryY=0.5;"),
    "b_left": ("exitX=0.2;exitY=1;",  "entryX=0.2;entryY=1;"),   # 底部偏左
    "b_right":("exitX=0.8;exitY=1;",  "entryX=0.8;entryY=1;"),   # 底部偏右
    # 左边沿错位入口(多边汇聚到同一节点时, 错开 entryY 避免入点重合)
    "l_a":    ("_",                   "entryX=0;entryY=0.2;"),
    "l_b":    ("_",                   "entryX=0;entryY=0.4;"),
    "l_c":    ("_",                   "entryX=0;entryY=0.6;"),
    "l_d":    ("_",                   "entryX=0;entryY=0.8;"),
}

# 由 gen_flow_library.py 入口在生成前注入:
#   PAGE_IDS: {page_key -> "page_<key>"}  (含 "index" -> "page_index")
#   PAGE_NAMES: {page_key -> 页面显示名}  (含 "index" -> "告警索引-分层")
PAGE_IDS = {}
PAGE_NAMES = {"index": "告警索引-分层"}

# ============================================================
# 分层体系 (基于 业务中断告警排查优先级.md 的 OTN 信号栈)
# 共享: 告警索引-分层(gen_flow_library) 与 业务中断排查-分层定位(intr) 都用
# ============================================================
LAYER_ORDER = [
    "光层/物理层", "OTU/SM段层", "ODU/PM段层", "OPU层",
    "FlexO层", "OSU层",
    "SDH段层(RS/MS/AU)", "客户/业务伴随层", "设备/其他", "业务中断排查", "单盘脱管/通信异常排查", "电源/风扇/温度排查", "单盘异常/光模块排查", "时钟/同步排查",
]
# 告警 key -> 所属层 (公共子流程不参与分层, 单独一节)
LAYER_OF = {
    # 光层/物理层
    "ld_main": "光层/物理层", "ll_main": "光层/物理层", "rlos_main": "光层/物理层",
    "laser_tf": "光层/物理层", "lsd_main": "光层/物理层", "otrx_main": "光层/物理层",
    "laser_off": "光层/物理层",
    "osc_main": "光层/物理层", "osc_int_main": "光层/物理层", "ferf_main": "光层/物理层",
    "thtl_main": "光层/物理层", "ltct_main": "光层/物理层", "ptct_main": "光层/物理层",
    "eollcct_main": "光层/物理层", "laseroff_main": "光层/物理层", "lasercut_main": "光层/物理层",
    "pumptf_main": "光层/物理层", "pumpcct_main": "光层/物理层", "teccct_main": "光层/物理层",
    "edfa_oop_main": "光层/物理层", "pump_oop_main": "光层/物理层", "gainlow_main": "光层/物理层",
    "flatexc_main": "光层/物理层", "ils_main": "光层/物理层", "eyesafe_main": "光层/物理层",
    "modprot_main": "光层/物理层", "modrate_main": "光层/物理层", "modunauth_main": "光层/物理层",
    "wav_exc": "光层/物理层",
    # OTU/SM段层 (FEC 为 OTU 子层)
    "otu_main": "OTU/SM段层", "otulom_main": "OTU/SM段层", "oais_main": "OTU/SM段层",
    "otussf_main": "OTU/SM段层", "smbdi_main": "OTU/SM段层", "smtim_main": "OTU/SM段层",
    "smbei_main": "OTU/SM段层", "smbip_main": "OTU/SM段层", "smbeisd_main": "OTU/SM段层",
    "fecdsd_main": "OTU/SM段层", "feccsd_main": "OTU/SM段层",
    # ODU/PM段层
    "odu_main": "ODU/PM段层", "odais_main": "ODU/PM段层", "olom_main": "ODU/PM段层",
    "olck_main": "ODU/PM段层", "ooci_main": "ODU/PM段层", "pmbip_main": "ODU/PM段层",
    "pmbeisd_main": "ODU/PM段层", "tcbip_main": "ODU/PM段层", "tcbei_main": "ODU/PM段层",
    # OPU层
    "omsim_main": "OPU层", "oplm_main": "OPU层", "ocsf_main": "OPU层",
    "opuloomfi_main": "OPU层",
    # FlexO层 (B08 新增业务层: 客户侧 OTUCn 成帧, FLEXO_LOF/LOM 原发会下插 ODU_AIS)
    "flexo_main": "FlexO层", "flexomm_main": "FlexO层", "flexorpf_main": "FlexO层",
    # OSU层 (B08 新增业务层: OTN 细粒度管道 ODUFlex/OSU; PM_LOM/TCMi_LOM 为 OSU 通道段监测)
    "osulpb_main": "OSU层", "osumm_main": "OSU层", "osuais_main": "OSU层", "pmlom_main": "OSU层",
    # SDH段层(RS/MS/AU)
    "rs_main": "SDH段层(RS/MS/AU)", "roof_main": "SDH段层(RS/MS/AU)",
    "rssd_main": "SDH段层(RS/MS/AU)", "rslimit_main": "SDH段层(RS/MS/AU)",
    "alop_main": "SDH段层(RS/MS/AU)", "msais_main": "SDH段层(RS/MS/AU)",
    "msrdi_main": "SDH段层(RS/MS/AU)", "msexc_main": "SDH段层(RS/MS/AU)",
    "mslimit_main": "SDH段层(RS/MS/AU)", "mssd_main": "SDH段层(RS/MS/AU)",
    # SDH 补充类 (2026-08-15, 经业务中断分层定位自动分发)
    "auais_main": "SDH段层(RS/MS/AU)", "auais_client": "SDH段层(RS/MS/AU)",
    "auais_line": "SDH段层(RS/MS/AU)", "auais_loop": "SDH段层(RS/MS/AU)",
    "auais_sys_main": "SDH段层(RS/MS/AU)", "auais_tux_main": "SDH段层(RS/MS/AU)",
    "sdhlos_main": "SDH段层(RS/MS/AU)", "rstim_main": "SDH段层(RS/MS/AU)",
    "tulom_main": "SDH段层(RS/MS/AU)", "tulom_tux_main": "SDH段层(RS/MS/AU)",
    "vcas_main": "SDH段层(RS/MS/AU)", "stmcap_main": "SDH段层(RS/MS/AU)",
    # 客户/业务伴随层
    "csf_main": "客户/业务伴随层", "fdi_main": "客户/业务伴随层", "rdi_main": "客户/业务伴随层",
    "loc_main": "客户/业务伴随层", "locflt_main": "客户/业务伴随层", "remflt_main": "客户/业务伴随层",
    "gcsf_main": "客户/业务伴随层", "gfdi_main": "客户/业务伴随层", "grdi_main": "客户/业务伴随层",
    "glfd_main": "客户/业务伴随层", "gsd_main": "客户/业务伴随层", "pktsd_main": "客户/业务伴随层",
    "pcsbip_main": "客户/业务伴随层", "pcsber_main": "客户/业务伴随层", "pklos_main": "客户/业务伴随层",
    "crclim_main": "客户/业务伴随层", "lclim_main": "客户/业务伴随层", "crcerr_main": "客户/业务伴随层",
    "pcsloaml_main": "客户/业务伴随层",
    # 以太网类 (2026-08-15, 经业务中断分层定位自动分发; LINK_ERROR/PCEP 归设备/其他)
    "ethloc_main": "客户/业务伴随层", "ethais_main": "客户/业务伴随层",
    "ethrdi_main": "客户/业务伴随层", "ethcfg_main": "客户/业务伴随层",
    "ethlt_main": "客户/业务伴随层", "ethlck_main": "客户/业务伴随层",
    "pcslobl_main": "客户/业务伴随层",
    # 设备/其他 (FAIL/CLKIN_LOS/ACCESS_CAPACITY_ALARM 为 P0 全局根因)
    "comfail_main": "设备/其他", "cardabsent_main": "设备/其他", "communfail_main": "设备/其他",
    "mcomfail_main": "设备/其他",
    "xcabsent_main": "设备/其他", "ccfail_main": "设备/其他", "bmu_main": "设备/其他",
    "primarydown_main": "设备/其他", "telfail_main": "设备/其他",
    "bak5v_main": "设备/其他", "dcvol_main": "设备/其他", "palarm_main": "设备/其他",
    "pwalm_main": "设备/其他", "pwalm1vx_main": "设备/其他", "pwexc_main": "设备/其他",
    "p48v_main": "设备/其他", "pwlack_main": "设备/其他", "pwlight_main": "设备/其他",
    "pwmi_main": "设备/其他", "pwcfg_main": "设备/其他", "pwcur_main": "设备/其他",
    "shut48_main": "设备/其他", "pdplight_main": "设备/其他",
    "fanalm_main": "设备/其他", "fsadd_main": "设备/其他", "retf_main": "设备/其他",
    "tabn_main": "设备/其他", "cst_main": "设备/其他", "devth_main": "设备/其他",
    "fail_main": "设备/其他", "clkin_main": "设备/其他", "acap_main": "设备/其他",
    "swf_main": "设备/其他",
    "cfgm_main": "设备/其他", "gidm_main": "设备/其他", "apsm_main": "设备/其他",
    "modm_main": "设备/其他",
    # 以太网类-设备域 (LINK_ERROR 交叉盘/背板根因, PCEP 控制平面)
    "linkerr_main": "设备/其他", "pcep_main": "设备/其他",
    # 单盘异常/光模块/激光器大类 (第7个症状入口; 光模块/激光器页映射光层/物理层)
    "boarderr_main": "设备/其他", "bme_main": "设备/其他", "cardloc_main": "设备/其他",
    "cardsw_main": "设备/其他", "msw_main": "设备/其他", "dblf_main": "设备/其他",
    "ochf_main": "设备/其他", "adcalm_main": "设备/其他", "prbs_main": "设备/其他",
    # 时钟/同步大类告警页 (第8个症状入口; 时钟属设备域, 与 clkin_main 一致)
    "msclk_main": "设备/其他", "scklos_main": "设备/其他", "refsw_main": "设备/其他",
    "oocr_main": "设备/其他", "ppsal_main": "设备/其他", "tod_main": "设备/其他",
    "bmclos_main": "设备/其他", "bmcsw_main": "设备/其他", "ntplimit_main": "设备/其他",
    "ptplos_main": "设备/其他", "ptppkt_main": "设备/其他", "ptunlock_main": "设备/其他",
    "ptpalm_main": "设备/其他", "ptpdeg_main": "设备/其他", "ptptodlos_main": "设备/其他",
    "gmsw_main": "设备/其他", "ptpstsw_main": "设备/其他", "ptptest_main": "设备/其他",
    # 业务中断排查 (症状驱动诊断入口; intr_opt_main=光路中断专项, errdeg_main=误码性能劣化专项,
    #               protect_main=保护倒换异常专项, 与 intr_main 同级)
    "intr_main": "业务中断排查", "intr_opt_main": "业务中断排查", "errdeg_main": "业务中断排查",
    "protect_main": "业务中断排查", "fingerprint_main": "业务中断排查",
    # 单盘脱管/通信异常排查 (症状驱动诊断入口, 第5个)
    "comm_main": "单盘脱管/通信异常排查",
    # 电源/风扇/温度排查 (症状驱动诊断入口, 第6个)
    "env_main": "电源/风扇/温度排查",
    # 单盘异常/光模块排查 (症状驱动诊断入口, 第7个)
    "bl_main": "单盘异常/光模块排查",
    # 时钟/同步排查 (症状驱动诊断入口, 第8个)
    "cs_main": "时钟/同步排查",
}

# ============================================================
# 高危操作自动识别 (《智能体SOP流程图设计规范》第4章)
# 仅对 STYLE_ACTION 动作节点生效(判断/说明/结束节点不受影响);
# 命中关键词的动作节点自动升级为 STYLE_HIGH_RISK + risk_level/risk_note。
# 维护: 新增高危类别在此表加一行 (关键词列表, 风险描述)。
# ============================================================
HIGH_RISK_RULES = [
    (["保护倒换", "强制倒换", "倒换测试", "手动倒换", "人工倒换", "强制切换", "倒换至",
      "软切换", "主备切换", "主备倒换",
      "主、备切换", "主、备倒换", "切换主、备", "主、备时钟交叉盘"],   # 顿号变体 (2026-08-28 FW 批次13: SCK_LOS 4-B)
     "倒换操作将导致业务短暂中断"),
    (["关激光器", "关断激光", "关闭激光", "激光器关闭", "关断发送", "关闭发送", "关闭发光", "CUT 按键", "CUT按键"],
     "关断激光器将中断该方向业务"),
    (["换盘", "更换光模块", "更换单盘", "更换单板", "更换机盘", "更换告警机盘", "插拔", "拔插", "重新安装",
      "插紧", "熔接"],
     "更换/插拔硬件将导致业务中断"),
    (["单盘复位", "单板复位", "复位单盘", "复位单板", "复位机盘", "硬复位", "软复位", "软件复位", "系统复位", "端口复位", "复位按键", "按键复位"],
     "复位将导致单盘业务短暂中断"),
    (["软件升级", "单盘升级", "升级单盘", "版本升级", "固件升级", "在线升级"],
     "升级期间业务将中断"),
    (["全网轮询", "查询全网", "全网状态", "全网性能", "批量查询", "海量查询", "全网巡检"],
     "海量查询可能冲击设备性能"),
    (["重启服务", "重启网管", "重启单盘", "重启系统"],
     "重启将导致服务/业务中断"),
    (["下发配置", "业务配置修改", "下发业务", "修改配置", "更改配置", "下发业务配置", "更改业务配置"],
     "配置变更可能影响现网业务"),
    (["环回", "尾纤环回", "硬件环回", "软环回", "插入环回", "自环"],
     "环回操作将影响该端口业务; 按需串接衰减器避免光功率过高烧毁光模块"),
    (["下电", "关电", "电源盘上电"],
     "下电/关电操作将中断该机盘业务"),
    # 2026-08-29 LLM 差分测试补词 (R800 283 份差分出 188 处 py 未标高危, 聚类成族):
    # 切换主备 (AU_LOP「切换本端主备主控盘或交叉盘」—— 复合词序与既有「主、备切换」
    # 顿号变体不同形) / 重新连接·恢复…连接 (APS_MISMATCH/E1 系) / 重接。
    # 四库语境扫描: 全部仅出现于操作句, 无查询/描述语境。
    (["切换主备", "切换本端主备", "切换对端主备", "主备主控盘", "主备交叉盘",
      "重新连接", "重接"],
     "主备切换/重新连线将导致业务短暂中断"),
]


# 物理操作正则族 (2026-08-29 LLM 差分补; 复合词无法覆盖隔字/变体形态):
# - 恢复…连接: 「恢复E1接口的正确连接」「恢复正确的物理连接」(E1/VCLB 族)
# - 清洁光纤族: 「清洁光缆或尾纤」「清洁光接头」—— 清洁须断开连接器, 中断业务;
#   限定光纤域名词防「清洁风扇网框」类误伤
# - 插入光纤/电缆: 「请插入收向光纤」(FLEXE_CS 族)
# - 配置动词变体 (与 _CONFIG_MOD_RE 互补): 更正/取消/设置X为Y/修改为一致/将…设置
#   /并设置/激活单盘 —— 「查看X设置是否正确」类查询语境由尾部名词限定+cfg_probe
#   是否句剥离防误报 (查询句实测不命中)
# 条件敏感组 (查 cfg_probe, 受 是否/若/当 条件剥离保护 —— 「查看X设置是否一致」
# 类查询句靠剥离防误报):
_PHYS_OP_RES = (
    re.compile(r"(?:修改|设置)[^，。；\n]{0,10}为一致"),
    re.compile(r"设置[^，。；\n]{0,14}(?:为一致|与[^，。；\n]{0,8}一致)"),
    re.compile(r"设置[^，。；\n]{0,14}为(?:Up|使能|打开|正常)"),
    re.compile(r"将[^，。；\n]{0,16}设置"),
    re.compile(r"并(?:设置|修改|更正|调整)[^，。；\n]{0,14}"
               r"(?:配置|命令|参数|门限|设置|周期|间隔|信息|优先级|电平|电压|槽位|镜像)"),
    # 2026-08-29 Phase C 一致性修复: ILS「连接光纤跳线」/ PCEP「重启 PCE 服务器」。
    # 条件敏感组: 「检查…是否(未)连接光纤」类查询句由 是否/若/当 剥离保护
    re.compile(r"(?<!正确)连接[^，。；\n]{0,1}(?:光纤|跳线|电缆|尾纤)"),
    re.compile(r"重启[^，。；\n]{0,8}(?:服务|服务器|系统|单盘)"),
)
# 物理操作组 (查 cleaned, 不受条件剥离 —— 模式本身足够特异:
# 「适当增大“CV帧发送周期”参数值」曾被「当」剥离整句吞掉, 2026-08-29):
_OP_RES = (
    re.compile(r"恢复[^，。；\n]{0,10}连接"),
    re.compile(r"恢复[^，。；\n]{0,12}(?:供电|电源)"),
    re.compile(r"清洁[^，。；\n\s]{0,6}(?:光缆|尾纤|光接头|光纤|连接器|端面|光模块)"),
    re.compile(r"进行[^，。；\n]{0,12}(?:重连|清洁)"),       # 「进行光纤重连或光模块清洁」
    re.compile(r"插入[^，。；\n]{0,6}(?:光纤|电缆)"),
    re.compile(r"激活[^，。；\n]{0,8}(?:单盘|单板|机盘)"),
    re.compile(r"切换[^，。；\n]{0,12}主\s*[、，]?\s*备"),     # 「切换A站的主、备用主控盘」
    re.compile(r"(?:重新|再次)(?:进行[^，。；\n]{0,8})?(?:配置|下发|设置)"),
    re.compile(r"(?:配置|命令|设置)[^，。；\n]{0,6}下载"),     # 「将配置下载至设备」
    re.compile(r"增大[^，。；\n]{0,16}(?:参数|门限|周期|间隔|值)"),
)


# 全部高危关键词扁平合集 — 单一来源, 供 fw_sop_gen(SOP 生成)/sop_audit(审计)引用。
# 2026-08-21 统一: 此前 fw_sop_gen 10 词、sop_audit 6 词、本规则表三处互不一致,
# 同一句「倒换机盘」SOP 标⚠而 audit 不查。
# 裸词层说明: 规则表对更换/倒换类用复合词 +「更换+板名」兜底表达(供 drawio 节点样式),
# 而消费方是纯子串匹配, 需要裸词才能覆盖「更换A站…光盘」「更换 转发异常的线路盘」等原句。
# audit 旧词表中的「光缆/带电」未保留: 更换光缆由裸词「更换」覆盖, 两词在全库 0 命中。
_HIGH_RISK_BARE = ("更换", "换盘", "倒换", "插拔", "拔插", "插紧", "熔接",
                   "环回", "自环", "下电", "关电",
                   # 2026-08-28 FW 复核补词: FAIL/CARD_ABSENT 等物理操作措辞变体
                   # (拔出…重新插入/替换/插好/机盘备件, 均经四库语境扫描仅出现于操作句)
                   "替换", "重新插入", "插好", "机盘备件")
HIGH_RISK_KEYWORDS = tuple(dict.fromkeys(
    _HIGH_RISK_BARE + tuple(kw for kws, _ in HIGH_RISK_RULES for kw in kws)))

# 高危文本判定公共入口 (fw_sop_gen SOP 生成 / sop_audit 审计 / fw_flow_gen 红框共用)。
# 三层剥离, 只放行「引用/描述」类文字, 操作语境一律保留判定 (AGENTS 规则10-8: 条件/引用类不算本步高危):
# 1) 引号/书名号内命令名 — 仅当语境是 检查/是否/确认/参考/参见/核对/查询 时剥离
#    (检查是否执行了“关激光器”命令 → 放行; 选择“控制命令”＞“倒换” 菜单操作 → 保留);
# 2) 「可插拔」形容词 (可插拔光模块 ≠ 插拔操作);
# 3) 描述性短语: 「(触发|引起)…倒换的告警」「保护倒换触发条件/的告警」「（含…）枚举括注」
#    (如 PM_BEI_SD「按其处理步骤清除…（含…换盘等）」为去向描述, 非本步操作);
#    2026-08-28 FW 复核新增: 「倒换状态」状态名词 (BRIDGE 4-D「倒换状态为等待恢复」)、
#    「使能了…功能」过去式描述 (TF 4-G「使能了自动关断激光器功能」纯检查语境)、
#    「(可能)是因为/由于…」因果解释子句 (CARD_SWITCH 4-B「可能是因为人为下发了倒换命令」)。
# 与审计侧 _strip_conditional (条件从句剥离) 叠加使用; fw_flow_gen 红框亦走本入口 (2026-08-28)。
_QUOTED_RE = re.compile(r"[\u201c\"][^\u201c\u201d\"]{1,20}[\u201d\"]|\u300c[^\u300d]{1,20}\u300d")
_REF_CTX_RE = re.compile("\u662f\u5426|\u68c0\u67e5|\u786e\u8ba4|\u53c2\u8003|\u53c2\u89c1|\u6838\u5bf9|\u67e5\u8be2|\u67e5\u770b")
_DESCRIPTIVE_RE = re.compile(
    r"(?:\u89e6\u53d1|\u5f15\u8d77)[^\uff0c\u3002\uff1b\n]{0,10}\u5012\u6362|\u4fdd\u62a4\u5012\u6362(?:\u89e6\u53d1\u6761\u4ef6|\u7684\u544a\u8b66)|\uff08[^\uff08\uff09]{0,40}\u542b[^\uff08\uff09]{0,60}\uff09"
    r"|\u5012\u6362\u7c7b\u544a\u8b66|\u5012\u6362\u544a\u8b66|\u5012\u6362\u72b6\u6001|\u4f7f\u80fd\u4e86[^\uff0c\u3002\uff1b\n]{0,14}\u529f\u80fd|(?:\u662f\u56e0\u4e3a|\u7531\u4e8e)[^\uff0c\u3002\uff1b\n]{0,30}|\u5f85[^\uff0c\u3002\uff1b\n]{0,14}(?:\u5b8c\u6210|\u7ed3\u675f)\u540e"
    # 2026-08-29 LLM 差分补: ①主备切换告警/切换告警 (告警名描述, M_SWITCH「当提示
    # 级别主备切换告警出现时…自动消失」被「切换主备」误命中) ②待…倒换稳定
    # (PTP_CLOCK_STATUS_SWITCH「待时钟源倒换稳定」状态等待描述)
    r"|\u4e3b\u5907\u5207\u6362\u544a\u8b66|\u5207\u6362\u544a\u8b66|\u5f85[^\uff0c\u3002\uff1b\n]{0,8}\u5012\u6362\u7a33\u5b9a")


def _strip_ref_quotes(text: str) -> str:
    out, last = [], 0
    for m in _QUOTED_RE.finditer(text):
        out.append(text[last:m.start()])
        if not _REF_CTX_RE.search(text[max(0, m.start() - 20):m.start()]):
            out.append(m.group(0))  # 操作语境(选择/下发/执行等)的引号内容保留
        last = m.end()
    out.append(text[last:])
    return "".join(out)


_CONFIG_MOD_RE = re.compile(
    r"(?:修改|更改|变更|下发|下载|调整|(?<!衰减)调节|下达|修正|删除|重建|更正|取消|增大)[^，。；\n]{0,16}"
    r"(?:配置|命令|设置|参数|模式|标志|门限|地址|值|业务|周期|间隔|信息|优先级|电平|电压|槽位|镜像|禁用|文件|会话|IP|指示|衰减|光功率)")


def high_risk_hit(text: str) -> bool:
    cleaned = _DESCRIPTIVE_RE.sub("", _strip_ref_quotes(text)).replace("可插拔", "")
    # 环回口 = 接口名 (PREFIX_CONFLICT「检查本端的环回口…IP配置」), 非环回操作
    # (2026-08-29 LLM 差分: 裸词「环回」误命中查询句)
    cleaned = cleaned.replace("环回口", "")
    # 配置修改变体正则 (2026-08-28): 「修改C2字节配置」「修改门限值并下载设备配置」等
    # 中间隔字使复合词「修改配置」漸罗 (HP_PLM 4-C 同型); 行尾限 16 字防跨句误伤
    # (2026-08-29 差分扩: 动词+更正/取消, 尾词+周期/间隔/信息/优先级/电平/电压/槽位/
    # 镜像/禁用, 覆盖「更正时钟同步配置」「取消…门限…配置」「修改MEG信息」族)
    cfg_probe = re.sub(r"(?:\u662f\u5426|\u82e5|\u5f53)[^\uff0c\u3002\uff1b\n]{0,40}", "", cleaned)
    return (any(k in cleaned for k in HIGH_RISK_KEYWORDS)
            or bool(_CONFIG_MOD_RE.search(cfg_probe))
            or any(rx.search(cfg_probe) for rx in _PHYS_OP_RES)
            or any(rx.search(cleaned) for rx in _OP_RES))


def detect_high_risk(text, style, attrs):
    """动作节点文本命中高危规则时, 返回 (STYLE_HIGH_RISK, 合并后的 attrs); 否则原样返回。

    2026-08-29 Phase C: 判定入口统一走 high_risk_hit (与 sop_audit 同权威) —
    先整体语境剥离 (引号引用/描述性短语/因果子句), 再查关键词; 防 raw 匹配把
    「定位引起倒换的告警」类查看节点误标红 (swf_main_15 实例)。
    """
    if style != STYLE_ACTION:
        return style, attrs
    if not high_risk_hit(text):
        return style, attrs
    for keywords, note in HIGH_RISK_RULES:
        if any(kw in text for kw in keywords):
            new_attrs = dict(attrs or {})
            new_attrs.setdefault("risk_level", "high")
            new_attrs.setdefault("risk_note", note)
            return STYLE_HIGH_RISK, new_attrs
    # 硬件更换兜底: "更换"+板/模块名词(覆盖"更换对端机盘""更换交叉盘"等关键词被隔断的写法)
    if "更换" in text:
        _BOARD_NOUNS = ["机盘", "光模块", "单盘", "单板", "子框", "交叉盘", "线路盘",
                        "支路盘", "放大盘", "激光器", "法兰盘", "防雷模块", "CCU盘", "OSC盘", "DCM",
                        "光纤", "光缆", "尾纤", "跳线", "连接器", "客户端数据设备", "法兰",
                        "时钟盘", "线路接口盘", "外时钟源", "时间服务器", "输入时间源", "信号线",
                        "主控盘", "光盘", "电源盘", "风扇盘", "风扇"]
        if any(n in text.replace(" ", "") for n in _BOARD_NOUNS):
            new_attrs = dict(attrs or {})
            new_attrs.setdefault("risk_level", "high")
            new_attrs.setdefault("risk_note", "更换/插拔硬件将导致业务中断")
            return STYLE_HIGH_RISK, new_attrs
    # 2026-08-29: 统一判定入口兜底 (词表/正则族与 SOP 生成、audit 单一来源;
    # OTN 流程图红框随词表扩展自动对齐, 如「清洁光纤」「切换主、备」)
    if high_risk_hit(text):
        new_attrs = dict(attrs or {})
        new_attrs.setdefault("risk_level", "high")
        return STYLE_HIGH_RISK, new_attrs
    return style, attrs


class Page:
    """单页构建器。cell id 用 '{key}_{n}' 保证全文件唯一。"""
    def __init__(self, key):
        self.key = key
        self.diagram_id = PAGE_IDS[key]
        self.name = PAGE_NAMES[key]
        self.cells = []
        self._n = 10
        # 返回告警索引-字母序 节点: None=自动注入(默认), False=不注入, (x,y)=指定位置
        self.return_node = None

    def nid(self):
        cid = f"{self.key}_{self._n}"; self._n += 1
        return cid

    def _geo(self, cell, x, y, w, h):
        geo = ET.SubElement(cell, "mxGeometry")
        geo.set("x", str(x)); geo.set("y", str(y))
        geo.set("width", str(w)); geo.set("height", str(h))
        geo.set("as", "geometry")

    def add_title(self, text, x=300, y=15, w=600, h=40):
        c = ET.Element("mxCell")
        c.set("id", self.nid()); c.set("value", text)
        c.set("style", STYLE_TITLE); c.set("vertex", "1"); c.set("parent", "1")
        self._geo(c, x, y, w, h); self.cells.append(c)
        return c.get("id")

    def add_note(self, text, x, y, w=400, h=24):
        c = ET.Element("mxCell")
        c.set("id", self.nid()); c.set("value", text)
        c.set("style", STYLE_NOTE); c.set("vertex", "1"); c.set("parent", "1")
        self._geo(c, x, y, w, h); self.cells.append(c)
        return c.get("id")

    def add_node(self, text, style, x, y, w=200, h=60, link=None, attrs=None,
                 auto_risk=True):
        """新建节点。
        link: 目标页面 key(内部查 PAGE_IDS) 或直接的目标 diagram id 字符串。
              有 link 时, 节点以 drawio 原生 UserObject 形式输出(label=文字, link=跳转),
              链接统一为 data:page/id,<目标diagram id>(对齐《智能体SOP流程图设计规范》节点链接形式)。
        attrs: 额外 UserObject 属性, 如 {"risk_level":"high", "risk_note":"..."} 用于高危标记备注。
        高危自动识别: 动作节点(STYLE_ACTION)文本命中 HIGH_RISK_RULES 时自动升级为高危红框 + 风险备注。
        auto_risk=False: 跳过自动识别 —— 调用方已用权威判定 (JSON risk + high_risk_hit,
        fw_flow_gen STYLE_HIGH_RISK_CHK) 时使用, 防 detect_high_risk 粗匹配与 SOP/JSON
        三方不一致 (2026-08-28 CT 复核: SW_FAIL 4-C「参考保护倒换触发条件」纯引用被误红框)。
        """
        # 高危自动识别 (仅动作节点)
        if auto_risk:
            style, attrs = detect_high_risk(text, style, attrs)
        # 显式标注升级: 调用方以 attrs 传 risk_level=high (文字不含规则关键词时的高危
        # 标注形态, 如 CPE 子流程「加载补丁/强制回收IP」) → 同样升高危红框,
        # 与「高危红框/文字命中」两种写法均识别的库规对齐 (2026-08-30 二层对照补)
        if style == STYLE_ACTION and (attrs or {}).get("risk_level") == "high":
            style = STYLE_HIGH_RISK
        # 解析 link 目标: 允许传页面 key(查 PAGE_IDS)或直接 diagram id
        link_url = None
        if link:
            tgt = PAGE_IDS.get(link, link)  # key -> page_<key>; 若已是 id 直接用
            link_url = f"data:page/id,{tgt}"

        # 有 link 或 attrs 时用 UserObject 包装(用户标准形式); 否则保持原 mxCell
        if link_url or attrs:
            c = ET.Element("UserObject")
            c.set("label", text)
            if link_url:
                c.set("link", link_url)
            if attrs:
                for k, v in attrs.items():
                    c.set(k, v)
            mc = ET.SubElement(c, "mxCell")
            mc.set("parent", "1"); mc.set("style", style); mc.set("vertex", "1")
            self._geo(mc, x, y, w, h)
        else:
            c = ET.Element("mxCell")
            c.set("id", self.nid()); c.set("value", text)
            c.set("style", style); c.set("vertex", "1"); c.set("parent", "1")
            self._geo(c, x, y, w, h)
        # id: UserObject 形式时 id 放 UserObject; mxCell 形式时 id 放 mxCell
        if c.tag != "mxCell":
            c.set("id", self.nid())
        self.cells.append(c)
        return c.get("id")

    def add_edge(self, source, target, label="", src_side=None, tgt_side=None,
                 points=None, color=None, anchors=None, label_pos=None):
        style = "edgeStyle=orthogonalEdgeStyle;html=1;rounded=0;fontSize=11;"
        if label_pos is not None:
            # 边标签沿边位置 (0=起点端 ~ 1=终点端), 长边标签默认居中可能压到节点
            style += f"labelPosition={label_pos};"
        if anchors:
            # 原始 exitX/exitY/entryX/entryY 串 (sync 自 drawio 角点/自定义锚点,
            # 无法用语义 src_side/tgt_side 表达时使用); 覆盖 src_side/tgt_side
            style += anchors
        else:
            if src_side and src_side in ANCHOR:
                style += ANCHOR[src_side][0]
            if tgt_side and tgt_side in ANCHOR:
                style += ANCHOR[tgt_side][1]
        if color == "green":
            style += "strokeColor=#82b366;strokeWidth=2;"
        elif color == "red":
            style += "strokeColor=#b85450;strokeWidth=2;"
        c = ET.Element("mxCell")
        c.set("id", self.nid())
        if label:
            c.set("value", label)
        c.set("style", style); c.set("edge", "1"); c.set("parent", "1")
        c.set("source", source); c.set("target", target)
        geo = ET.SubElement(c, "mxGeometry")
        geo.set("relative", "1"); geo.set("as", "geometry")
        if points:
            arr = ET.SubElement(geo, "Array")
            arr.set("as", "points")
            for px, py in points:
                pt = ET.SubElement(arr, "mxPoint")
                pt.set("x", str(px)); pt.set("y", str(py))
        self.cells.append(c)
        return c.get("id")

    def build(self):
        diagram = ET.Element("diagram")
        diagram.set("id", self.diagram_id); diagram.set("name", self.name)
        model = ET.SubElement(diagram, "mxGraphModel")
        for k, v in [("dx","1422"),("dy","762"),("grid","1"),("gridSize","10"),
                     ("guides","1"),("tooltips","1"),("connect","1"),("arrows","1"),
                     ("fold","1"),("page","1"),("pageScale","1"),
                     ("pageWidth","1169"),("pageHeight","827"),("math","0"),("shadow","0")]:
            model.set(k, v)
        root = ET.SubElement(model, "root")
        c0 = ET.SubElement(root, "mxCell"); c0.set("id","0")
        c1 = ET.SubElement(root, "mxCell"); c1.set("id","1"); c1.set("parent","0")
        for cell in self.cells:
            root.append(cell)
        # 内容页(非索引页)统一加"返回告警索引-字母序"跳转节点
        # 默认: 该页所有内容下方右端(自适应); 可配置: p.return_node=False 隐藏 / (x,y) 指定位置
        if self.key not in ("index", "index_alpha") and self.return_node is not False:
            if self.return_node is not None:
                rx, ry = self.return_node
            else:
                max_bottom = 60
                for cell in self.cells:
                    g = None
                    if cell.tag == "UserObject":
                        mc = cell.find("mxCell")
                        if mc is not None:
                            g = mc.find("mxGeometry")
                    elif cell.tag == "mxCell":
                        g = cell.find("mxGeometry")
                    if g is not None:
                        try:
                            max_bottom = max(max_bottom, float(g.get("y", 0)) + float(g.get("height", 0)))
                        except (TypeError, ValueError):
                            pass
                rx, ry = 925, int(max_bottom) + 25
            uo = ET.Element("UserObject")
            uo.set("label", "返回告警索引-字母序")
            uo.set("link", "data:page/id,page_index_alpha")
            uo.set("id", self.nid())
            mc = ET.SubElement(uo, "mxCell")
            mc.set("parent", "1"); mc.set("style", STYLE_JUMP); mc.set("vertex", "1")
            geo = ET.SubElement(mc, "mxGeometry")
            geo.set("x", str(rx)); geo.set("y", str(ry))
            geo.set("width", "225"); geo.set("height", "36"); geo.set("as", "geometry")
            root.append(uo)
        return diagram
