---
名称: ODU_AIS
类型: 告警
章节: 6.163
业务类型: OTN/OTU/ODU
告警级别: 紧急
源页码: 323
tags: [#告警, #OTN/OTU/ODU, #紧急]
---

# ODU_AIS

> `告警` / `OTN/OTU/ODU` / `紧急` ｜ 章节 6.163 ｜ [源 PDF p323](《OTNPOTN 系列产品 告警与性能参考 B08》)

## 含义

ODU告警指示信号。AIS是实际工程中最常遇到的一种维护信号，其作用是传递告
警信息，即将上游业务失效的信息传递给下游或者是将服务层信号失效的信息传递
给客户层。
ODU_AIS是上游/OTU层检测到业务失效，将OPUk净荷、OPUk开销、ODUk开销
（FTFL除外）全部置为1，下游检查到PM、TCMi开销state字节均为111时，则上报
ODU_AIS。[[PM_AIS]]仅PM开销state字节为111时上报。
该告警信号流及检测点如图6-37和图6-38所示：
-
客户侧接入OTU业务时，若产生[[RLOS]]或[[OTRX_ABSENT]]、[[ODU_LOF]]/LOM/AIS、
[[OTU_AIS]]/LOM/LOF、[[SM_TIM]]告警，会下插ODU_AIS往下游传递至客户端设
备，在A站线路盘背板口、B站线路盘面板口、B站支路盘背板口、客户端设备
均上报ODU_AIS告警。
图6-37
客户侧检测到信号异常
-
线路盘背板侧若产生[[ODU_LOF]]/LOM/AIS/OCI/LCK告警，也会下插ODU_AIS并
往下游传递至客户端设备，在B站线路盘面板口、B站支路盘背板口、客户端设
备均上报ODU_AIS告警。
-
波分侧产生[[RLOS]]或[[OTRX_ABSENT]]、[[ODU_LOF]]/LOM/AIS/OCI/LCK、
[[OTU_AIS]]/LOM/LOF、[[SM_TIM]]告警，下插ODU_AIS往下游传递至客户端设备，
在B站支路盘背板口、客户端设备均上报ODU_AIS告警。

图6-38
波分侧检测到信号异常
提示：
采用ODUj→ODUk（k>j）映射方式时，检测到[[ODU_OCI]]/LCK告警会下
插ODU_AIS；采用ODUk→ODUk映射方式时，检测到[[ODU_OCI]]/LCK告
警往下游透传[[ODU_OCI]]/LCK告警，不会下插ODU_AIS。

## 告警级别

紧急告警

## 对系统的影响

造成该ODU通道承载业务失效。

## 可能原因

AIS在所在层中透传，从产生节点一直传递到所在层宿端结束。该告警故障点不在
AIS上报点，应从检测点逆着业务流向上游排查。
-
客户侧上报该告警，一定是输入信号中包含ODU_AIS信号或仪表插入了
ODU_AIS。
-
客户侧接入OTU业务时产生了[[RLOS]]或[[OTRX_ABSENT]]、[[OTU_AIS]]/LOM/LOF、
[[SM_TIM]]告警，下插ODU_AIS导致下游各检测点上报ODU_AIS。
-
波分侧产生[[RLOS]]或[[OTRX_ABSENT]]、[[ODU_LOF]]/LOM/AIS/OCI/LCK、
[[OTU_AIS]]/LOM/LOF、[[PM_TIM]]（设置“TIM作为后继响应条件”为“参与”)
或[[SM_TIM]]告警，下插ODU_AIS导致下游各检测点上报ODU_AIS。

-
上游站点通过网管插入了ODU_AIS维护信号。

## 处理步骤

1. 进入网管网管查看ODU_AIS告警，确定产生ODU_AIS告警的网元、机盘和定位
信息。
2. 客户侧上报该告警，一定是输入信号中包含ODU_AIS信号或仪表插入了
ODU_AIS。检查客户侧设备输入信号中是否包含ODU_AIS信号，对客户端设备
进行处理或取消仪表下插的AIS。
3. 线路盘背板侧、面板侧、支路盘背板口检测到该告警，需逆着业务流向，查找
上游机盘对应ODU层、OTU层、物理层是否存在[[RLOS]]、[[OTRX_ABSENT]]、
[[ODU_LOF]]、[[ODU_LOM]]、ODU_AIS、[[ODU_OCI]]、[[ODU_LCK]]、[[OTU_AIS]]、
OTN_LOF、OTN_LOM、[[SM_TIM]]等告警，如果有，参考相应的告警处理方法
进行处理。
4. 如果告警仍存在，逆着业务流找到首个上报ODU_AIS的机盘，查看其上游机盘
（例如A站线路盘与B站线路盘对接，B站线路盘有ODU_AIS告警，则检查A站
线路盘）网管配置是否插入了ODU_AIS维护信号，如图6-39所示。如果有，取
消插入该信号。
图6-39
ODU_AIS维护信号插入
5. 如果告警仍存在，请联系烽火通信售后维护工程师。

---
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》 第 323 页
