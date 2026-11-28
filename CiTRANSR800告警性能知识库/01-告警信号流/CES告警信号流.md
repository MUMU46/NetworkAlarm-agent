---
章节: 2 - 告警信号流
小节: 2.3 CES告警信号流
源页码: 38
tags: [#概念, #信号流]
---

# CES告警信号流

> 信号流图见原 PDF 第 38-40 页（位图，未转文字）。

2.3
CES告警信号流
CES业务即电路仿真业务。仿真即将基站/企业专线的E1/STM-1通道化业务通过
MPLS-TP PWE3技术封装、传送的机制。
CES业务在接入、仿真、传送过程中，会产生SDH相关的告警以及仿真封装相关的
链路告警，以下介绍CES相关告警的检测点、触发机制、信号流。
RCONTEXT_ACCESS_FAIL告警信号流
该告警用于提示远端信号接入失败，告警触发机制及信号流如下图所示。
图2-4
RCONTEXT_ACCESS_FAIL告警信号流
u
STM-1仿真盘的RCONTEXT_ ACCESS_FAIL告警触发机制
A站E1仿真盘检测来自基站的信号，若检测到E1_LOF、E1_LOS、E1_AIS告警，
会在PW封装该信号时将控制字Lbit置为1；B站STM-1仿真盘对应仿真通道接收
到Lbit为1时，即上报RCONTEXT_ ACCESS_FAIL告警。
u
E1仿真盘的RCONTEXT_ ACCESS_FAIL告警触发机制

B站STM-1仿真盘检测到来自BSC/RNC的信号，若检测到E1_LOF、E1_AIS及其
他高阶告警（高阶告警指能下插全1码的告警，例如RLOS、MS_AIS、TU_AIS
等，详见图2-6中的告警），会在PW封装对应通道信号时将控制字Lbit置为1；
A站E1仿真盘对应仿真通道接收到Lbit为1时，即上报RCONTEXT_
ACCESS_FAIL告警。
本端、远端链路包丢失告警信号流
CONTEXT_PACKET_LOS、RCONTEXT_PACKET_LOS用来提示传送线路质量劣化，
二者触发机制及信号流如下图所示。
图2-5
本端、远端链路包丢失告警信号流
如上图，由于A/B站间线路、PW、LSP通道等问题，导致B站STM-1仿真盘检测到某
CES仿真通道（CES仿真模式下，每个E1业务对应一个仿真通道）链路包丢失，即
上报CONTEXT_PACKET_LOS告警（若链路包丢失超过门限，则上报CES_LOFS），
同时将反向仿真通道PW控制字Rbit置为1；A站E1仿真盘对应仿真通道接收到Rbit为
1时，即上报RCONTEXT_PACKET_LOS告警。
SDH相关告警信号流
CES业务单盘接入、处理PDH/SDH信号时，遵循的告警信号检测、传递机制如下图
所示。

图2-6
SDH相关告警信号流-CES单盘
对上图各告警信号流说明如下：
u
E1仿真盘接入E1信号的告警信号流
E1仿真盘检测来自基站的E1信号，除检测上报信号失效相关告警（如图2-4中
的E1_LOF、E1_LOS、E1_AIS），还会检测信号误码、丢帧情况，若误码、丢
帧超过门限，则对应上报图中E1告警（告警的含义、触发机制请参考对应告警
详解）；若检测到E1_CASMFL复帧丢失告警，会反插E1_RMFAI信号至基站。
u
STM-1仿真盘接入STM-1信号的告警信号流

---
> 源文档：《CiTRANS R800 R8000 系列产品 告警与性能参考 中文 A02》 第 38-40 页
