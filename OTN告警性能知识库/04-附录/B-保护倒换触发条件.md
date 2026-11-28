---
章节: 附录 B
标题: 保护倒换触发条件/告警
源页码: 670
tags: [#附录, #B]
---

# 附录B 保护倒换触发条件/告警

附录B 保护倒换触发条件/告警
以下对OCH相关保护、ODUk相关保护、SDH相关保护、分组相关保护的触发条件/
告警分别进行介绍。
OCH 1+1/OCH m:n保护
OCH 1+1和OCH m:n保护包括SNCP/I、SNCP/N、SNCP/S、OCH四种监视子类型，
这四种类型的区别在于倒换触发条件不同。
u
SNCP/I（Inherent monitoring）：固有监视，触发条件包含通用的SF和SD等告警
（包括SM段开销告警）。
u
SNCP/S（Sub_layer monitoring）：子层监视，触发条件包含通用的SF和SD等告
警（包括SM、TCM段开销告警）。
u
SNCP/N（Non_intrusive monitoring）：非介入监视，触发条件包含通用的SF和
SD等告警（包括SM、PM段开销告警）。
u
OCH：触发条件包含通用的SF和SD等告警（包括SM、PM段开销告警）。
其中关于SF、SD的具体告警如下表。
表B-1
OCH 1+1/OCH m:n/OCH Ring保护倒换告警
类型
层次
具体告警
SF
OCH_1_OTU
RLOS、OTN_LOF/LOM、SM_TIM
OCH_1_ODUk注1
ODUk_AIS/OCI/LCK、PM_AIS/LCK/OCI/TIM注2
TCMi_AIS/OCI/LCK/TIM/LTC注2
OCH_1_OPUk
PLM/MSIM
SD
OCH_1_OTU
SM_BIP8_SD、FEC_D_SD
OCH_1_ODUk
PM_BIP8_SD、TCMi_BIP8_SD
注1：ODUk、OPUk中的k值为线路盘之间最大ODU、OPU通道值，例如xLN2盘发往线路的最
大ODU颗粒为ODU2，故ODU2层、OPU2层的告警会触发OCH保护倒换。
注2：SM、PM、TCMi的告警需要监测使能激活才有效。

附录B 保护倒换触发条件/告警
OCH Ring保护
OCH Ring保护的触发条件包含通用的SF和SD等告警（包括PM、TCM段开销告警），
具体告警见表B-1。
ODUk SNCP
ODUk SNCP（含fgODUflex）使用电交叉双发选收对OTU线路、光层系统、光纤进
行保护。ODUk SNCP根据监视方法实现三种不同保护场景：
u
SNCP/I（Inherent monitoring）：固有监视方式，服务层监测来间接监视ODUk
的SF/SD，用于ODUk信号经过的网络中没有其他中继网元的场景。其倒换触发
条件如表B-2所示。
u
SNCP/N（Non_intrusive monitoring）：非介入监视，使用ODUk端到端的监测功
能，通过非介入监视来直接监视确定SF/SD条件。其倒换触发条件如表B-3所
示。
u
SNCP/S（Sub_layer monitoring）：子层监测，保护ODUk的TCM子层业务，子
层范围外的ODUk层的故障不触发倒换，用来实现故障隔离。其倒换触发条件
如表B-4所示。
表B-2
ODUk SNCP-I 倒换触发条件
项目
不同映射路径的倒换触发告警
ODUk→OTUk
ODUj→ODUk→OTUk
fgODUflex→ODUj→ODUk→OTUk
SM段告警
OTU_LOF
OTU_LOM
OTU_AIS
SM_TIM(EN)
SM_BIP8_SD(EN)
OTU_LOF
OTU_LOM
OTU_AIS
SM_TIM(EN)
PM段告警
—
ODUk：
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
PM_BIP8_SD (EN)
ODUk：
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）

表B-2
ODUk SNCP-I 倒换触发条件（续）
项目
不同映射路径的倒换触发告警
ODUk→OTUk
ODUj→ODUk→OTUk
fgODUflex→ODUj→ODUk→OTUk
—
ODUj：
ODU_LOF
ODU_LOM
ODUj：
ODU_LOF
ODU_LOM
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
PM_BIP8_SD (EN)
—
—
fgODUflex:
ODU_LOF
ODU_LOM
TCM段告警
—
—
—
单盘故障
R_LOS /OTRX_ABSEN/单盘复位/FAIL
表B-3
ODUk SNCP-N 倒换触发条件
项目
不同映射路径的倒换触发告警
ODUk→OTUk
ODUj→ODUk→OTUk
fgODUflex→ODUj→ODUk→OTUk
SM段告警
OTU_LOF
OTU_LOM
OTU_AIS
SM_TIM(EN)
PM段告警
ODUk：
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
PM_BIP8_SD (EN)
ODUk：
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
OPU_PLM(EN)
—
ODUj：
ODU_LOF
ODU_LOM
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
PM_BIP8_SD (EN)
ODUj：
ODU_LOF
ODU_LOM
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
PM_BIP8_SD (EN)
OPU_PLM(EN)

附录B 保护倒换触发条件/告警
表B-3
ODUk SNCP-N 倒换触发条件（续）
项目
不同映射路径的倒换触发告警
ODUk→OTUk
ODUj→ODUk→OTUk
fgODUflex→ODUj→ODUk→OTUk
—
—
fgODUflex:
ODU_LOF
ODU_LOM
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
PM_BIP8_SD (EN)
TCM段告警
—
—
—
单盘故障
R_LOS /OTRX_ABSEN/单盘复位/FAIL
表B-4
ODUk SNCP-S 倒换触发条件
项目
不同映射路径的倒换触发告警
ODUk→OTUk
ODUj→ODUk→OTUk
fgODUflex→ODUj→ODUk→OTUk
SM段告警
OTU_LOF
OTU_LOM
OTU_AIS
SM_TIM(EN)
PM段告警
—
ODUk：
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
OPU_PLM(EN)
—
ODUj：
ODU_LOF
ODU_LOM
ODUj：
ODU_LOF
ODU_LOM
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
OPU_PLM(EN)
—
—
fgODUflex:
ODU_LOF
ODU_LOM

表B-4
ODUk SNCP-S 倒换触发条件（续）
项目
不同映射路径的倒换触发告警
ODUk→OTUk
ODUj→ODUk→OTUk
fgODUflex→ODUj→ODUk→OTUk
TCM段告警
TCMn_AIS
TCMn_LCK
TCMn_OCI
TCMn_LTC(EN)
TCMn_TIM(EN)
TCMn_BIP8_SD
单盘故障
R_LOS /OTRX_ABSEN/单盘复位/FAIL
OSU SNCP
OSU SNCP使用电交叉双发选收对ODU、OTU线路、光层系统、光纤进行保护。
OSU SNCP根据监视方法实现三种不同保护场景：
u
SNCP/I（Inherent monitoring）：固有监视方式，通过服务层监测数据来间接监
视OSU的SF/SD，用于OSU信号经过的网络中没有其他OSU-ODU复用处理的场
景。其倒换触发条件如表B-5所示。
u
SNCP/N（Non_intrusive monitoring）：非介入监视，使用OSU端到端的监测功
能，通过非介入监视的原始信息来直接监视连接，以确定SF/SD条件，用于业
务源宿端到端的保护场景。其倒换触发条件如表B-6所示。
u
SNCP/S（Sub_layer monitoring）：子层监测，保护OSU的TCM子层业务，子层
范围外接入的OSU层故障不触发倒换，用来实现OSU的分段故障隔离。其倒换
触发条件如表B-7所示。
表B-5
OSU SNCP-I 1+1倒换触发条件
项目
不同映射路径的倒换触发告警
OSU→ODUk→OTUk
OSU→ODUj→ODUk→OTUk
OTUk SM段告警
OTU_LOF
OTU_LOM
OTU_AIS
SM_TIM(EN)

附录B 保护倒换触发条件/告警
表B-5
OSU SNCP-I 1+1倒换触发条件（续）
项目
不同映射路径的倒换触发告警
OSU→ODUk→OTUk
OSU→ODUj→ODUk→OTUk
ODU PM段告警
ODUk：
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
PM_BIP8_SD (EN)
ODUk：
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
—
ODUj：
ODU_LOF
ODU_LOM
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
PM_BIP8_SD (EN)
OSU到OPUk适配告警
OSU_LOFLOM
OSU TCM层告警
—
—
OSU PM层告警
—
—
单盘故障
R_LOS /OTRX_ABSEN/单盘复位/FAIL
表B-6
OSU SNCP-N 1+1倒换触发条件
项目
不同映射路径的倒换触发告警
OSU→ODUk→OTUk
OSU→ODUj→ODUk→OTUk
SM段告警
OTU_LOF
OTU_LOM
OTU_AIS
SM_TIM(EN)
PM段告警
ODUk：
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
OPU_PLM（EN）

表B-6
OSU SNCP-N 1+1倒换触发条件（续）
项目
不同映射路径的倒换触发告警
OSU→ODUk→OTUk
OSU→ODUj→ODUk→OTUk
—
ODUj：
ODU_LOF
ODU_LOM
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
OPU_PLM(EN)
OSU到OPUk适配告警
OSU_LOFLOM
OSU TCM层告警
—
—
OSU PM层告警
PM_AIS
PM_LCK
PM_OCI
PM_TIM （EN）
PM_BIP8_SD（EN）
PM-LOM
单盘故障
R_LOS /OTRX_ABSEN/单盘复位/FAIL
表B-7
OSU SNCP-S 1+1倒换触发条件
项目
不同映射路径的倒换触发告警
OSU→ODUk→OTUk
OSU→ODUj→ODUk→OTUk
SM段告警
OTU_LOF
OTU_LOM
OTU_AIS
SM_TIM(EN)
PM段告警
ODUk：
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
OPU_PLM（EN）

附录B 保护倒换触发条件/告警
表B-7
OSU SNCP-S 1+1倒换触发条件（续）
项目
不同映射路径的倒换触发告警
OSU→ODUk→OTUk
OSU→ODUj→ODUk→OTUk
—
ODUj：
ODU_LOF
ODU_LOM
PM_AIS
PM_LCK
PM_OCI
PM_TIM（EN）
OPU_PLM(EN)
OSU到OPUk适配告警
OSU_LOFLOM
OSU TCM层告警
TCM_AIS
TCM_LCK
TCM_OCI
TCM_LTC （EN）
TCM-TIM（EN）
TCM-LOM
TCM_BIP8_SD（EN）
OSU PM层告警
—
—
单盘故障
R_LOS /OTRX_ABSEN/单盘复位/FAIL
VC SNCP
VC SNCP是基于VC交叉的双发选收保护方式，分为VC4、VC3、VC12三种，对应
的倒换触发条件如表B-8所示。
表B-8
VC SNCP倒换触发条件
项目
不同保护类型的倒换触发告警
VC4 SNCP-N
VC3 SNCP-N
VC12 SNCP-N
再生段/复用段/LOS
R_LOS、R_LOF、MS_AIS
高阶管理单元/高阶通道
AU_AIS、AU_LOP、HP_
EXC、HP_SD(EN)
AU_AIS、AU_LOP
AU_AIS、AU_LOP、TU_
LOM
低阶管理单元/低阶通道
—
TU_LOP、TU_AIS、LP_UNEQ、LP_EXC、LP_SD(EN)
MSP保护
MSP保护分为RMSP和LMSP两种，RMSP为二纤双向复用段保护环，LMSP为1+1线
性复用段保护，对应的触发条件如表B-9所示。

表B-9
MSP倒换触发条件
保护类型
再生段/复用段/LOS的倒换触发告警
RMSP保护
CARD_ABSENT
OTRX_ABSENT
FAIL
R_LOS
R_LOF
MS_AIS
MS_EXC
MS_SD(EN)
LMSP保护
CARD_ABSENT
OTRX_ABSENT
FAIL
R_LOS
R_LOF
MS_AIS
MS_SD(EN)
分组LSP 1+1保护
LSP 1+1保护的触发条件除了OTUk层、ODUk层SF告警，还包括VP层LOC告警。
分组PW 1+1保护
PW 1+1保护的触发条件除了OTUk层、ODUk层SF告警，还包括VC层LOC告警。

---
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》 第 670-678 页
