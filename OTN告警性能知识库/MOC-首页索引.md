---
类型: 索引
标题: MOC 首页
tags: [#MOC, #索引]
---

# 📊 OTN/POTN 告警与性能知识库

> Map of Content — 本知识库的导航中枢。
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》（704 页，328 个告警 + 191 个性能 + 6 个附录）

## 🔍 快速入口

- **[[README|📖 知识库说明]]** — 如何使用本知识库
- **按业务类型**：[[#MPLS-TP/分组|MPLS-TP/分组]] · [[#OTN/OTU/ODU|OTN/OTU/ODU]] · [[#SDH/VC|SDH/VC]] · [[#以太网/GE|以太网/GE]] · [[#保护/APS|保护/APS]] · [[#光层/光监控|光层/光监控]] · [[#其他|其他]] · [[#时钟/同步|时钟/同步]] · [[#电源/风扇|电源/风扇]]
- **按告警级别**：[[#紧急告警|紧急]] · [[#主要告警|主要]] · [[#次要告警|次要]] · [[#提示告警|提示]]
- **按首字母**：[[#1|1]] · [[#A|A]] · [[#B|B]] · [[#C|C]] · [[#D|D]] · [[#E|E]] · [[#F|F]] · [[#G|G]] · [[#I|I]] · [[#K|K]] · [[#L|L]] · [[#M|M]] · [[#N|N]] · [[#O|O]] · [[#P|P]] · [[#R|R]] · [[#S|S]] · [[#T|T]] · [[#U|U]] · [[#V|V]] · [[#W|W]] · [[#X|X]]
- **[[告警基础概念]]** · [[告警抑制关系]] · [[告警性能线路号]] · [[监控告警和性能]]
- **[[F-缩略语]]** — 缩略语速查表

---

## 📁 知识库结构

| 目录 | 内容 | 数量 |
|------|------|------|
| `00-概述` | 第1-5章基础概念 | 4 篇 |
| `01-告警信号流` | 第4章各业务信号流 | 7 篇 |
| `02-告警处理` | 第6章全部告警 | 328 篇 |
| `03-性能处理` | 第7章全部性能 | 191 篇 |
| `04-附录` | 附录 A-F | 6 篇 |
| `05-流程图` | 告警处理流程图集（drawio，py 真相源） | 300 页 |
| `06-告警处理流程SOP` | 告警处理 SOP（含症状驱动总入口） | 218 份 |

> 注：MCOMFAIL（管理NE通信中断）与「单盘脱管-网管链路排查/CPE上管」家族页**不在 B08 告警清单内**，为运维经验补充（2026-08 入库，SOP 已注明来源），其余均源自 B08。

---

## 🏷️ 按业务类型

### MPLS-TP/分组（7 告警 / 0 性能）

**告警：** [[APS_MISMATCH]] · [[LB_LOS]] · [[LOCK_MAIN]] · [[LOCK_PROTECT]] · [[OAM_CFG_EXC]] · [[PWR_BOARD_CFG_MISMATCH]] · [[PWR_BOARD_CURRENT_IMBALANCE]]

### OTN/OTU/ODU（14 告警 / 4 性能）

**告警：** [[CSF]] · [[FEC_C_SD]] · [[FEC_D_SD]] · [[ODU_AIS]] · [[ODU_LCK]] · [[ODU_LOF]] · [[ODU_LOM]] · [[ODU_OCI]] · [[OPU_CSF]] · [[OPU_LOOMFI]] · [[OPU_MSIM]] · [[OPU_PLM]] · [[OTU_AIS]] · [[OTU_SSF]]

**性能：** [[FEC_CORR0]] · [[FEC_CORR1]] · [[FEC_DISCORR]] · [[OTU_OFS]]

### SDH/VC（23 告警 / 1 性能）

**告警：** [[AU_AIS]] · [[AU_AIS_SYS]] · [[AU_AIS_TUX]] · [[AU_LOP]] · [[FERF]] · [[LOS]] · [[MS_AIS]] · [[MS_EXC]] · [[MS_RDI]] · [[MS_SD]] · [[MS_SES_LIMIT/MS_ES_LIMIT/MS_BBE_LIMIT/MS_UAS_LIMIT]] · [[RLOS]] · [[RS_LOF]] · [[RS_OOF]] · [[RS_SD]] · [[RS_SES_LIMIT/RS_ES_LIMIT/RS_BBE_LIMIT/RS_UAS_LIMIT]] · [[RS_TIM]] · [[STM16_CAPACITY_LOW]] · [[STM4_CAPACITY_LOW]] · [[STM64_CAPACITY_LOW]] · [[TU_LOM]] · [[TU_LOM_TUX]] · [[VC_AIS]]

**性能：** [[TIMEDELAY]]

### 以太网/GE（19 告警 / 5 性能）

**告警：** [[CRC_ERR]] · [[CRC_PACKET_LIMIT]] · [[ETH_AIS]] · [[ETH_LCK]] · [[ETH_LOC]] · [[ETH_MMG]] · [[ETH_OAM_LT_UNREACHABLE]] · [[ETH_RDI]] · [[ETH_UNL]] · [[ETH_UNM]] · [[ETH_UNP]] · [[LINK_CRC_LIMIT]] · [[LINK_DOWN]] · [[LINK_ERROR]] · [[LINK_LOS]] · [[PCS_BIP8_SD]] · [[PCS_HI_BER]] · [[PCS_LOAML]] · [[PCS_LOBL]]

**性能：** [[8B10B_CODES]] · [[ALIGNMENT]] · [[CRC_ERR]] · [[PCS_BIP8_CV]] · [[PCS_ENCODERR_CV]]

### 保护/APS（0 告警 / 2 性能）

**性能：** [[PSC]] · [[PSD]]

### 光层/光监控（16 告警 / 11 性能）

**告警：** [[FDI]] · [[LASER_CCT]] · [[LASER_CUT]] · [[LASER_OFF]] · [[LASER_SD]] · [[LASER_SD]] · [[LASER_TCT]] · [[LASER_TF]] · [[OCH_FAULT]] · [[OSC_AIS]] · [[OSC_ES_LIMIT]] · [[OSC_LOF]] · [[OSC_OOF]] · [[OSC_SD]] · [[OSC_SES_LIMIT]] · [[VOA_LOCK_STATE]]

**性能：** [[LASER_BIAS]] · [[LASER_TEC]] · [[LASER_TEMP]] · [[OSC_BBE]] · [[OSC_CSES]] · [[OSC_CV]] · [[OSC_ES]] · [[OSC_OFS]] · [[OSC_SES]] · [[OSC_UAS]] · [[VOA_ATT]]

### 其他（212 告警 / 150 性能）

**告警：** [[ACCESS_CAPACITY_ALARM]] · [[BKIP_ERR]] · [[BMC_LOS]] · [[BMC_SW]] · [[BMU_ABNORMAL]] · [[BOARD_ERR]] · [[BOARD_MECH_ELEC_ABNOR]] · [[BRIDGE]] · [[CARD_ABSENT]] · [[CARD_LOCATION_INDICATE_ALM]] · [[CARD_SWITCH]] · [[CARD_TCT]] · [[CASETEMP_HIGH]] · [[CC_FAIL]] · [[CFG_MISMATCH]] · [[COMFAIL]] · [[COMMUN_FAIL]] · [[CONF_MISMATCH]] · [[CPU_USE_PER_OVER]] · [[DBL_FAIL]] · [[DCCABORT]] · [[DCCCUTTHROUGH]] · [[DCCDISABLE]] · [[DCVOLDOWN]] · [[DCVOLOVER]] · [[DEV_TEMP_HIGH]] · [[DISK_USE_PER_OVER]] · [[EDFA_OOP_HIGH]] · [[EDFA_OOP_LOW]] · [[ENCRYPT_ABNOR]] · [[ENCRYPT_ENABLE]] · [[ENCRYPT_FILLKEY_ABNOR]] · [[EOL]] · [[EXERCISE_SUCCESS]] · [[EYESAFE]] · [[FAIL]] · [[FAR_LOOP_ALM]] · [[FAR_SF]] · [[FLAT_EXC]] · [[FLEXO_GIDM]] · [[FLEXO_LOF]] · [[FLEXO_LOM]] · [[FLEXO_MM]] · [[FLEXO_RPF]] · [[FORCE_MAIN]] · [[FORCE_PROTECT]] · [[FORCE_SWITCH]] · [[FP_LASER_OFF]] · [[FRAME_TYPE_MISMATCH]] · [[FanSpeedAdd]] · [[Fdisable]] · [[GAIN_LOW]] · [[GFP_CSF]] · [[GFP_FDI]] · [[GFP_LFD]] · [[GFP_RDI]] · [[GFP_SD]] · [[GID_MISMATCH]] · [[ILS]] · [[IOP_HIGH/IOPM_HIGH]] · [[IOP_LOW/IOPM_LOW]] · [[K1K2_MISMATCH]] · [[LOC]] · [[LOC_FAULT]] · [[LOOP]] · [[LOOPL]] · [[LOOP_ALM]] · [[MANUAL_CONTROL]] · [[MANUAL_SET_FERF]] · [[MANUAL_SWITCH]] · [[MCCABORT]] · [[MCCCUTTHROUGH]] · [[MCCDISABLE]] · [[MCLK_FAIL]] · [[MEM_USE_PER_OVER]] · [[MICROSWITCH_OFFLINE]] · [[MIS_CON]] · [[MMG]] · [[MODULE_MISMATCH]] · [[MODULE_PROTECT]] · [[MODULE_RATE_MISMATCH]] · [[MODULE_UNAUTHENTICATED]] · [[MON]] · [[MSIM]] · [[M_BADDRDIF]] · [[M_BAREADIF]] · [[M_BCFGRDIF]] · [[M_BCROSDIF]] · [[M_BCTRDIF]] · [[M_BDCCIRDIF]] · [[M_BDCCSFDIF]] · [[M_BFENBDIF]] · [[M_BMCFRDIF]] · [[M_BSTRURDIF]] · [[M_BSWITCHDIF_N]] · [[M_SADDRDIF]] · [[M_SAREADIF]] · [[M_SCFGRDIF]] · [[M_SCROSDIF]] · [[M_SCTRDIF]] · [[M_SDCCDIF]] · [[M_SDCCIRDIF]] · [[M_SDCCSFDIF]] · [[M_SFENBDIF]] · [[M_SMCFRDIF]] · [[M_SSTRURDIF]] · [[M_STANDBY_MGMT_INFO_MISMATCH]] · [[M_SWITCH]] · [[NBR_DOWN]] · [[NTPCLOCK_LIMIT]] · [[OCD]] · [[OLS]] · [[OOCR]] · [[OOP_HIGH/OOPM_HIGH]] · [[OOP_LOW/OOPM_LOW]] · [[OSNR_LOW]] · [[OSU_BWM]] · [[OSU_CSF]] · [[OSU_FDI]] · [[OSU_FTM]] · [[OSU_LOFLOM]] · [[OSU_LOPB]] · [[OSU_RDI]] · [[OSU_TPNM]] · [[OSW_FAIL]] · [[OSW_LOCK]] · [[OTN_LOF/OTU_LOF]] · [[OTN_LOM/OTU_LOM]] · [[OTP_IOP_HIGH]] · [[OTP_IOP_LOW]] · [[OTP_RLOS]] · [[OTRX_ABSENT]] · [[OTU1_OOF]] · [[PACKET_SD]] · [[PCEP_SESSION_DOWN]] · [[PDP_LIGHTNING_FAIL]] · [[PK_LOS]] · [[PM_AIS]] · [[PM_BDI]] · [[PM_BEI_SD]] · [[PM_BIP8_SD]] · [[PM_LCK]] · [[PM_LOM]] · [[PM_OCI]] · [[PM_SSF]] · [[PM_TIM]] · [[PORT_MIRROR]] · [[PORT_OFF]] · [[PPS_ALM]] · [[PRBS_ENABLE]] · [[PRBS_LOSS]] · [[PRIMARY_DOWN]] · [[PUMP_CCT]] · [[PUMP_OOP_HIGH]] · [[PUMP_OOP_LOW]] · [[PUMP_TCT]] · [[PUMP_TF]] · [[P_TO_W]] · [[P_TO_W]] · [[RDI]] · [[READ_ENVIRONMENT_TEMP_FAIL]] · [[REF_SWITCH]] · [[REM_FAULT]] · [[RP_LASER_OFF]] · [[SCK_LOS]] · [[SCLK_FAIL]] · [[SD]] · [[SF]] · [[SHUT_DOWN_48V]] · [[SM_BDI]] · [[SM_BEI_ES_LIMIT]] · [[SM_BEI_SD]] · [[SM_BIP8_SD]] · [[SM_TIM]] · [[SPC_DEGRADE]] · [[SPC_RRTING]] · [[SPC_SWR]] · [[SPC_WAV_CHANGE]] · [[SRV_INT]] · [[SWR]] · [[SWTR]] · [[SW_FAIL]] · [[TCMi_AIS]] · [[TCMi_BDI]] · [[TCMi_BEI_SD]] · [[TCMi_BIP8_SD]] · [[TCMi_LCK]] · [[TCMi_LOM]] · [[TCMi_LTC]] · [[TCMi_OCI]] · [[TCMi_SSF]] · [[TCMi_TIM]] · [[TEC_CCT]] · [[TEL_FAIL]] · [[TE_DEGRADE]] · [[TOD_CRC_ERR]] · [[TOD_LOS]] · [[UNM]] · [[UNP]] · [[VP_AIS]] · [[WADJUSTD]] · [[WADJUSTF]] · [[WADJUSTP]] · [[WADJUSTR]] · [[WADJUSTS]] · [[WAV_EXC]] · [[W_ADJUST_ERR]] · [[W_RECOG_ERR]] · [[W_RECOG_ERR]] · [[W_TO_P]] · [[XC_ABSENT]] · [[fONLY]]

**性能：** [[ASP_NUM]] · [[BBE_RS]] · [[BOARD_TEMP]] · [[CASETEMP]] · [[CHAN_BER]] · [[CIRCUM_HTEMP]] · [[CORR_TOTAL]] · [[CPU_UTILIZATION]] · [[CSES_RS]] · [[CV_RS]] · [[DATA_CELL_RX]] · [[DATA_CELL_TX]] · [[DC_OUTPUT_CURR]] · [[DC_VALUE]] · [[DECD_BER]] · [[DISK_UTILIZATION]] · [[EDFA_OOP]] · [[ENCRYPT_ALL_FILLKEYS]] · [[ENCRYPT_RESIDUAL_FILLKEYS]] · [[ES_RS]] · [[FOLLOW_UP_RX]] · [[FOLLOW_UP_RX_ERR]] · [[FOLLOW_UP_TX]] · [[FRAGMENT]] · [[IOP/IOPM]] · [[JABBER]] · [[LDBIAS_GROUP]] · [[LO_LASER_BIAS]] · [[LO_LASER_TEMP]] · [[LO_OOP]] · [[MODULE_TEMP]] · [[NEW_OLSA_NUM]] · [[NEW_RLSA_NUM]] · [[NE_POWER]] · [[NE_POWER_MARGIN]] · [[NE_RATED_POWER]] · [[OFS_OTN]] · [[OFS_RS]] · [[OOP/OOPM]] · [[OTP_IOP]] · [[PACKDELAYVAR_NS]] · [[PACKDELAYVAR_S]] · [[PACKDELAY_NS]] · [[PACKDELAY_S]] · [[PACKLOSR_FAR]] · [[PACKLOSR_NEAR]] · [[PMDC_VALUE]] · [[PM_BEI_CV]] · [[PM_BEI_ES]] · [[PM_BEI_ESR]] · [[PM_BEI_SES]] · [[PM_BEI_SESR]] · [[PM_BEI_UAS]] · [[PM_BIP8_CV]] · [[PM_BIP8_ES]] · [[PM_BIP8_ESR]] · [[PM_BIP8_SES]] · [[PM_BIP8_SESR]] · [[PM_BIP8_UAS]] · [[PM_TIMEDELAY]] · [[PUMP_CURRENT]] · [[PUMP_OOPM]] · [[PUMP_R_OPM]] · [[PUMP_TEC]] · [[PUMP_TEMP]] · [[RAM_UTILIZATION_CURRENT]] · [[REROUT_NUM]] · [[RX_BCAST]] · [[RX_BDPK]] · [[RX_BROADCAST_PACKS]] · [[RX_BYTES]] · [[RX_CRCERR]] · [[RX_CV]] · [[RX_DROP]] · [[RX_FLOW]] · [[RX_FRAGMENTS_PACKS]] · [[RX_GFP_CRCERR]] · [[RX_GFP_PACKS]] · [[RX_GMP_PACKS]] · [[RX_MCAST]] · [[RX_MULTICAST_PACKS]] · [[RX_PACKS]] · [[RX_PACKS128TO255]] · [[RX_PACKS256TO511]] · [[RX_PACKS64]] · [[RX_PACKS65TO127]] · [[RX_PACKS_1024_TO_1518]] · [[RX_PACKS_1519_TO_MAX]] · [[RX_PACKS_512_TO_1023]] · [[RX_PAUSE]] · [[RX_PAUSE_PACKS]] · [[RX_UNDERSIZE_PACKS]] · [[RX_UNICAST_PACKS]] · [[R_OPM]] · [[SC_NUM]] · [[SES_RS]] · [[SMART_FAN_L]] · [[SM_BEI_CV]] · [[SM_BEI_ES]] · [[SM_BEI_ESR]] · [[SM_BEI_SES]] · [[SM_BEI_SESR]] · [[SM_BEI_UAS]] · [[SM_BIAES]] · [[SM_BIP8_CV]] · [[SM_BIP8_ES]] · [[SM_BIP8_ESR]] · [[SM_BIP8_SES]] · [[SM_BIP8_SESR]] · [[SM_BIP8_UAS]] · [[SM_IAES]] · [[SPC_NUM]] · [[STAT_OSZ]] · [[STAT_USZ]] · [[SUCC_LSP_NUM]] · [[TCMi_BEI_CV]] · [[TCMi_BEI_ES]] · [[TCMi_BEI_ESR]] · [[TCMi_BEI_SES]] · [[TCMi_BEI_SESR]] · [[TCMi_BEI_UAS]] · [[TCMi_BIAES]] · [[TCMi_BIP8_CV]] · [[TCMi_BIP8_ES]] · [[TCMi_BIP8_ESR]] · [[TCMi_BIP8_SES]] · [[TCMi_BIP8_SESR]] · [[TCMi_BIP8_UAS]] · [[TCMi_IAES]] · [[TCMi_TIMEDELAY]] · [[TRY_LSP_NUM]] · [[TX_BCAST]] · [[TX_BDPK]] · [[TX_BYTES]] · [[TX_CV]] · [[TX_FLOW]] · [[TX_GFP_PACKS]] · [[TX_MCAST]] · [[TX_PACKS]] · [[TX_PACKS128TO255]] · [[TX_PACKS256TO511]] · [[TX_PACKS64]] · [[TX_PACKS65TO127]] · [[TX_PACKS_1024_TO_1518]] · [[TX_PACKS_1519_TO_MAX]] · [[TX_PACKS_512_TO_1023]] · [[TX_PAUSE]] · [[UAS_RS]] · [[UNSUCC_LSP_NUM]] · [[VT_NUM]]

### 时钟/同步（15 告警 / 12 性能）

**告警：** [[1PPS_LOS]] · [[CLKIN_LOS]] · [[PTP_1PPS_TOD_INPUT_DEGRADATION]] · [[PTP_1PPS_TOD_INPUT_LOS]] · [[PTP_ALM]] · [[PTP_CLK_ALM]] · [[PTP_CLOCK_STATUS_SWITCH]] · [[PTP_CLOCK_UNLOCK]] · [[PTP_GM_CLOCK_SWITCH]] · [[PTP_INPUT_DEGRADATION]] · [[PTP_LOS]] · [[PTP_LOS_ANNOUNCE_PACKET]] · [[PTP_LOS_DELAY_RESP_PACKET]] · [[PTP_LOS_SYNC_PACKET]] · [[PTP_TEST]]

**性能：** [[ANNOUNCE_RX]] · [[ANNOUNCE_RX_ERR]] · [[ANNOUNCE_TX]] · [[DELAY_REQ_RX]] · [[DELAY_REQ_RX_ERR]] · [[DELAY_REQ_TX]] · [[DELAY_RESP_RX]] · [[DELAY_RESP_RX_ERR]] · [[DELAY_RESP_TX]] · [[SYNC_RX]] · [[SYNC_RX_ERR]] · [[SYNC_TX]]

### 电源/风扇（22 告警 / 6 性能）

**告警：** [[ADC_ALM]] · [[BACKUP_DOWN]] · [[BACKUP_FAULT]] · [[BAK_5V_FAIL]] · [[FANALM]] · [[POWERALARM_M]] · [[POWERALARM_S]] · [[POWERALM]] · [[POWERALM1V2]] · [[POWERALM1V8]] · [[POWERALM2V5]] · [[POWERALM3V3]] · [[POWER_EXC_THR]] · [[POWER_FULL_ALM]] · [[POWER_HIGH_48V]] · [[POWER_LACK]] · [[POWER_LIGHTNING_FAIL]] · [[POWER_LOW_48V]] · [[POWER_MODULE_INPUT_FAIL]] · [[TEMP_ABNORMAL]] · [[TEMP_HIGH]] · [[TEMP_LOW]]

**性能：** [[BAK_5V]] · [[BOARD_POWER]] · [[FAN_CTRM]] · [[FAN_HTEMP]] · [[POWER]] · [[TEMP]]

---

## ⚠️ 按告警级别

> 建议优先处理高级别告警。

### 🔴 紧急告警（101）

[[1PPS_LOS]] · [[AU_AIS_SYS]] · [[AU_AIS_TUX]] · [[AU_LOP]] · [[BAK_5V_FAIL]] · [[BMU_ABNORMAL]]

[[BOARD_ERR]] · [[CC_FAIL]] · [[CRC_PACKET_LIMIT]] · [[DBL_FAIL]] · [[DCVOLDOWN]] · [[DCVOLOVER]]

[[DISK_USE_PER_OVER]] · [[ETH_LOC]] · [[FAIL]] · [[FANALM]] · [[FLEXO_LOF]] · [[FLEXO_LOM]]

[[FRAME_TYPE_MISMATCH]] · [[GFP_LFD]] · [[GFP_SD]] · [[GID_MISMATCH]] · [[ILS]] · [[LASER_CUT]]

[[LASER_OFF]] · [[LASER_TF]] · [[LINK_DOWN]] · [[LINK_ERROR]] · [[LINK_LOS]] · [[LOC]]

[[LOS]] · [[MIS_CON]] · [[MODULE_PROTECT]] · [[MON]] · [[MS_EXC]] · [[M_BADDRDIF]]

[[M_BAREADIF]] · [[M_BCFGRDIF]] · [[M_BCROSDIF]] · [[M_BCTRDIF]] · [[M_BDCCIRDIF]] · [[M_BDCCSFDIF]]

[[M_BFENBDIF]] · [[M_BMCFRDIF]] · [[M_BSTRURDIF]] · [[OCD]] · [[OCH_FAULT]] · [[ODU_AIS]]

[[ODU_LOF]] · [[ODU_OCI]] · [[OLS]] · [[OOCR]] · [[OSU_LOFLOM]] · [[OSU_LOPB]]

[[OSW_LOCK]] · [[OTRX_ABSENT]] · [[PDP_LIGHTNING_FAIL]] · [[PK_LOS]] · [[PM_LCK]] · [[PM_LOM]]

[[PM_OCI]] · [[PM_SSF]] · [[POWERALARM_M]] · [[POWERALARM_S]] · [[POWERALM]] · [[POWERALM1V2]]

[[POWERALM1V8]] · [[POWERALM2V5]] · [[POWERALM3V3]] · [[POWER_FULL_ALM]] · [[POWER_HIGH_48V]] · [[POWER_LACK]]

[[POWER_LIGHTNING_FAIL]] · [[POWER_LOW_48V]] · [[POWER_MODULE_INPUT_FAIL]] · [[PTP_1PPS_TOD_INPUT_LOS]] · [[PTP_CLOCK_UNLOCK]] · [[PTP_LOS]]

[[PUMP_TF]] · [[PWR_BOARD_CURRENT_IMBALANCE]] · [[READ_ENVIRONMENT_TEMP_FAIL]] · [[RLOS]] · [[RS_LOF]] · [[RS_OOF]]

[[RS_SD]] · [[RS_TIM]] · [[SHUT_DOWN_48V]] · [[SRV_INT]] · [[TCMi_AIS]] · [[TCMi_LCK]]

[[TCMi_LOM]] · [[TCMi_OCI]] · [[TCMi_SSF]] · [[TEL_FAIL]] · [[TEMP_ABNORMAL]] · [[TU_LOM]]

[[TU_LOM_TUX]] · [[WADJUSTD]] · [[WADJUSTF]] · [[WADJUSTR]] · [[XC_ABSENT]]

### 🟠 主要告警（42）

[[BACKUP_DOWN]] · [[DEV_TEMP_HIGH]] · [[EDFA_OOP_HIGH]] · [[EDFA_OOP_LOW]] · [[ENCRYPT_ABNOR]] · [[ENCRYPT_FILLKEY_ABNOR]]

[[EYESAFE]] · [[FEC_D_SD]] · [[FLEXO_MM]] · [[IOP_HIGH/IOPM_HIGH]] · [[IOP_LOW/IOPM_LOW]] · [[MANUAL_SET_FERF]]

[[MODULE_RATE_MISMATCH]] · [[MSIM]] · [[OOP_HIGH/OOPM_HIGH]] · [[OOP_LOW/OOPM_LOW]] · [[OPU_LOOMFI]] · [[OPU_MSIM]]

[[OPU_PLM]] · [[OSU_BWM]] · [[OSU_FTM]] · [[OSU_TPNM]] · [[OTP_IOP_HIGH]] · [[OTP_IOP_LOW]]

[[OTP_RLOS]] · [[PACKET_SD]] · [[PCEP_SESSION_DOWN]] · [[PCS_HI_BER]] · [[PCS_LOAML]] · [[PCS_LOBL]]

[[PPS_ALM]] · [[PRIMARY_DOWN]] · [[PTP_1PPS_TOD_INPUT_DEGRADATION]] · [[PTP_CLK_ALM]] · [[PTP_INPUT_DEGRADATION]] · [[PTP_LOS_ANNOUNCE_PACKET]]

[[PTP_LOS_DELAY_RESP_PACKET]] · [[PTP_LOS_SYNC_PACKET]] · [[SCK_LOS]] · [[SD]] · [[TOD_CRC_ERR]] · [[TOD_LOS]]

### 🟡 次要告警（60）

[[ADC_ALM]] · [[BRIDGE]] · [[CASETEMP_HIGH]] · [[COMMUN_FAIL]] · [[CRC_ERR]] · [[CSF]]

[[ETH_AIS]] · [[ETH_MMG]] · [[ETH_OAM_LT_UNREACHABLE]] · [[ETH_RDI]] · [[ETH_UNL]] · [[ETH_UNM]]

[[ETH_UNP]] · [[FAR_LOOP_ALM]] · [[FDI]] · [[FEC_C_SD]] · [[FLAT_EXC]] · [[FLEXO_RPF]]

[[GFP_CSF]] · [[GFP_FDI]] · [[GFP_RDI]] · [[LASER_CCT]] · [[LOC_FAULT]] · [[LOOP_ALM]]

[[MICROSWITCH_OFFLINE]] · [[MMG]] · [[MS_AIS]] · [[MS_RDI]] · [[MS_SD]] · [[NTPCLOCK_LIMIT]]

[[OPU_CSF]] · [[OSNR_LOW]] · [[OSU_CSF]] · [[OSU_FDI]] · [[OSU_RDI]] · [[OSW_FAIL]]

[[PCS_BIP8_SD]] · [[PTP_ALM]] · [[PUMP_CCT]] · [[PUMP_TCT]] · [[RDI]] · [[REM_FAULT]]

[[SF]] · [[SM_BIP8_SD]] · [[SPC_RRTING]] · [[SWTR]] · [[TCMi_BDI]] · [[TCMi_BEI_SD]]

[[TCMi_BIP8_SD]] · [[TCMi_LTC]] · [[TCMi_TIM]] · [[TEC_CCT]] · [[TEMP_HIGH]] · [[TEMP_LOW]]

[[TE_DEGRADE]] · [[UNM]] · [[UNP]] · [[VC_AIS]] · [[VP_AIS]] · [[WAV_EXC]]

### 🔵 提示告警（81）

[[AU_AIS]] · [[BACKUP_FAULT]] · [[BKIP_ERR]] · [[BMC_LOS]] · [[BMC_SW]] · [[BOARD_MECH_ELEC_ABNOR]]

[[CARD_LOCATION_INDICATE_ALM]] · [[CARD_SWITCH]] · [[CARD_TCT]] · [[CFG_MISMATCH]] · [[CONF_MISMATCH]] · [[CPU_USE_PER_OVER]]

[[DCCABORT]] · [[DCCCUTTHROUGH]] · [[DCCDISABLE]] · [[ENCRYPT_ENABLE]] · [[ETH_LCK]] · [[EXERCISE_SUCCESS]]

[[FAR_SF]] · [[FLEXO_GIDM]] · [[FORCE_MAIN]] · [[FORCE_PROTECT]] · [[FORCE_SWITCH]] · [[FanSpeedAdd]]

[[Fdisable]] · [[LB_LOS]] · [[LINK_CRC_LIMIT]] · [[LOCK_MAIN]] · [[LOCK_PROTECT]] · [[LOOP]]

[[LOOPL]] · [[MANUAL_CONTROL]] · [[MANUAL_SWITCH]] · [[MCCABORT]] · [[MCCCUTTHROUGH]] · [[MCCDISABLE]]

[[MEM_USE_PER_OVER]] · [[MODULE_MISMATCH]] · [[MODULE_UNAUTHENTICATED]] · [[MS_SES_LIMIT/MS_ES_LIMIT/MS_BBE_LIMIT/MS_UAS_LIMIT]] · [[M_BSWITCHDIF_N]] · [[M_SADDRDIF]]

[[M_SAREADIF]] · [[M_SCFGRDIF]] · [[M_SCROSDIF]] · [[M_SCTRDIF]] · [[M_SDCCDIF]] · [[M_SDCCIRDIF]]

[[M_SDCCSFDIF]] · [[M_SFENBDIF]] · [[M_SMCFRDIF]] · [[M_SSTRURDIF]] · [[M_STANDBY_MGMT_INFO_MISMATCH]] · [[M_SWITCH]]

[[OAM_CFG_EXC]] · [[PORT_MIRROR]] · [[PORT_OFF]] · [[POWER_EXC_THR]] · [[PTP_CLOCK_STATUS_SWITCH]] · [[PTP_GM_CLOCK_SWITCH]]

[[PTP_TEST]] · [[PWR_BOARD_CFG_MISMATCH]] · [[P_TO_W]] · [[P_TO_W]] · [[REF_SWITCH]] · [[RS_SES_LIMIT/RS_ES_LIMIT/RS_BBE_LIMIT/RS_UAS_LIMIT]]

[[SCLK_FAIL]] · [[SPC_DEGRADE]] · [[SPC_SWR]] · [[SPC_WAV_CHANGE]] · [[STM16_CAPACITY_LOW]] · [[STM4_CAPACITY_LOW]]

[[STM64_CAPACITY_LOW]] · [[VOA_LOCK_STATE]] · [[WADJUSTP]] · [[WADJUSTS]] · [[W_ADJUST_ERR]] · [[W_RECOG_ERR]]

[[W_RECOG_ERR]] · [[W_TO_P]] · [[fONLY]]

### ⚪ 未标注告警（44）

[[ACCESS_CAPACITY_ALARM]] · [[APS_MISMATCH]] · [[CARD_ABSENT]] · [[CLKIN_LOS]] · [[COMFAIL]] · [[EOL]]

[[FERF]] · [[FP_LASER_OFF]] · [[GAIN_LOW]] · [[K1K2_MISMATCH]] · [[LASER_SD]] · [[LASER_SD]]

[[LASER_TCT]] · [[MCLK_FAIL]] · [[NBR_DOWN]] · [[ODU_LCK]] · [[ODU_LOM]] · [[OSC_AIS]]

[[OSC_ES_LIMIT]] · [[OSC_LOF]] · [[OSC_OOF]] · [[OSC_SD]] · [[OSC_SES_LIMIT]] · [[OTN_LOF/OTU_LOF]]

[[OTN_LOM/OTU_LOM]] · [[OTU1_OOF]] · [[OTU_AIS]] · [[OTU_SSF]] · [[PM_AIS]] · [[PM_BDI]]

[[PM_BEI_SD]] · [[PM_BIP8_SD]] · [[PM_TIM]] · [[PRBS_ENABLE]] · [[PRBS_LOSS]] · [[PUMP_OOP_HIGH]]

[[PUMP_OOP_LOW]] · [[RP_LASER_OFF]] · [[SM_BDI]] · [[SM_BEI_ES_LIMIT]] · [[SM_BEI_SD]] · [[SM_TIM]]

[[SWR]] · [[SW_FAIL]]

---

## 🔤 按首字母（告警）

### 1（1）

[[1PPS_LOS]]

### A（7）

[[ACCESS_CAPACITY_ALARM]] · [[ADC_ALM]] · [[APS_MISMATCH]] · [[AU_AIS]] · [[AU_AIS_SYS]] · [[AU_AIS_TUX]]

[[AU_LOP]]

### B（10）

[[BACKUP_DOWN]] · [[BACKUP_FAULT]] · [[BAK_5V_FAIL]] · [[BKIP_ERR]] · [[BMC_LOS]] · [[BMC_SW]]

[[BMU_ABNORMAL]] · [[BOARD_ERR]] · [[BOARD_MECH_ELEC_ABNOR]] · [[BRIDGE]]

### C（15）

[[CARD_ABSENT]] · [[CARD_LOCATION_INDICATE_ALM]] · [[CARD_SWITCH]] · [[CARD_TCT]] · [[CASETEMP_HIGH]] · [[CC_FAIL]]

[[CFG_MISMATCH]] · [[CLKIN_LOS]] · [[COMFAIL]] · [[COMMUN_FAIL]] · [[CONF_MISMATCH]] · [[CPU_USE_PER_OVER]]

[[CRC_ERR]] · [[CRC_PACKET_LIMIT]] · [[CSF]]

### D（8）

[[DBL_FAIL]] · [[DCCABORT]] · [[DCCCUTTHROUGH]] · [[DCCDISABLE]] · [[DCVOLDOWN]] · [[DCVOLOVER]]

[[DEV_TEMP_HIGH]] · [[DISK_USE_PER_OVER]]

### E（17）

[[EDFA_OOP_HIGH]] · [[EDFA_OOP_LOW]] · [[ENCRYPT_ABNOR]] · [[ENCRYPT_ENABLE]] · [[ENCRYPT_FILLKEY_ABNOR]] · [[EOL]]

[[ETH_AIS]] · [[ETH_LCK]] · [[ETH_LOC]] · [[ETH_MMG]] · [[ETH_OAM_LT_UNREACHABLE]] · [[ETH_RDI]]

[[ETH_UNL]] · [[ETH_UNM]] · [[ETH_UNP]] · [[EXERCISE_SUCCESS]] · [[EYESAFE]]

### F（22）

[[FAIL]] · [[FANALM]] · [[FAR_LOOP_ALM]] · [[FAR_SF]] · [[FDI]] · [[FEC_C_SD]]

[[FEC_D_SD]] · [[FERF]] · [[FLAT_EXC]] · [[FLEXO_GIDM]] · [[FLEXO_LOF]] · [[FLEXO_LOM]]

[[FLEXO_MM]] · [[FLEXO_RPF]] · [[FORCE_MAIN]] · [[FORCE_PROTECT]] · [[FORCE_SWITCH]] · [[FP_LASER_OFF]]

[[FRAME_TYPE_MISMATCH]] · [[FanSpeedAdd]] · [[Fdisable]] · [[fONLY]]

### G（7）

[[GAIN_LOW]] · [[GFP_CSF]] · [[GFP_FDI]] · [[GFP_LFD]] · [[GFP_RDI]] · [[GFP_SD]]

[[GID_MISMATCH]]

### I（3）

[[ILS]] · [[IOP_HIGH/IOPM_HIGH]] · [[IOP_LOW/IOPM_LOW]]

### K（1）

[[K1K2_MISMATCH]]

### L（20）

[[LASER_CCT]] · [[LASER_CUT]] · [[LASER_OFF]] · [[LASER_SD]] · [[LASER_SD]] · [[LASER_TCT]]

[[LASER_TF]] · [[LB_LOS]] · [[LINK_CRC_LIMIT]] · [[LINK_DOWN]] · [[LINK_ERROR]] · [[LINK_LOS]]

[[LOC]] · [[LOCK_MAIN]] · [[LOCK_PROTECT]] · [[LOC_FAULT]] · [[LOOP]] · [[LOOPL]]

[[LOOP_ALM]] · [[LOS]]

### M（46）

[[MANUAL_CONTROL]] · [[MANUAL_SET_FERF]] · [[MANUAL_SWITCH]] · [[MCCABORT]] · [[MCCCUTTHROUGH]] · [[MCCDISABLE]]

[[MCLK_FAIL]] · [[MEM_USE_PER_OVER]] · [[MICROSWITCH_OFFLINE]] · [[MIS_CON]] · [[MMG]] · [[MODULE_MISMATCH]]

[[MODULE_PROTECT]] · [[MODULE_RATE_MISMATCH]] · [[MODULE_UNAUTHENTICATED]] · [[MON]] · [[MSIM]] · [[MS_AIS]]

[[MS_EXC]] · [[MS_RDI]] · [[MS_SD]] · [[MS_SES_LIMIT/MS_ES_LIMIT/MS_BBE_LIMIT/MS_UAS_LIMIT]] · [[M_BADDRDIF]] · [[M_BAREADIF]]

[[M_BCFGRDIF]] · [[M_BCROSDIF]] · [[M_BCTRDIF]] · [[M_BDCCIRDIF]] · [[M_BDCCSFDIF]] · [[M_BFENBDIF]]

[[M_BMCFRDIF]] · [[M_BSTRURDIF]] · [[M_BSWITCHDIF_N]] · [[M_SADDRDIF]] · [[M_SAREADIF]] · [[M_SCFGRDIF]]

[[M_SCROSDIF]] · [[M_SCTRDIF]] · [[M_SDCCDIF]] · [[M_SDCCIRDIF]] · [[M_SDCCSFDIF]] · [[M_SFENBDIF]]

[[M_SMCFRDIF]] · [[M_SSTRURDIF]] · [[M_STANDBY_MGMT_INFO_MISMATCH]] · [[M_SWITCH]]

### N（2）

[[NBR_DOWN]] · [[NTPCLOCK_LIMIT]]

### O（42）

[[OAM_CFG_EXC]] · [[OCD]] · [[OCH_FAULT]] · [[ODU_AIS]] · [[ODU_LCK]] · [[ODU_LOF]]

[[ODU_LOM]] · [[ODU_OCI]] · [[OLS]] · [[OOCR]] · [[OOP_HIGH/OOPM_HIGH]] · [[OOP_LOW/OOPM_LOW]]

[[OPU_CSF]] · [[OPU_LOOMFI]] · [[OPU_MSIM]] · [[OPU_PLM]] · [[OSC_AIS]] · [[OSC_ES_LIMIT]]

[[OSC_LOF]] · [[OSC_OOF]] · [[OSC_SD]] · [[OSC_SES_LIMIT]] · [[OSNR_LOW]] · [[OSU_BWM]]

[[OSU_CSF]] · [[OSU_FDI]] · [[OSU_FTM]] · [[OSU_LOFLOM]] · [[OSU_LOPB]] · [[OSU_RDI]]

[[OSU_TPNM]] · [[OSW_FAIL]] · [[OSW_LOCK]] · [[OTN_LOF/OTU_LOF]] · [[OTN_LOM/OTU_LOM]] · [[OTP_IOP_HIGH]]

[[OTP_IOP_LOW]] · [[OTP_RLOS]] · [[OTRX_ABSENT]] · [[OTU1_OOF]] · [[OTU_AIS]] · [[OTU_SSF]]

### P（59）

[[PACKET_SD]] · [[PCEP_SESSION_DOWN]] · [[PCS_BIP8_SD]] · [[PCS_HI_BER]] · [[PCS_LOAML]] · [[PCS_LOBL]]

[[PDP_LIGHTNING_FAIL]] · [[PK_LOS]] · [[PM_AIS]] · [[PM_BDI]] · [[PM_BEI_SD]] · [[PM_BIP8_SD]]

[[PM_LCK]] · [[PM_LOM]] · [[PM_OCI]] · [[PM_SSF]] · [[PM_TIM]] · [[PORT_MIRROR]]

[[PORT_OFF]] · [[POWERALARM_M]] · [[POWERALARM_S]] · [[POWERALM]] · [[POWERALM1V2]] · [[POWERALM1V8]]

[[POWERALM2V5]] · [[POWERALM3V3]] · [[POWER_EXC_THR]] · [[POWER_FULL_ALM]] · [[POWER_HIGH_48V]] · [[POWER_LACK]]

[[POWER_LIGHTNING_FAIL]] · [[POWER_LOW_48V]] · [[POWER_MODULE_INPUT_FAIL]] · [[PPS_ALM]] · [[PRBS_ENABLE]] · [[PRBS_LOSS]]

[[PRIMARY_DOWN]] · [[PTP_1PPS_TOD_INPUT_DEGRADATION]] · [[PTP_1PPS_TOD_INPUT_LOS]] · [[PTP_ALM]] · [[PTP_CLK_ALM]] · [[PTP_CLOCK_STATUS_SWITCH]]

[[PTP_CLOCK_UNLOCK]] · [[PTP_GM_CLOCK_SWITCH]] · [[PTP_INPUT_DEGRADATION]] · [[PTP_LOS]] · [[PTP_LOS_ANNOUNCE_PACKET]] · [[PTP_LOS_DELAY_RESP_PACKET]]

[[PTP_LOS_SYNC_PACKET]] · [[PTP_TEST]] · [[PUMP_CCT]] · [[PUMP_OOP_HIGH]] · [[PUMP_OOP_LOW]] · [[PUMP_TCT]]

[[PUMP_TF]] · [[PWR_BOARD_CFG_MISMATCH]] · [[PWR_BOARD_CURRENT_IMBALANCE]] · [[P_TO_W]] · [[P_TO_W]]

### R（11）

[[RDI]] · [[READ_ENVIRONMENT_TEMP_FAIL]] · [[REF_SWITCH]] · [[REM_FAULT]] · [[RLOS]] · [[RP_LASER_OFF]]

[[RS_LOF]] · [[RS_OOF]] · [[RS_SD]] · [[RS_SES_LIMIT/RS_ES_LIMIT/RS_BBE_LIMIT/RS_UAS_LIMIT]] · [[RS_TIM]]

### S（21）

[[SCK_LOS]] · [[SCLK_FAIL]] · [[SD]] · [[SF]] · [[SHUT_DOWN_48V]] · [[SM_BDI]]

[[SM_BEI_ES_LIMIT]] · [[SM_BEI_SD]] · [[SM_BIP8_SD]] · [[SM_TIM]] · [[SPC_DEGRADE]] · [[SPC_RRTING]]

[[SPC_SWR]] · [[SPC_WAV_CHANGE]] · [[SRV_INT]] · [[STM16_CAPACITY_LOW]] · [[STM4_CAPACITY_LOW]] · [[STM64_CAPACITY_LOW]]

[[SWR]] · [[SWTR]] · [[SW_FAIL]]

### T（20）

[[TCMi_AIS]] · [[TCMi_BDI]] · [[TCMi_BEI_SD]] · [[TCMi_BIP8_SD]] · [[TCMi_LCK]] · [[TCMi_LOM]]

[[TCMi_LTC]] · [[TCMi_OCI]] · [[TCMi_SSF]] · [[TCMi_TIM]] · [[TEC_CCT]] · [[TEL_FAIL]]

[[TEMP_ABNORMAL]] · [[TEMP_HIGH]] · [[TEMP_LOW]] · [[TE_DEGRADE]] · [[TOD_CRC_ERR]] · [[TOD_LOS]]

[[TU_LOM]] · [[TU_LOM_TUX]]

### U（2）

[[UNM]] · [[UNP]]

### V（3）

[[VC_AIS]] · [[VOA_LOCK_STATE]] · [[VP_AIS]]

### W（10）

[[WADJUSTD]] · [[WADJUSTF]] · [[WADJUSTP]] · [[WADJUSTR]] · [[WADJUSTS]] · [[WAV_EXC]]

[[W_ADJUST_ERR]] · [[W_RECOG_ERR]] · [[W_RECOG_ERR]] · [[W_TO_P]]

### X（1）

[[XC_ABSENT]]

---

## 📈 统计概览

- 告警条目：**328**
- 性能条目：**191**
- 缩略语：**169**
- 有"告警级别"标注的告警：**284** / 328

---
> 最后更新：由 `build_kb.py` + `generate_kb.py` 自动生成。
