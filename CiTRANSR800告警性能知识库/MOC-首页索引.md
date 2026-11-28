---
类型: 索引
标题: MOC 首页
tags: [#MOC, #索引]
---

# 📊 CiTRANS R800/R8000 告警与性能知识库

> Map of Content — 本知识库的导航中枢。
> 源文档：《CiTRANS R800 R8000 系列产品 告警与性能参考 中文 A02》（558 页，285 个告警 + 196 个性能）

## 🔍 快速入口

- **[[README|📖 知识库说明]]** — 如何使用本知识库
- **按业务类型**：[[#CES/E1电路仿真|CES/E1电路仿真]] · [[#FLEXE 灵活以太|FLEXE 灵活以太]] · [[#MPLS-TP/分组|MPLS-TP/分组]] · [[#SDH/VC|SDH/VC]] · [[#SDH扩展|SDH扩展]] · [[#SPN/MTN|SPN/MTN]] · [[#交换/主控|交换/主控]] · [[#以太网/GE|以太网/GE]] · [[#保护倒换操作|保护倒换操作]] · [[#光层/光监控|光层/光监控]] · [[#其他|其他]] · [[#分组/MPLS-TP扩展|分组/MPLS-TP扩展]] · [[#性能计数器|性能计数器]] · [[#时钟/同步|时钟/同步]] · [[#电源/风扇|电源/风扇]] · [[#设备/资源|设备/资源]] · [[#路由/L3|路由/L3]]
- **按告警级别**：[[#紧急告警|紧急]] · [[#主要告警|主要]] · [[#次要告警|次要]] · [[#提示告警|提示]] · [[#通信中断告警|通信中断]]
- **按首字母**：[[#1|1]] · [[#A|A]] · [[#B|B]] · [[#C|C]] · [[#D|D]] · [[#E|E]] · [[#F|F]] · [[#G|G]] · [[#H|H]] · [[#I|I]] · [[#L|L]] · [[#M|M]] · [[#N|N]] · [[#O|O]] · [[#P|P]] · [[#R|R]] · [[#S|S]] · [[#T|T]] · [[#U|U]] · [[#V|V]]
- **[[告警基础概念]]** · [[告警性能基本操作]]
- **[[A-缩略语]]** — 缩略语速查表

---

## 📁 知识库结构

| 目录 | 内容 | 数量 |
|------|------|------|
| `00-概述` | 第1/3章基础概念 | 2 篇 |
| `01-告警信号流` | 第2章各业务信号流 | 4 篇 |
| `02-告警处理` | 第4章全部告警 | 285 篇 |
| `03-性能处理` | 第5章全部性能 | 196 篇 |
| `04-附录` | 附录 A | 1 篇 |

---

## 🏷️ 按业务类型

### CES/E1电路仿真（18 告警 / 23 性能）

**告警：** [[CES_LOFS]] · [[CES_PK_LOS]] · [[CONTEXT_FAIL]] · [[CONTEXT_PACKET_LOS]] · [[E1_AIS]] · [[E1_CASMFL]] · [[E1_CRC]] · [[E1_ES_LIMIT]] · [[E1_LOF]] · [[E1_LOMF]] · [[E1_LOOP]] · [[E1_LOOPL]] · [[E1_LOS]] · [[E1_RAI_MF]] · [[E1_RDI]] · [[E1_RMFAI]] · [[RCONTEXT_ACCESS_FAIL]] · [[RCONTEXT_PACKET_LOS]]

**性能：** [[CONTEXT_EARLY_PKTS]] · [[CONTEXT_LATE_PKTS]] · [[CONTEXT_LOSS_PKTS]] · [[CONTEXT_MALFORMED_PKTS]] · [[CONTEXT_MISORDERDROP_PKTS]] · [[CONTEXT_OVERRUN_PKTS]] · [[CONTEXT_REORDER_PKTS]] · [[CONTEXT_RXLBIT_PKTS]] · [[CONTEXT_RXRBIT_PKTS]] · [[CONTEXT_RX_PKTS]] · [[CONTEXT_TXLBIT_PKTS]] · [[CONTEXT_TXRBIT_PKTS]] · [[CONTEXT_TX_PKTS]] · [[CONTEXT_UNDERRUN_PKTS]] · [[CSES_HP]] · [[CSES_MS]] · [[CSES_RS]] · [[E1_BBE]] · [[E1_CRC]] · [[E1_ES]] · [[E1_HDB3_ERR]] · [[E1_SES]] · [[E1_UAS]]

### FLEXE 灵活以太（18 告警 / 2 性能）

**告警：** [[FLEXE_CB_ERR]] · [[FLEXE_CCM]] · [[FLEXE_CS_LF]] · [[FLEXE_CS_RF]] · [[FLEXE_CV_ERR]] · [[FLEXE_GIDM]] · [[FLEXE_INM]] · [[FLEXE_LF]] · [[FLEXE_LOC]] · [[FLEXE_LOF]] · [[FLEXE_LOGA]] · [[FLEXE_LOM]] · [[FLEXE_MM]] · [[FLEXE_OB_ERR]] · [[FLEXE_RDI]] · [[FLEXE_RF]] · [[FLEXE_RPF]] · [[FLEXE_UNP]]

**性能：** [[FLEXE_BIP]] · [[FLEXE_REI]]

### MPLS-TP/分组（3 告警 / 2 性能）

**告警：** [[APS_MISMATCH]] · [[LOCK_MAIN]] · [[MPLS_LDP_SESSION_DOWN]]

**性能：** [[LM_PACKLOSR_FAR]] · [[LM_PACKLOSR_NEAR]]

### SDH/VC（42 告警 / 2 性能）

**告警：** [[AU_AIS]] · [[AU_LOP]] · [[AU_NPJE_ALARM]] · [[AU_PPJE_ALARM]] · [[HP_AIS]] · [[HP_BBE_LIMIT]] · [[HP_ES_LIMIT]] · [[HP_EXC]] · [[HP_PLM/HP_SLM]] · [[HP_RDI]] · [[HP_SD]] · [[HP_SES_LIMIT]] · [[HP_TIM]] · [[HP_UNEQ]] · [[LOF]] · [[LOF_2M]] · [[MS_AIS]] · [[MS_EXC]] · [[MS_RDI]] · [[MS_SD]] · [[MS_误码越限类告警]] · [[RLOS]] · [[RS_BBE_LIMIT]] · [[RS_ES_LIMIT]] · [[RS_EXC]] · [[RS_LOF]] · [[RS_OOF]] · [[RS_SD]] · [[RS_SES_LIMIT]] · [[RS_TIM]] · [[RS_TIU]] · [[TU_AIS]] · [[TU_LOM]] · [[TU_LOP]] · [[VC_AIS]] · [[VC_CSF]] · [[VC_LCK]] · [[VC_LOC]] · [[VC_MMG]] · [[VC_RDI]] · [[VC_UNM]] · [[VC_UNP]]

**性能：** [[VC_RX_CV]] · [[VC_TX_CV]]

### SDH扩展（12 告警 / 28 性能）

**告警：** [[LP_AIS]] · [[LP_BBE_LIMIT]] · [[LP_ES_LIMIT]] · [[LP_EXC]] · [[LP_LOP]] · [[LP_PLM]] · [[LP_RDI]] · [[LP_SD]] · [[LP_SES_LIMIT]] · [[LP_SLM]] · [[LP_TIM]] · [[LP_UNEQ]]

**性能：** [[BBE_HP]] · [[BBE_LP]] · [[BBE_MS]] · [[BBE_RS]] · [[ES_HP]] · [[ES_LP]] · [[ES_MS]] · [[ES_RS]] · [[FE_CSES_HP]] · [[FE_CSES_LP]] · [[FE_CSES_MS]] · [[FE_ES_HP]] · [[FE_ES_LP]] · [[FE_ES_MS]] · [[FE_SES_HP]] · [[FE_SES_LP]] · [[FE_SES_MS]] · [[REI_HP]] · [[REI_LP]] · [[REI_MS]] · [[SES_HP]] · [[SES_LP]] · [[SES_MS]] · [[SES_RS]] · [[UAS_HP]] · [[UAS_LP]] · [[UAS_MS]] · [[UAS_RS]]

### SPN/MTN（2 告警）

**告警：** [[GID_MISMATCH]] · [[RING_APS_MISMACH]]

### 交换/主控（7 告警）

**告警：** [[M_SWITCH]] · [[REF_CHANGE]] · [[REF_SWITCH]] · [[SWITCH_LOOP]] · [[SWR]] · [[SWTR]] · [[SW_FAIL]]

### 以太网/GE（14 告警 / 4 性能）

**告警：** [[CRC_ERR]] · [[CRC_PACKET_LIMIT]] · [[ETHLB_LOS]] · [[ETH_AIS]] · [[ETH_LCK]] · [[ETH_LOC]] · [[ETH_MMG]] · [[ETH_RDI]] · [[ETH_UNL]] · [[ETH_UNM]] · [[ETH_UNP]] · [[LINK_LOS]] · [[MAC_FLAPPING]] · [[MAC_LIMIT]]

**性能：** [[ALIGNMENT]] · [[CRC_ERR]] · [[ETH_RX_CV]] · [[ETH_TX_CV]]

### 保护倒换操作（3 告警）

**告警：** [[CUR_LOCK]] · [[FORCE_SWITCH]] · [[MANUAL_SWITCH]]

### 光层/光监控（4 告警 / 2 性能）

**告警：** [[LASER_CCT]] · [[LASER_OFF]] · [[LASER_TCT]] · [[LASER_TF]]

**性能：** [[LASER_BIAS]] · [[LASER_TEMP]]

### 其他（21 告警 / 2 性能）

**告警：** [[BKIP_ERR]] · [[EFM_LOS]] · [[EOL]] · [[FAIL]] · [[GFP_LOF]] · [[LACP_UNSELECTED]] · [[LSYN_LOC]] · [[M_系列主备不同步告警]] · [[OOP_HIGH]] · [[OOP_LOW]] · [[PK_LOS]] · [[PPI_LOS]] · [[PPS_ALM]] · [[SCK_LOS/SCLK_LOS]] · [[SD]] · [[SPI_LOS]] · [[SSM_SD]] · [[TF]] · [[TRAF_ONLOAD]] · [[fDISABLE]] · [[fONLY]]

**性能：** [[OFS_RS]] · [[OOP]]

### 分组/MPLS-TP扩展（20 告警 / 8 性能）

**告警：** [[VCLB_LOS]] · [[VPLB_LOS]] · [[VP_AIS]] · [[VP_LCK]] · [[VP_LOC]] · [[VP_MMG]] · [[VP_RDI]] · [[VP_SSF]] · [[VP_UNM]] · [[VP_UNP]] · [[VSLB_LOS]] · [[VS_AIS]] · [[VS_LCK]] · [[VS_LOC]] · [[VS_MMG]] · [[VS_RDI]] · [[VS_SD]] · [[VS_SF]] · [[VS_UNM]] · [[VS_UNP]]

**性能：** [[PJEN_TU]] · [[PJEP_TU]] · [[RPJEN_AU]] · [[RPJEP_AU]] · [[VP_RX_CV]] · [[VP_TX_CV]] · [[VS_RX_CV]] · [[VS_TX_CV]]

### 性能计数器（6 告警 / 68 性能）

**告警：** [[RX_ERR]] · [[RX_FLOW_EWR]] · [[RX_FLOW_TH]] · [[TX_ERR]] · [[TX_FLOW_EWR]] · [[TX_FLOW_TH]]

**性能：** [[FOLLOW_UP_RX]] · [[FOLLOW_UP_RX_ERR]] · [[FOLLOW_UP_TX]] · [[FRAGMENT]] · [[JABBER]] · [[PACKDELAYVAR_NS]] · [[PACKDELAYVAR_S]] · [[PACKDELAY_NS]] · [[PACKDELAY_S]] · [[PACKLOSR_FAR]] · [[PACKLOSR_NEAR]] · [[PDELAY_RESP_FOLLOW_UP_RX]] · [[PDELAY_RESP_FOLLOW_UP_TX]] · [[PDELAY_RESP_RX]] · [[PDELAY_RESP_TX]] · [[PDELY_REQ_RX]] · [[PDELY_REQ_TX]] · [[RX_BAD_BYTES]] · [[RX_BCAST]] · [[RX_BDPK]] · [[RX_BYTES]] · [[RX_CRC_ERR]] · [[RX_DROP]] · [[RX_FILTER_DROP]] · [[RX_FLOW]] · [[RX_GDPK]] · [[RX_GFP]] · [[RX_GFP_ERR]] · [[RX_LOSPC]] · [[RX_MCAST]] · [[RX_OF_DROP]] · [[RX_OK_BYTES]] · [[RX_OTHER_ERR]] · [[RX_PACKS]] · [[RX_PACKS128TO255]] · [[RX_PACKS256TO511]] · [[RX_PACKS64]] · [[RX_PACKS65TO127]] · [[RX_PACKS_1024_TO_1518]] · [[RX_PACKS_1519_TO_MAX]] · [[RX_PACKS_512_TO_1023]] · [[RX_PAUSE]] · [[RX_PKTS]] · [[RX_PPS]] · [[RX_UCAST]] · [[STAT_OSZ]] · [[STAT_USZ]] · [[TX_BAD_BYTES]] · [[TX_BCAST]] · [[TX_BDPK]] · [[TX_BYTES]] · [[TX_FLOW]] · [[TX_GDPK]] · [[TX_GFP]] · [[TX_MCAST]] · [[TX_NONUCAST_PACKS]] · [[TX_OK_BYTES]] · [[TX_PACKS]] · [[TX_PACKS128TO255]] · [[TX_PACKS256TO511]] · [[TX_PACKS64]] · [[TX_PACKS65TO127]] · [[TX_PACKS_1024_TO_1518]] · [[TX_PACKS_1519_TO_MAX]] · [[TX_PACKS_512_TO_1023]] · [[TX_PAUSE]] · [[TX_PPS]] · [[TX_UCAST]]

### 时钟/同步（22 告警 / 36 性能）

**告警：** [[1PPS_LOS]] · [[CLKIN_LOS]] · [[PTP_1PPS_TOD_INPUT_DEGRADATION]] · [[PTP_1PPS_TOD_INPUT_LOS]] · [[PTP_ALM]] · [[PTP_CLK_ALM]] · [[PTP_CLOCK_STATUS_SWITCH]] · [[PTP_CLOCK_UNLOCK]] · [[PTP_GM_CLOCK_SWITCH]] · [[PTP_HARDWARE_FAULT]] · [[PTP_INPUT_DEGRADATION]] · [[PTP_LOS]] · [[PTP_LOS_ANNOUNCE_PACKET]] · [[PTP_LOS_DELAY_RESP_PACKET]] · [[PTP_LOS_SYNC_PACKET]] · [[PTP_OUTPUT_MODUAL_FAULT]] · [[PTP_PASSIVE_OFFSET_OVERFLOW]] · [[PTP_PORT_ALM]] · [[PTP_PORT_LF]] · [[PTP_SLAVE_PORT_SWITCH]] · [[PTP_TEST]] · [[PTP_TOTAL_OFFSET_OVERFLOW]]

**性能：** [[ANNOUNCE_RX]] · [[ANNOUNCE_RX_ERR]] · [[ANNOUNCE_TX]] · [[DELAY_REQ_RX]] · [[DELAY_REQ_RX_ERR]] · [[DELAY_REQ_TX]] · [[DELAY_RESP_RX]] · [[DELAY_RESP_RX_ERR]] · [[DELAY_RESP_TX]] · [[PTP_MEAN_PATH_DELAY_MAX]] · [[PTP_MEAN_PATH_DELAY_MEAN]] · [[PTP_MEAN_PATH_DELAY_MIN]] · [[PTP_MEAN_PATH_DELAY_VALUE]] · [[PTP_MTS_PATH_DELAY_MAX]] · [[PTP_MTS_PATH_DELAY_MEAN]] · [[PTP_MTS_PATH_DELAY_MIN]] · [[PTP_MTS_PATH_DELAY_VALUE]] · [[PTP_OFFSET_MAX]] · [[PTP_OFFSET_MEAN]] · [[PTP_OFFSET_MIN]] · [[PTP_OFFSET_VALUE]] · [[PTP_PASSIVE_OFFSET_MAX]] · [[PTP_PASSIVE_OFFSET_MEAN]] · [[PTP_PASSIVE_OFFSET_MIN]] · [[PTP_PASSIVE_OFFSET_VALUE]] · [[PTP_STM_PATH_DELAY_MAX]] · [[PTP_STM_PATH_DELAY_MEAN]] · [[PTP_STM_PATH_DELAY_MIN]] · [[PTP_STM_PATH_DELAY_VALUE]] · [[PTP_TOTAL_OFFSET_END]] · [[PTP_TOTAL_OFFSET_MEAN]] · [[PTP_TOTAL_OFFSET_PTOP]] · [[PTP_TOTAL_OFFSET_VALUE]] · [[SYNC_RX]] · [[SYNC_RX_ERR]] · [[SYNC_TX]]

### 电源/风扇（10 告警 / 5 性能）

**告警：** [[BACKUP_FAULT]] · [[BAK_5V_FAIL]] · [[FANALM]] · [[POWERALM]] · [[POWERINTERRUPTION]] · [[POWER_LIGHTNING_FAIL]] · [[POWER_LOW_48V]] · [[TEMP_ABNORMAL]] · [[TEMP_OVER]] · [[TEMP_TCT]]

**性能：** [[BAK_5V]] · [[BOARD_POWER]] · [[FAN_CTRM]] · [[FAN_HTEMP]] · [[TEMP]]

### 设备/资源（51 告警 / 12 性能）

**告警：** [[ALN_ERR]] · [[BMC_LOS]] · [[BMC_SW]] · [[CARD_ABSENT]] · [[CARD_INACTIVE]] · [[CARD_MISMATCH]] · [[CARD_SWITCH]] · [[CFG_MISMATCH]] · [[COMFAIL]] · [[CPU_USE_PER_OVER]] · [[CRITICAL_EVENT]] · [[DCVOLDOWN]] · [[DCVOLOVER]] · [[DISK_USE_PER_OVER]] · [[DYING_GASP]] · [[IOP_HIGH]] · [[IOP_LOW]] · [[LAG_DOWN]] · [[LAG_MEMBER_DOWN]] · [[LOOP]] · [[LOOPL]] · [[LOOPL_L]] · [[LOOPL_T]] · [[LOOP_DETECT_ALM]] · [[LOOP_L]] · [[LOOP_T]] · [[LTI]] · [[MCCABORT]] · [[MCCCUTHROUGH]] · [[MCCDISABLE]] · [[MCOMFAIL]] · [[MEM_USE_PER_OVER]] · [[MODULE_ABSENT]] · [[MODULE_MISMATCH]] · [[MODULE_UNAUTHENTICATED]] · [[MON1-n]] · [[NECOMFAIL]] · [[OOCR]] · [[OTRX_ABSENT]] · [[OUTSIDE_PTP_OFFSET_OVERFLOW]] · [[PORT_MIRROR]] · [[PORT_OFF]] · [[PROCESS_BLOCKING]] · [[SHUT_DOWN_48V]] · [[STORAGECARD_FAIL]] · [[SYS_PORT_LOS]] · [[TOD_CRC_ERR]] · [[TOD_LOS]] · [[UNCORR_MEM_ECC_ERR]] · [[VOLT_HIGH/POWER_HIGH_48V]] · [[VOLT_LOW/POWER_LOW_48V]]

**性能：** [[BOARD_TEMP]] · [[CPU_UTILIZATION]] · [[DISK_UTILIZATION]] · [[IOP]] · [[MEM_UTILIZATION]] · [[OUTSIDE_PTP_OFFSET_MAX]] · [[OUTSIDE_PTP_OFFSET_MEAN]] · [[OUTSIDE_PTP_OFFSET_MIN]] · [[OUTSIDE_PTP_OFFSET_VALUE]] · [[RACK_POWER]] · [[RAM_UTILIZATION_CURRENT]] · [[SMART_FAN_L]]

### 路由/L3（32 告警 / 2 性能）

**告警：** [[ARP_BACKUP_FAIL]] · [[BFD_DOWN]] · [[BFD_FULL]] · [[BFD_REMOTE_DOWN]] · [[BGP_BACKWARD_TRANSITION]] · [[BGP_ROUTE_PREFIX_EXC]] · [[BGP_ROUTE_PREFIX_EXC_WARN]] · [[BRIDGE]] · [[IPFRR_BACKUP_FAULT]] · [[IPFRR_FORCE_SWITCH]] · [[IPFRR_LOCK_MAIN]] · [[IPFRR_MANUAL_SWITCH]] · [[IPFRR_SWR]] · [[IPFRR_SWTR]] · [[IPFRR_SW_FAIL]] · [[ISIS_ADJACENCY_DOWN]] · [[OSPF_NBR_STATE_CHANGE]] · [[PREFIX_CONFLICT]] · [[SID_CONFLICT]] · [[V4_ARP_EXC]] · [[V4_ARP_IPCONFLICT]] · [[V4_R_EXC]] · [[V6_ARP_EXC]] · [[V6_NDP_IPCONFLICT]] · [[V6_R_EXC]] · [[VPNFRR_BACKUP_FAULT]] · [[VPNFRR_FORCE_SWITCH]] · [[VPNFRR_LOCK_MAIN]] · [[VPNFRR_MANUAL_SWITCH]] · [[VPNFRR_SWR]] · [[VPNFRR_SWTR]] · [[VPNFRR_SW_FAIL]]

**性能：** [[BFD_RX_PACKS]] · [[BFD_TX_PACKS]]

---

## ⚠️ 按告警级别

> 建议优先处理高级别告警。

### 🔴 紧急（91）

[[1PPS_LOS]] · [[APS_MISMATCH]] · [[AU_LOP]] · [[BAK_5V_FAIL]] · [[BFD_DOWN]] · [[CARD_MISMATCH]]

[[CLKIN_LOS]] · [[CONTEXT_FAIL]] · [[CONTEXT_PACKET_LOS]] · [[CRC_PACKET_LIMIT]] · [[CRITICAL_EVENT]] · [[DCVOLDOWN]]

[[DCVOLOVER]] · [[DISK_USE_PER_OVER]] · [[DYING_GASP]] · [[E1_CASMFL]] · [[E1_LOF]] · [[E1_LOMF]]

[[E1_LOS]] · [[EFM_LOS]] · [[ETH_LOC]] · [[FAIL]] · [[FANALM]] · [[FLEXE_CCM]]

[[FLEXE_INM]] · [[FLEXE_LF]] · [[FLEXE_LOC]] · [[FLEXE_LOF]] · [[FLEXE_LOGA]] · [[FLEXE_LOM]]

[[FLEXE_MM]] · [[FLEXE_OB_ERR]] · [[FLEXE_RDI]] · [[FLEXE_RF]] · [[GID_MISMATCH]] · [[HP_SD]]

[[HP_TIM]] · [[IPFRR_SW_FAIL]] · [[LACP_UNSELECTED]] · [[LAG_DOWN]] · [[LASER_OFF]] · [[LASER_TF]]

[[LINK_LOS]] · [[LOF]] · [[LOF_2M]] · [[LP_LOP]] · [[LP_SLM]] · [[LP_TIM]]

[[LSYN_LOC]] · [[LTI]] · [[MON1-n]] · [[MS_EXC]] · [[OOCR]] · [[OTRX_ABSENT]]

[[PK_LOS]] · [[POWERALM]] · [[POWERINTERRUPTION]] · [[POWER_LIGHTNING_FAIL]] · [[POWER_LOW_48V]] · [[PPI_LOS]]

[[PTP_1PPS_TOD_INPUT_LOS]] · [[PTP_CLOCK_UNLOCK]] · [[PTP_HARDWARE_FAULT]] · [[PTP_LOS]] · [[PTP_OUTPUT_MODUAL_FAULT]] · [[RING_APS_MISMACH]]

[[RLOS]] · [[RS_EXC]] · [[RS_LOF]] · [[RS_OOF]] · [[RS_SD]] · [[RS_TIM]]

[[RS_TIU]] · [[SHUT_DOWN_48V]] · [[SPI_LOS]] · [[SSM_SD]] · [[STORAGECARD_FAIL]] · [[SW_FAIL]]

[[SYS_PORT_LOS]] · [[TEMP_ABNORMAL]] · [[TEMP_OVER]] · [[TEMP_TCT]] · [[TF]] · [[TU_LOM]]

[[TU_LOP]] · [[UNCORR_MEM_ECC_ERR]] · [[VC_LOC]] · [[VP_LOC]] · [[VP_SSF]] · [[VS_LCK]]

[[VS_LOC]]

### 🟠 主要（36）

[[ARP_BACKUP_FAIL]] · [[AU_NPJE_ALARM]] · [[AU_PPJE_ALARM]] · [[BFD_FULL]] · [[BFD_REMOTE_DOWN]] · [[BGP_ROUTE_PREFIX_EXC]]

[[CES_LOFS]] · [[CES_PK_LOS]] · [[E1_CRC]] · [[HP_EXC]] · [[IOP_HIGH]] · [[IOP_LOW]]

[[ISIS_ADJACENCY_DOWN]] · [[LAG_MEMBER_DOWN]] · [[LP_EXC]] · [[OOP_HIGH]] · [[OOP_LOW]] · [[PPS_ALM]]

[[PREFIX_CONFLICT]] · [[PTP_1PPS_TOD_INPUT_DEGRADATION]] · [[PTP_CLK_ALM]] · [[PTP_INPUT_DEGRADATION]] · [[PTP_LOS_ANNOUNCE_PACKET]] · [[PTP_LOS_DELAY_RESP_PACKET]]

[[PTP_LOS_SYNC_PACKET]] · [[PTP_PORT_ALM]] · [[PTP_PORT_LF]] · [[RX_FLOW_TH]] · [[SD]] · [[SID_CONFLICT]]

[[TOD_CRC_ERR]] · [[TOD_LOS]] · [[TX_FLOW_TH]] · [[V4_ARP_IPCONFLICT]] · [[VS_SD]] · [[VS_SF]]

### 🟡 次要（64）

[[ALN_ERR]] · [[AU_AIS]] · [[BGP_ROUTE_PREFIX_EXC_WARN]] · [[BRIDGE]] · [[CRC_ERR]] · [[E1_AIS]]

[[E1_RAI_MF]] · [[E1_RDI]] · [[E1_RMFAI]] · [[ETH_AIS]] · [[ETH_MMG]] · [[ETH_RDI]]

[[ETH_UNL]] · [[ETH_UNM]] · [[ETH_UNP]] · [[FLEXE_CS_LF]] · [[FLEXE_CS_RF]] · [[FLEXE_CV_ERR]]

[[FLEXE_RPF]] · [[FLEXE_UNP]] · [[GFP_LOF]] · [[HP_AIS]] · [[HP_RDI]] · [[HP_UNEQ]]

[[IPFRR_SWR]] · [[LASER_CCT]] · [[LASER_TCT]] · [[LP_AIS]] · [[LP_PLM]] · [[LP_RDI]]

[[LP_SD]] · [[LP_UNEQ]] · [[MS_AIS]] · [[MS_RDI]] · [[MS_SD]] · [[OUTSIDE_PTP_OFFSET_OVERFLOW]]

[[PTP_ALM]] · [[PTP_PASSIVE_OFFSET_OVERFLOW]] · [[PTP_TOTAL_OFFSET_OVERFLOW]] · [[RCONTEXT_ACCESS_FAIL]] · [[RCONTEXT_PACKET_LOS]] · [[RX_ERR]]

[[SWR]] · [[SWTR]] · [[TU_AIS]] · [[TX_ERR]] · [[V6_NDP_IPCONFLICT]] · [[VC_AIS]]

[[VC_CSF]] · [[VC_MMG]] · [[VC_RDI]] · [[VC_UNM]] · [[VC_UNP]] · [[VPNFRR_SWR]]

[[VP_AIS]] · [[VP_MMG]] · [[VP_RDI]] · [[VP_UNM]] · [[VP_UNP]] · [[VS_AIS]]

[[VS_MMG]] · [[VS_RDI]] · [[VS_UNM]] · [[VS_UNP]]

### 🔵 提示（85）

[[BACKUP_FAULT]] · [[BGP_BACKWARD_TRANSITION]] · [[BKIP_ERR]] · [[BMC_LOS]] · [[BMC_SW]] · [[CARD_INACTIVE]]

[[CARD_SWITCH]] · [[CFG_MISMATCH]] · [[CPU_USE_PER_OVER]] · [[CUR_LOCK]] · [[E1_ES_LIMIT]] · [[E1_LOOP]]

[[E1_LOOPL]] · [[EOL]] · [[ETHLB_LOS]] · [[ETH_LCK]] · [[FLEXE_CB_ERR]] · [[FLEXE_GIDM]]

[[FORCE_SWITCH]] · [[HP_BBE_LIMIT]] · [[HP_ES_LIMIT]] · [[HP_SES_LIMIT]] · [[IPFRR_BACKUP_FAULT]] · [[IPFRR_FORCE_SWITCH]]

[[IPFRR_LOCK_MAIN]] · [[IPFRR_MANUAL_SWITCH]] · [[IPFRR_SWTR]] · [[LOCK_MAIN]] · [[LOOP]] · [[LOOPL]]

[[LOOPL_L]] · [[LOOPL_T]] · [[LOOP_DETECT_ALM]] · [[LOOP_L]] · [[LOOP_T]] · [[LP_BBE_LIMIT]]

[[LP_ES_LIMIT]] · [[LP_SES_LIMIT]] · [[MAC_FLAPPING]] · [[MAC_LIMIT]] · [[MANUAL_SWITCH]] · [[MCCABORT]]

[[MCCCUTHROUGH]] · [[MCCDISABLE]] · [[MEM_USE_PER_OVER]] · [[MODULE_ABSENT]] · [[MODULE_MISMATCH]] · [[MODULE_UNAUTHENTICATED]]

[[MPLS_LDP_SESSION_DOWN]] · [[MS_误码越限类告警]] · [[M_SWITCH]] · [[OSPF_NBR_STATE_CHANGE]] · [[PORT_MIRROR]] · [[PORT_OFF]]

[[PROCESS_BLOCKING]] · [[PTP_CLOCK_STATUS_SWITCH]] · [[PTP_GM_CLOCK_SWITCH]] · [[PTP_SLAVE_PORT_SWITCH]] · [[PTP_TEST]] · [[REF_CHANGE]]

[[REF_SWITCH]] · [[RS_BBE_LIMIT]] · [[RS_ES_LIMIT]] · [[RS_SES_LIMIT]] · [[RX_FLOW_EWR]] · [[SWITCH_LOOP]]

[[TRAF_ONLOAD]] · [[TX_FLOW_EWR]] · [[V4_ARP_EXC]] · [[V4_R_EXC]] · [[V6_ARP_EXC]] · [[V6_R_EXC]]

[[VCLB_LOS]] · [[VC_LCK]] · [[VPLB_LOS]] · [[VPNFRR_BACKUP_FAULT]] · [[VPNFRR_FORCE_SWITCH]] · [[VPNFRR_LOCK_MAIN]]

[[VPNFRR_MANUAL_SWITCH]] · [[VPNFRR_SWTR]] · [[VPNFRR_SW_FAIL]] · [[VP_LCK]] · [[VSLB_LOS]] · [[fDISABLE]]

[[fONLY]]

### ⚪ 通信中断（4）

[[CARD_ABSENT]] · [[COMFAIL]] · [[MCOMFAIL]] · [[NECOMFAIL]]

---

## 🔤 按首字母（告警/事件）

### 1（1）

[[1PPS_LOS]]

### A（7）

[[ALN_ERR]] · [[APS_MISMATCH]] · [[ARP_BACKUP_FAIL]] · [[AU_AIS]] · [[AU_LOP]] · [[AU_NPJE_ALARM]]

[[AU_PPJE_ALARM]]

### B（12）

[[BACKUP_FAULT]] · [[BAK_5V_FAIL]] · [[BFD_DOWN]] · [[BFD_FULL]] · [[BFD_REMOTE_DOWN]] · [[BGP_BACKWARD_TRANSITION]]

[[BGP_ROUTE_PREFIX_EXC]] · [[BGP_ROUTE_PREFIX_EXC_WARN]] · [[BKIP_ERR]] · [[BMC_LOS]] · [[BMC_SW]] · [[BRIDGE]]

### C（16）

[[CARD_ABSENT]] · [[CARD_INACTIVE]] · [[CARD_MISMATCH]] · [[CARD_SWITCH]] · [[CES_LOFS]] · [[CES_PK_LOS]]

[[CFG_MISMATCH]] · [[CLKIN_LOS]] · [[COMFAIL]] · [[CONTEXT_FAIL]] · [[CONTEXT_PACKET_LOS]] · [[CPU_USE_PER_OVER]]

[[CRC_ERR]] · [[CRC_PACKET_LIMIT]] · [[CRITICAL_EVENT]] · [[CUR_LOCK]]

### D（4）

[[DCVOLDOWN]] · [[DCVOLOVER]] · [[DISK_USE_PER_OVER]] · [[DYING_GASP]]

### E（23）

[[E1_AIS]] · [[E1_CASMFL]] · [[E1_CRC]] · [[E1_ES_LIMIT]] · [[E1_LOF]] · [[E1_LOMF]]

[[E1_LOOP]] · [[E1_LOOPL]] · [[E1_LOS]] · [[E1_RAI_MF]] · [[E1_RDI]] · [[E1_RMFAI]]

[[EFM_LOS]] · [[EOL]] · [[ETHLB_LOS]] · [[ETH_AIS]] · [[ETH_LCK]] · [[ETH_LOC]]

[[ETH_MMG]] · [[ETH_RDI]] · [[ETH_UNL]] · [[ETH_UNM]] · [[ETH_UNP]]

### F（23）

[[FAIL]] · [[FANALM]] · [[FLEXE_CB_ERR]] · [[FLEXE_CCM]] · [[FLEXE_CS_LF]] · [[FLEXE_CS_RF]]

[[FLEXE_CV_ERR]] · [[FLEXE_GIDM]] · [[FLEXE_INM]] · [[FLEXE_LF]] · [[FLEXE_LOC]] · [[FLEXE_LOF]]

[[FLEXE_LOGA]] · [[FLEXE_LOM]] · [[FLEXE_MM]] · [[FLEXE_OB_ERR]] · [[FLEXE_RDI]] · [[FLEXE_RF]]

[[FLEXE_RPF]] · [[FLEXE_UNP]] · [[FORCE_SWITCH]] · [[fDISABLE]] · [[fONLY]]

### G（2）

[[GFP_LOF]] · [[GID_MISMATCH]]

### H（10）

[[HP_AIS]] · [[HP_BBE_LIMIT]] · [[HP_ES_LIMIT]] · [[HP_EXC]] · [[HP_PLM/HP_SLM]] · [[HP_RDI]]

[[HP_SD]] · [[HP_SES_LIMIT]] · [[HP_TIM]] · [[HP_UNEQ]]

### I（10）

[[IOP_HIGH]] · [[IOP_LOW]] · [[IPFRR_BACKUP_FAULT]] · [[IPFRR_FORCE_SWITCH]] · [[IPFRR_LOCK_MAIN]] · [[IPFRR_MANUAL_SWITCH]]

[[IPFRR_SWR]] · [[IPFRR_SWTR]] · [[IPFRR_SW_FAIL]] · [[ISIS_ADJACENCY_DOWN]]

### L（32）

[[LACP_UNSELECTED]] · [[LAG_DOWN]] · [[LAG_MEMBER_DOWN]] · [[LASER_CCT]] · [[LASER_OFF]] · [[LASER_TCT]]

[[LASER_TF]] · [[LINK_LOS]] · [[LOCK_MAIN]] · [[LOF]] · [[LOF_2M]] · [[LOOP]]

[[LOOPL]] · [[LOOPL_L]] · [[LOOPL_T]] · [[LOOP_DETECT_ALM]] · [[LOOP_L]] · [[LOOP_T]]

[[LP_AIS]] · [[LP_BBE_LIMIT]] · [[LP_ES_LIMIT]] · [[LP_EXC]] · [[LP_LOP]] · [[LP_PLM]]

[[LP_RDI]] · [[LP_SD]] · [[LP_SES_LIMIT]] · [[LP_SLM]] · [[LP_TIM]] · [[LP_UNEQ]]

[[LSYN_LOC]] · [[LTI]]

### M（20）

[[MAC_FLAPPING]] · [[MAC_LIMIT]] · [[MANUAL_SWITCH]] · [[MCCABORT]] · [[MCCCUTHROUGH]] · [[MCCDISABLE]]

[[MCOMFAIL]] · [[MEM_USE_PER_OVER]] · [[MODULE_ABSENT]] · [[MODULE_MISMATCH]] · [[MODULE_UNAUTHENTICATED]] · [[MON1-n]]

[[MPLS_LDP_SESSION_DOWN]] · [[MS_AIS]] · [[MS_EXC]] · [[MS_RDI]] · [[MS_SD]] · [[MS_误码越限类告警]]

[[M_SWITCH]] · [[M_系列主备不同步告警]]

### N（1）

[[NECOMFAIL]]

### O（6）

[[OOCR]] · [[OOP_HIGH]] · [[OOP_LOW]] · [[OSPF_NBR_STATE_CHANGE]] · [[OTRX_ABSENT]] · [[OUTSIDE_PTP_OFFSET_OVERFLOW]]

### P（31）

[[PK_LOS]] · [[PORT_MIRROR]] · [[PORT_OFF]] · [[POWERALM]] · [[POWERINTERRUPTION]] · [[POWER_LIGHTNING_FAIL]]

[[POWER_LOW_48V]] · [[PPI_LOS]] · [[PPS_ALM]] · [[PREFIX_CONFLICT]] · [[PROCESS_BLOCKING]] · [[PTP_1PPS_TOD_INPUT_DEGRADATION]]

[[PTP_1PPS_TOD_INPUT_LOS]] · [[PTP_ALM]] · [[PTP_CLK_ALM]] · [[PTP_CLOCK_STATUS_SWITCH]] · [[PTP_CLOCK_UNLOCK]] · [[PTP_GM_CLOCK_SWITCH]]

[[PTP_HARDWARE_FAULT]] · [[PTP_INPUT_DEGRADATION]] · [[PTP_LOS]] · [[PTP_LOS_ANNOUNCE_PACKET]] · [[PTP_LOS_DELAY_RESP_PACKET]] · [[PTP_LOS_SYNC_PACKET]]

[[PTP_OUTPUT_MODUAL_FAULT]] · [[PTP_PASSIVE_OFFSET_OVERFLOW]] · [[PTP_PORT_ALM]] · [[PTP_PORT_LF]] · [[PTP_SLAVE_PORT_SWITCH]] · [[PTP_TEST]]

[[PTP_TOTAL_OFFSET_OVERFLOW]]

### R（18）

[[RCONTEXT_ACCESS_FAIL]] · [[RCONTEXT_PACKET_LOS]] · [[REF_CHANGE]] · [[REF_SWITCH]] · [[RING_APS_MISMACH]] · [[RLOS]]

[[RS_BBE_LIMIT]] · [[RS_ES_LIMIT]] · [[RS_EXC]] · [[RS_LOF]] · [[RS_OOF]] · [[RS_SD]]

[[RS_SES_LIMIT]] · [[RS_TIM]] · [[RS_TIU]] · [[RX_ERR]] · [[RX_FLOW_EWR]] · [[RX_FLOW_TH]]

### S（12）

[[SCK_LOS/SCLK_LOS]] · [[SD]] · [[SHUT_DOWN_48V]] · [[SID_CONFLICT]] · [[SPI_LOS]] · [[SSM_SD]]

[[STORAGECARD_FAIL]] · [[SWITCH_LOOP]] · [[SWR]] · [[SWTR]] · [[SW_FAIL]] · [[SYS_PORT_LOS]]

### T（13）

[[TEMP_ABNORMAL]] · [[TEMP_OVER]] · [[TEMP_TCT]] · [[TF]] · [[TOD_CRC_ERR]] · [[TOD_LOS]]

[[TRAF_ONLOAD]] · [[TU_AIS]] · [[TU_LOM]] · [[TU_LOP]] · [[TX_ERR]] · [[TX_FLOW_EWR]]

[[TX_FLOW_TH]]

### U（1）

[[UNCORR_MEM_ECC_ERR]]

### V（43）

[[V4_ARP_EXC]] · [[V4_ARP_IPCONFLICT]] · [[V4_R_EXC]] · [[V6_ARP_EXC]] · [[V6_NDP_IPCONFLICT]] · [[V6_R_EXC]]

[[VCLB_LOS]] · [[VC_AIS]] · [[VC_CSF]] · [[VC_LCK]] · [[VC_LOC]] · [[VC_MMG]]

[[VC_RDI]] · [[VC_UNM]] · [[VC_UNP]] · [[VOLT_HIGH/POWER_HIGH_48V]] · [[VOLT_LOW/POWER_LOW_48V]] · [[VPLB_LOS]]

[[VPNFRR_BACKUP_FAULT]] · [[VPNFRR_FORCE_SWITCH]] · [[VPNFRR_LOCK_MAIN]] · [[VPNFRR_MANUAL_SWITCH]] · [[VPNFRR_SWR]] · [[VPNFRR_SWTR]]

[[VPNFRR_SW_FAIL]] · [[VP_AIS]] · [[VP_LCK]] · [[VP_LOC]] · [[VP_MMG]] · [[VP_RDI]]

[[VP_SSF]] · [[VP_UNM]] · [[VP_UNP]] · [[VSLB_LOS]] · [[VS_AIS]] · [[VS_LCK]]

[[VS_LOC]] · [[VS_MMG]] · [[VS_RDI]] · [[VS_SD]] · [[VS_SF]] · [[VS_UNM]]

[[VS_UNP]]

---

## 📈 统计概览

- 告警条目：**285**
- 事件条目：**0**
- 性能条目：**196**
- 缩略语：**148**
- 有"告警级别"标注的告警：**285** / 285

---
> 最后更新：由 `build_kb.py --manual R800-A02` + `generate_kb.py` 自动生成。
