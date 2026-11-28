---
类型: 索引
标题: MOC 首页
tags: [#MOC, #索引]
---

# 📊 OTN/POTN 告警与性能知识库

> Map of Content — 本知识库的导航中枢。
> 源文档：《FonsWeaver 780 系列 告警与性能参考》（285 页，235 个告警 + 163 个性能 + 6 个附录）

## 🔍 快速入口

- **[[README|📖 知识库说明]]** — 如何使用本知识库
- **按业务类型**：[[#MPLS-TP/分组|MPLS-TP/分组]] · [[#OTN/OTU/ODU|OTN/OTU/ODU]] · [[#SDH/VC|SDH/VC]] · [[#以太网/GE|以太网/GE]] · [[#保护/APS|保护/APS]] · [[#光层/光监控|光层/光监控]] · [[#其他|其他]] · [[#时钟/同步|时钟/同步]] · [[#电源/风扇|电源/风扇]]
- **按告警级别**：[[#紧急告警|紧急]] · [[#主要告警|主要]] · [[#次要告警|次要]] · [[#提示告警|提示]]
- **按首字母**：[[#A|A]] · [[#B|B]] · [[#C|C]] · [[#D|D]] · [[#E|E]] · [[#F|F]] · [[#G|G]] · [[#H|H]] · [[#I|I]] · [[#K|K]] · [[#L|L]] · [[#M|M]] · [[#N|N]] · [[#O|O]] · [[#P|P]] · [[#R|R]] · [[#S|S]] · [[#T|T]] · [[#V|V]] · [[#W|W]] · [[#X|X]]
- **[[告警基础概念]]** · [[告警抑制关系]] · [[告警性能线路号]] · [[监控告警和性能]]
- **[[F-缩略语]]** — 缩略语速查表

---

## 📁 知识库结构

| 目录 | 内容 | 数量 |
|------|------|------|
| `00-概述` | 第1-5章基础概念 | 4 篇 |
| `01-告警信号流` | 第4章各业务信号流 | 7 篇 |
| `02-告警处理` | 第6章全部告警 | 235 篇 |
| `03-性能处理` | 第7章全部性能 | 163 篇 |
| `04-附录` | 附录 A-F | 6 篇 |

---

## 🏷️ 按业务类型

### MPLS-TP/分组（3 告警 / 1 性能）

**告警：** [[APS_MISMATCH]] · [[LOCK_BAK]] · [[LOCK_MAIN]]

**性能：** [[APS_NUM]]

### OTN/OTU/ODU（2 告警 / 4 性能）

**告警：** [[FEC_C_SD]] · [[FEC_D_SD]]

**性能：** [[FEC_CORR0]] · [[FEC_CORR1]] · [[FEC_DISCORR]] · [[FEC_OFS]]

### SDH/VC（50 告警 / 0 性能）

**告警：** [[AU_AIS]] · [[AU_LOP]] · [[AU_NPJE_ALARM]] · [[AU_PPJE_ALARM]] · [[HP_AIS]] · [[HP_BBE_LIMIT]] · [[HP_DEG]] · [[HP_ES_LIMIT]] · [[HP_EXC]] · [[HP_NPJE_ALARM]] · [[HP_PLM/HP_SLM]] · [[HP_PPJE_ALARM]] · [[HP_RDI]] · [[HP_SD]] · [[HP_SES_LIMIT]] · [[HP_SLM]] · [[HP_TIM]] · [[HP_TIU]] · [[HP_UNEQ]] · [[LOF]] · [[LOS]] · [[MS_AIS]] · [[MS_BBE_LIMIT]] · [[MS_CUR_LOCK]] · [[MS_DEG]] · [[MS_ES_LIMIT]] · [[MS_EXC]] · [[MS_FORCE_SWITCH]] · [[MS_RDI]] · [[MS_SD]] · [[MS_SES_LIMIT/MS_ES_LIMIT/ MS_BBE_LIMIT/MS_UAS_LIMIT]] · [[MS_WORK_LOCK]] · [[RLOS]] · [[RS_BBE_LIMIT]] · [[RS_DEG]] · [[RS_ES_LIMIT]] · [[RS_EXC]] · [[RS_LOC]] · [[RS_LOF]] · [[RS_OOF]] · [[RS_SD]] · [[RS_SES_LIMIT]] · [[RS_SF]] · [[RS_TIM]] · [[RS_TIU]] · [[TU_AIS]] · [[TU_LOM]] · [[TU_LOP]] · [[TU_NPJE_ALARM]] · [[TU_PPJE_ALARM]]

### 以太网/GE（3 告警 / 2 性能）

**告警：** [[CRC_ERR]] · [[LINK_LOS]] · [[MAC_REP]]

**性能：** [[ALIGNMENT]] · [[CRC_ERR]]

### 保护/APS（0 告警 / 2 性能）

**性能：** [[PSC]] · [[PSD]]

### 光层/光监控（4 告警 / 5 性能）

**告警：** [[LASER_CCT]] · [[LASER_OFF]] · [[LASER_TCT]] · [[LASER_TF]]

**性能：** [[LASER_BIAS]] · [[LASER_TEC]] · [[LASER_TEMP]] · [[RX_POWER]] · [[TX_POWER]]

### 其他（160 告警 / 141 性能）

**告警：** [[AIS]] · [[ALN_ERR]] · [[BCS]] · [[BKIP_ERR]] · [[BOARD_ERR]] · [[BRIDGE]] · [[BW_LIMIT]] · [[CARD_ABSENT]] · [[CARD_SWITCH]] · [[CARD_TCT]] · [[CASETEMP]] · [[CC_FAIL]] · [[CES_LOFS]] · [[CFG_MISMATCH]] · [[CFG_MISMATH]] · [[CFG_NOT_SAVE]] · [[COMEBRK]] · [[COMFAIL]] · [[COMMUN_FAIL]] · [[COM_ABN]] · [[CONTEXT_PACKET_LOS]] · [[CPU_USE_PER_OVER]] · [[DBL_FAIL]] · [[DCCABORT]] · [[DCCCUTTHROUGH]] · [[DCCDISABLE]] · [[DCVOLDOWN]] · [[DCVOLOVER]] · [[DISK_EOL]] · [[DISK_USE_PER_OVER]] · [[E1_AIS]] · [[E1_CASMFL]] · [[E1_CRC]] · [[E1_ES_LIMIT]] · [[E1_FREQ_LIMIT]] · [[E1_LOF]] · [[E1_LOS]] · [[E1_RDI]] · [[E1_RMFAI]] · [[EYESAFE]] · [[FAIL]] · [[FCS_ERR]] · [[FF_LOS]] · [[FORCE_SWITCH]] · [[GFP_CSF]] · [[GFP_EXIM]] · [[GFP_LFD]] · [[GFP_LOF]] · [[GFP_OOF]] · [[GFP_PTIM]] · [[GFP_UPM]] · [[HALF_DUPLEX]] · [[IOP_HIGH]] · [[IOP_LOW]] · [[K1K2_MISMATCH]] · [[LCAS_CTRL_ERR]] · [[LCAS_FAIL]] · [[LDMANOFF]] · [[LOOP]] · [[LOOPL]] · [[LOOPL_L]] · [[LOOPL_T]] · [[LOOP_L]] · [[LOOP_T]] · [[LP_AIS]] · [[LP_BBE_LIMIT]] · [[LP_DEG]] · [[LP_ES_LIMIT]] · [[LP_EXC]] · [[LP_LOP]] · [[LP_PLM]] · [[LP_RDI]] · [[LP_RFI]] · [[LP_SD]] · [[LP_SES_LIMIT]] · [[LP_SLM]] · [[LP_TIM]] · [[LP_UNEQ]] · [[LSYN_LOC]] · [[LTI]] · [[MANUAL_CONTROL]] · [[MANUAL_SWITCH]] · [[MEM_USE_PER_OVER]] · [[MIS_CON]] · [[MON1～6]] · [[M_BADDRDIF]] · [[M_BAREADIF]] · [[M_BCFGRDIF]] · [[M_BCROSDIF]] · [[M_BCTRDIF]] · [[M_BDCCDIF]] · [[M_BDCCIRDIF]] · [[M_BFENBDIF]] · [[M_BMCFRDIF]] · [[M_BSTRURDIF]] · [[M_SDCCSFDIF]] · [[M_SWITCH]] · [[NBR_DOWN]] · [[NODE_OF]] · [[NSCLK]] · [[OOCR]] · [[OOF]] · [[OOP_HIGH]] · [[OOP_LOW]] · [[OTRX_ABSENT]] · [[PATTERN_LOSS]] · [[PBRS_ENABLE]] · [[PK_LOS]] · [[PLH_ERR]] · [[PORT_MIRROR]] · [[PPHY_OFF]] · [[PPI_AIS]] · [[PPI_LOS]] · [[PRIMARY_DOWN]] · [[PROCESS_BLOCKING]] · [[PROT_DIF]] · [[PUMP_SD]] · [[RCONTEXT_ACCESS_FAIL]] · [[RCONTEXT_PACKET_LOS]] · [[RF]] · [[RPR_SWITCH_FS]] · [[RPR_SWITCH_MS]] · [[RPR_SWITCH_STEERING]] · [[RPR_SWITCH_WRAPPING]] · [[RX_ERR]] · [[RX_FORCE_SWITCH]] · [[RX_LOCK_MAIN]] · [[RX_LOOP_MDDLINE]] · [[RX_MANUAL_SWITCH]] · [[RX_P_TO_W]] · [[RX_SWTR]] · [[RX_SW_FAIL]] · [[RX_W_TO_P]] · [[R_LIMIT]] · [[SCK_LOS/SCLK_LOS]] · [[SES_LIMIT]] · [[SET_ABN]] · [[SHORT_ERR]] · [[SHUT_DOWN_48V]] · [[SPBW_EMPTY]] · [[SWITCH_LOOP]] · [[SWR]] · [[SWTR]] · [[SW_FAIL]] · [[TEC_CT]] · [[TEL_FAIL]] · [[TF]] · [[TOPO_DIF]] · [[TRAF_ONLOAD]] · [[TX_ERR]] · [[TX_LOOP_MDDHOST]] · [[T_LIMIT]] · [[VCAT_LOA]] · [[VOLT_HIGH]] · [[VOLT_LOW]] · [[WAN_ELOOP]] · [[WAN_ILOOP]] · [[XC_ABSENT]] · [[fDISABLE]] · [[fONLY]]

**性能：** [[BBE_HP]] · [[BBE_LP]] · [[BBE_MS]] · [[BBE_RS]] · [[BOARD_TEMP]] · [[CASETEMP]] · [[CHAN_BER]] · [[CONTEXT_EARLY_PKTS]] · [[CONTEXT_LATE_PKTS]] · [[CONTEXT_LOSS_PKTS]] · [[CONTEXT_MALFORMED_PKTS]] · [[CONTEXT_MISORDERDROP_PKTS]] · [[CONTEXT_OVERRUN_PKTS]] · [[CONTEXT_REORDER_PKTS]] · [[CONTEXT_RXLBIT_PKTS]] · [[CONTEXT_RXRBIT_PKTS]] · [[CONTEXT_RX_PKTS]] · [[CONTEXT_TXLBIT_PKTS]] · [[CONTEXT_TXRBIT_PKTS]] · [[CONTEXT_TX_PKTS]] · [[CONTEXT_UNDERRUN_PKTS]] · [[CORR_TOTAL]] · [[CPU_UTILIZATION]] · [[CSES_HP]] · [[CSES_LP]] · [[CSES_MS]] · [[CSES_RS]] · [[DC_OUTPUT_POWER]] · [[DECD_BER]] · [[DISK_UTILIZATION]] · [[E1_BBE]] · [[E1_ES]] · [[E1_FREQ_OFFSET]] · [[E1_SES]] · [[E1_UAS]] · [[EG_FRAME]] · [[ERR_FR]] · [[ES_HP]] · [[ES_LP]] · [[ES_MS]] · [[ES_RS]] · [[FE_CSES_HP]] · [[FE_CSES_LP]] · [[FE_CSES_MS]] · [[FE_ES_HP]] · [[FE_ES_LP]] · [[FE_ES_MS]] · [[FE_SES_HP]] · [[FE_SES_LP]] · [[FE_SES_MS]] · [[FOLLOW_UP_RX]] · [[FOLLOW_UP_TX]] · [[FRAGMENT]] · [[HDB3CV]] · [[IG_FRAME]] · [[IOP]] · [[JABBER]] · [[MEMORY_FREE、MEMORY_TOTAL、MEMORY_USED]] · [[NEW_OLSA_NUM]] · [[NEW_RLSA_NUM]] · [[OFS_RS]] · [[OOP]] · [[PJEN_AU]] · [[PJEN_HP]] · [[PJEN_TU]] · [[PJEP_AU]] · [[PJEP_HP]] · [[PJEP_TU]] · [[RACK_POWER]] · [[RAM_UTILIZATION_CURRENT]] · [[REI_HP]] · [[REI_LP]] · [[REI_MS]] · [[REROUT_NUM]] · [[RPJEN_AU]] · [[RPJEP_AU]] · [[RX_ALI]] · [[RX_BAD_BYTES]] · [[RX_BCAST]] · [[RX_BDPK]] · [[RX_BW_UTILIZATION]] · [[RX_BYTES]] · [[RX_DROP]] · [[RX_FLOW]] · [[RX_GDPK]] · [[RX_GFP]] · [[RX_GFP_ERR]] · [[RX_GFP_PACKS]] · [[RX_MCAST]] · [[RX_OK_BYTES]] · [[RX_PACKS]] · [[RX_PACKS128TO255]] · [[RX_PACKS256TO511]] · [[RX_PACKS64]] · [[RX_PACKS65TO127]] · [[RX_PACKS_1024_TO_1518]] · [[RX_PACKS_1519_TO_MAX]] · [[RX_PACKS_512_TO_1023]] · [[RX_PAUSE]] · [[RX_PPS]] · [[RX_UCAST]] · [[SC_NUM]] · [[SES_HP]] · [[SES_LP]] · [[SES_MS]] · [[SES_RS]] · [[SPC_NUM]] · [[SPEED]] · [[STAT_OSZ]] · [[STAT_USZ]] · [[SUCC_LSP_NUM]] · [[TRY_LSP_NUM]] · [[TX_BAD_BYTES]] · [[TX_BCAST]] · [[TX_BDPK]] · [[TX_BW_UTILIZATION]] · [[TX_BYTES]] · [[TX_ERR]] · [[TX_FLOW]] · [[TX_GDPK]] · [[TX_GFP]] · [[TX_GFP_PACKS]] · [[TX_MCAST]] · [[TX_PACKS]] · [[TX_PACKS128TO255]] · [[TX_PACKS256TO511]] · [[TX_PACKS64]] · [[TX_PACKS65TO127]] · [[TX_PACKS_1024_TO_1518]] · [[TX_PACKS_1519_TO_MAX]] · [[TX_PACKS_512_TO_1023]] · [[TX_PAUSE]] · [[TX_PAUSE_PACKS]] · [[TX_PPS]] · [[TX_UCAST]] · [[UAS_HP]] · [[UAS_LP]] · [[UAS_MS]] · [[UAS_RS]] · [[UNSUCC_LSP_NUM]] · [[VT_NUM]]

### 时钟/同步（0 告警 / 6 性能）

**性能：** [[ANNOUNCE_RX]] · [[ANNOUNCE_TX]] · [[DELAY_REQ_RX]] · [[DELAY_REQ_TX]] · [[DELAY_RESP_RX]] · [[DELAY_RESP_TX]]

### 电源/风扇（13 告警 / 2 性能）

**告警：** [[BACKUP_DOWN]] · [[BACKUP_FAULT]] · [[FANALAM]] · [[FANALM]] · [[POWERALM]] · [[POWERALM1V2]] · [[POWERALM1V3]] · [[POWERALM1V5]] · [[POWERALM1V8]] · [[POWER_LIGHTING_FAIL]] · [[POWER_MODULE_INPUT_FAIL]] · [[TEMP_OVER]] · [[TEMP_TCT]]

**性能：** [[POWER]] · [[TEMP]]

---

## ⚠️ 按告警级别

> 建议优先处理高级别告警。

### 🔴 紧急告警（79）

[[APS_MISMATCH]] · [[AU_LOP]] · [[BOARD_ERR]] · [[CARD_TCT]] · [[CC_FAIL]] · [[COM_ABN]]

[[CONTEXT_PACKET_LOS]] · [[DBL_FAIL]] · [[DCVOLDOWN]] · [[DCVOLOVER]] · [[DISK_USE_PER_OVER]] · [[E1_CASMFL]]

[[E1_LOF]] · [[E1_LOS]] · [[FAIL]] · [[FANALAM]] · [[FCS_ERR]] · [[GFP_LFD]]

[[HP_SLM]] · [[HP_TIM]] · [[K1K2_MISMATCH]] · [[LASER_OFF]] · [[LASER_TF]] · [[LCAS_FAIL]]

[[LDMANOFF]] · [[LINK_LOS]] · [[LOF]] · [[LOS]] · [[LP_LOP]] · [[LP_SLM]]

[[LP_TIM]] · [[LSYN_LOC]] · [[MIS_CON]] · [[MON1～6]] · [[MS_EXC]] · [[M_BADDRDIF]]

[[M_BAREADIF]] · [[M_BCFGRDIF]] · [[M_BCROSDIF]] · [[M_BCTRDIF]] · [[M_BDCCDIF]] · [[M_BDCCIRDIF]]

[[M_BFENBDIF]] · [[M_BMCFRDIF]] · [[M_BSTRURDIF]] · [[M_SDCCSFDIF]] · [[NBR_DOWN]] · [[NSCLK]]

[[OOCR]] · [[OOF]] · [[OTRX_ABSENT]] · [[PK_LOS]] · [[PLH_ERR]] · [[POWERALM]]

[[POWERALM1V2]] · [[POWERALM1V3]] · [[POWERALM1V5]] · [[POWERALM1V8]] · [[POWER_LIGHTING_FAIL]] · [[PPI_LOS]]

[[PUMP_SD]] · [[RF]] · [[RLOS]] · [[RS_LOC]] · [[RS_LOF]] · [[RS_OOF]]

[[RS_SD]] · [[RS_SF]] · [[RS_TIM]] · [[SCK_LOS/SCLK_LOS]] · [[SHORT_ERR]] · [[SW_FAIL]]

[[TEL_FAIL]] · [[TEMP_OVER]] · [[TEMP_TCT]] · [[TF]] · [[TU_LOM]] · [[TU_LOP]]

[[XC_ABSENT]]

### 🟠 主要告警（27）

[[AU_NPJE_ALARM]] · [[AU_PPJE_ALARM]] · [[BACKUP_DOWN]] · [[CES_LOFS]] · [[E1_CRC]] · [[E1_FREQ_LIMIT]]

[[EYESAFE]] · [[FEC_D_SD]] · [[GFP_EXIM]] · [[GFP_PTIM]] · [[HP_EXC]] · [[HP_NPJE_ALARM]]

[[HP_PPJE_ALARM]] · [[HP_TIU]] · [[IOP_HIGH]] · [[IOP_LOW]] · [[LCAS_CTRL_ERR]] · [[LP_EXC]]

[[OOP_HIGH]] · [[OOP_LOW]] · [[PRIMARY_DOWN]] · [[RS_EXC]] · [[RS_TIU]] · [[TU_NPJE_ALARM]]

[[TU_PPJE_ALARM]] · [[VOLT_HIGH]] · [[VOLT_LOW]]

### 🟡 次要告警（53）

[[AIS]] · [[ALN_ERR]] · [[AU_AIS]] · [[BRIDGE]] · [[CASETEMP]] · [[CFG_MISMATH]]

[[COMEBRK]] · [[COMMUN_FAIL]] · [[CRC_ERR]] · [[E1_AIS]] · [[E1_RDI]] · [[E1_RMFAI]]

[[FANALM]] · [[FEC_C_SD]] · [[FF_LOS]] · [[GFP_CSF]] · [[GFP_LOF]] · [[GFP_OOF]]

[[GFP_UPM]] · [[HP_AIS]] · [[HP_DEG]] · [[HP_RDI]] · [[HP_SD]] · [[HP_UNEQ]]

[[LASER_CCT]] · [[LASER_TCT]] · [[LOOP]] · [[LP_AIS]] · [[LP_DEG]] · [[LP_PLM]]

[[LP_RDI]] · [[LP_RFI]] · [[LP_SD]] · [[LP_UNEQ]] · [[LTI]] · [[MAC_REP]]

[[MS_AIS]] · [[MS_DEG]] · [[MS_RDI]] · [[MS_SD]] · [[PATTERN_LOSS]] · [[PPI_AIS]]

[[RCONTEXT_ACCESS_FAIL]] · [[RCONTEXT_PACKET_LOS]] · [[RS_DEG]] · [[RX_ERR]] · [[RX_SWTR]] · [[SWR]]

[[SWTR]] · [[TEC_CT]] · [[TOPO_DIF]] · [[TU_AIS]] · [[TX_ERR]]

### 🔵 提示告警（69）

[[BACKUP_FAULT]] · [[BCS]] · [[BKIP_ERR]] · [[BW_LIMIT]] · [[CARD_SWITCH]] · [[CFG_MISMATCH]]

[[CFG_NOT_SAVE]] · [[CPU_USE_PER_OVER]] · [[DCCABORT]] · [[DCCCUTTHROUGH]] · [[DCCDISABLE]] · [[DISK_EOL]]

[[E1_ES_LIMIT]] · [[FORCE_SWITCH]] · [[HALF_DUPLEX]] · [[HP_BBE_LIMIT]] · [[HP_ES_LIMIT]] · [[HP_SES_LIMIT]]

[[LOCK_BAK]] · [[LOCK_MAIN]] · [[LOOPL]] · [[LOOPL_L]] · [[LOOPL_T]] · [[LOOP_L]]

[[LOOP_T]] · [[LP_BBE_LIMIT]] · [[LP_ES_LIMIT]] · [[LP_SES_LIMIT]] · [[MANUAL_CONTROL]] · [[MANUAL_SWITCH]]

[[MEM_USE_PER_OVER]] · [[MS_BBE_LIMIT]] · [[MS_CUR_LOCK]] · [[MS_ES_LIMIT]] · [[MS_FORCE_SWITCH]] · [[MS_SES_LIMIT/MS_ES_LIMIT/ MS_BBE_LIMIT/MS_UAS_LIMIT]]

[[MS_WORK_LOCK]] · [[M_SWITCH]] · [[NODE_OF]] · [[PBRS_ENABLE]] · [[PORT_MIRROR]] · [[PPHY_OFF]]

[[PROCESS_BLOCKING]] · [[PROT_DIF]] · [[RPR_SWITCH_FS]] · [[RPR_SWITCH_MS]] · [[RPR_SWITCH_STEERING]] · [[RPR_SWITCH_WRAPPING]]

[[RS_BBE_LIMIT]] · [[RS_ES_LIMIT]] · [[RS_SES_LIMIT]] · [[RX_FORCE_SWITCH]] · [[RX_LOCK_MAIN]] · [[RX_LOOP_MDDLINE]]

[[RX_MANUAL_SWITCH]] · [[RX_P_TO_W]] · [[RX_SW_FAIL]] · [[RX_W_TO_P]] · [[R_LIMIT]] · [[SES_LIMIT]]

[[SET_ABN]] · [[SPBW_EMPTY]] · [[TRAF_ONLOAD]] · [[TX_LOOP_MDDHOST]] · [[T_LIMIT]] · [[WAN_ELOOP]]

[[WAN_ILOOP]] · [[fDISABLE]] · [[fONLY]]

### ⚪ 未标注告警（7）

[[CARD_ABSENT]] · [[COMFAIL]] · [[HP_PLM/HP_SLM]] · [[POWER_MODULE_INPUT_FAIL]] · [[SHUT_DOWN_48V]] · [[SWITCH_LOOP]]

[[VCAT_LOA]]

---

## 🔤 按首字母（告警）

### A（7）

[[AIS]] · [[ALN_ERR]] · [[APS_MISMATCH]] · [[AU_AIS]] · [[AU_LOP]] · [[AU_NPJE_ALARM]]

[[AU_PPJE_ALARM]]

### B（7）

[[BACKUP_DOWN]] · [[BACKUP_FAULT]] · [[BCS]] · [[BKIP_ERR]] · [[BOARD_ERR]] · [[BRIDGE]]

[[BW_LIMIT]]

### C（16）

[[CARD_ABSENT]] · [[CARD_SWITCH]] · [[CARD_TCT]] · [[CASETEMP]] · [[CC_FAIL]] · [[CES_LOFS]]

[[CFG_MISMATCH]] · [[CFG_MISMATH]] · [[CFG_NOT_SAVE]] · [[COMEBRK]] · [[COMFAIL]] · [[COMMUN_FAIL]]

[[COM_ABN]] · [[CONTEXT_PACKET_LOS]] · [[CPU_USE_PER_OVER]] · [[CRC_ERR]]

### D（8）

[[DBL_FAIL]] · [[DCCABORT]] · [[DCCCUTTHROUGH]] · [[DCCDISABLE]] · [[DCVOLDOWN]] · [[DCVOLOVER]]

[[DISK_EOL]] · [[DISK_USE_PER_OVER]]

### E（10）

[[E1_AIS]] · [[E1_CASMFL]] · [[E1_CRC]] · [[E1_ES_LIMIT]] · [[E1_FREQ_LIMIT]] · [[E1_LOF]]

[[E1_LOS]] · [[E1_RDI]] · [[E1_RMFAI]] · [[EYESAFE]]

### F（10）

[[FAIL]] · [[FANALAM]] · [[FANALM]] · [[FCS_ERR]] · [[FEC_C_SD]] · [[FEC_D_SD]]

[[FF_LOS]] · [[FORCE_SWITCH]] · [[fDISABLE]] · [[fONLY]]

### G（7）

[[GFP_CSF]] · [[GFP_EXIM]] · [[GFP_LFD]] · [[GFP_LOF]] · [[GFP_OOF]] · [[GFP_PTIM]]

[[GFP_UPM]]

### H（16）

[[HALF_DUPLEX]] · [[HP_AIS]] · [[HP_BBE_LIMIT]] · [[HP_DEG]] · [[HP_ES_LIMIT]] · [[HP_EXC]]

[[HP_NPJE_ALARM]] · [[HP_PLM/HP_SLM]] · [[HP_PPJE_ALARM]] · [[HP_RDI]] · [[HP_SD]] · [[HP_SES_LIMIT]]

[[HP_SLM]] · [[HP_TIM]] · [[HP_TIU]] · [[HP_UNEQ]]

### I（2）

[[IOP_HIGH]] · [[IOP_LOW]]

### K（1）

[[K1K2_MISMATCH]]

### L（34）

[[LASER_CCT]] · [[LASER_OFF]] · [[LASER_TCT]] · [[LASER_TF]] · [[LCAS_CTRL_ERR]] · [[LCAS_FAIL]]

[[LDMANOFF]] · [[LINK_LOS]] · [[LOCK_BAK]] · [[LOCK_MAIN]] · [[LOF]] · [[LOOP]]

[[LOOPL]] · [[LOOPL_L]] · [[LOOPL_T]] · [[LOOP_L]] · [[LOOP_T]] · [[LOS]]

[[LP_AIS]] · [[LP_BBE_LIMIT]] · [[LP_DEG]] · [[LP_ES_LIMIT]] · [[LP_EXC]] · [[LP_LOP]]

[[LP_PLM]] · [[LP_RDI]] · [[LP_RFI]] · [[LP_SD]] · [[LP_SES_LIMIT]] · [[LP_SLM]]

[[LP_TIM]] · [[LP_UNEQ]] · [[LSYN_LOC]] · [[LTI]]

### M（29）

[[MAC_REP]] · [[MANUAL_CONTROL]] · [[MANUAL_SWITCH]] · [[MEM_USE_PER_OVER]] · [[MIS_CON]] · [[MON1～6]]

[[MS_AIS]] · [[MS_BBE_LIMIT]] · [[MS_CUR_LOCK]] · [[MS_DEG]] · [[MS_ES_LIMIT]] · [[MS_EXC]]

[[MS_FORCE_SWITCH]] · [[MS_RDI]] · [[MS_SD]] · [[MS_SES_LIMIT/MS_ES_LIMIT/ MS_BBE_LIMIT/MS_UAS_LIMIT]] · [[MS_WORK_LOCK]] · [[M_BADDRDIF]]

[[M_BAREADIF]] · [[M_BCFGRDIF]] · [[M_BCROSDIF]] · [[M_BCTRDIF]] · [[M_BDCCDIF]] · [[M_BDCCIRDIF]]

[[M_BFENBDIF]] · [[M_BMCFRDIF]] · [[M_BSTRURDIF]] · [[M_SDCCSFDIF]] · [[M_SWITCH]]

### N（3）

[[NBR_DOWN]] · [[NODE_OF]] · [[NSCLK]]

### O（5）

[[OOCR]] · [[OOF]] · [[OOP_HIGH]] · [[OOP_LOW]] · [[OTRX_ABSENT]]

### P（19）

[[PATTERN_LOSS]] · [[PBRS_ENABLE]] · [[PK_LOS]] · [[PLH_ERR]] · [[PORT_MIRROR]] · [[POWERALM]]

[[POWERALM1V2]] · [[POWERALM1V3]] · [[POWERALM1V5]] · [[POWERALM1V8]] · [[POWER_LIGHTING_FAIL]] · [[POWER_MODULE_INPUT_FAIL]]

[[PPHY_OFF]] · [[PPI_AIS]] · [[PPI_LOS]] · [[PRIMARY_DOWN]] · [[PROCESS_BLOCKING]] · [[PROT_DIF]]

[[PUMP_SD]]

### R（30）

[[RCONTEXT_ACCESS_FAIL]] · [[RCONTEXT_PACKET_LOS]] · [[RF]] · [[RLOS]] · [[RPR_SWITCH_FS]] · [[RPR_SWITCH_MS]]

[[RPR_SWITCH_STEERING]] · [[RPR_SWITCH_WRAPPING]] · [[RS_BBE_LIMIT]] · [[RS_DEG]] · [[RS_ES_LIMIT]] · [[RS_EXC]]

[[RS_LOC]] · [[RS_LOF]] · [[RS_OOF]] · [[RS_SD]] · [[RS_SES_LIMIT]] · [[RS_SF]]

[[RS_TIM]] · [[RS_TIU]] · [[RX_ERR]] · [[RX_FORCE_SWITCH]] · [[RX_LOCK_MAIN]] · [[RX_LOOP_MDDLINE]]

[[RX_MANUAL_SWITCH]] · [[RX_P_TO_W]] · [[RX_SWTR]] · [[RX_SW_FAIL]] · [[RX_W_TO_P]] · [[R_LIMIT]]

### S（10）

[[SCK_LOS/SCLK_LOS]] · [[SES_LIMIT]] · [[SET_ABN]] · [[SHORT_ERR]] · [[SHUT_DOWN_48V]] · [[SPBW_EMPTY]]

[[SWITCH_LOOP]] · [[SWR]] · [[SWTR]] · [[SW_FAIL]]

### T（15）

[[TEC_CT]] · [[TEL_FAIL]] · [[TEMP_OVER]] · [[TEMP_TCT]] · [[TF]] · [[TOPO_DIF]]

[[TRAF_ONLOAD]] · [[TU_AIS]] · [[TU_LOM]] · [[TU_LOP]] · [[TU_NPJE_ALARM]] · [[TU_PPJE_ALARM]]

[[TX_ERR]] · [[TX_LOOP_MDDHOST]] · [[T_LIMIT]]

### V（3）

[[VCAT_LOA]] · [[VOLT_HIGH]] · [[VOLT_LOW]]

### W（2）

[[WAN_ELOOP]] · [[WAN_ILOOP]]

### X（1）

[[XC_ABSENT]]

---

## 📈 统计概览

- 告警条目：**235**
- 性能条目：**163**
- 缩略语：**170**
- 有"告警级别"标注的告警：**228** / 235

---
> 最后更新：由 `build_kb.py` + `generate_kb.py` 自动生成。
