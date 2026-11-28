---
章节: 2 - 告警信号流
小节: 2.4 MPLS-TP分组告警信号流
源页码: 41
tags: [#概念, #信号流]
---

# MPLS-TP分组告警信号流

> 信号流图见原 PDF 第 41-42 页（位图，未转文字）。

STM-1仿真盘接入STM-1信号时遵循标准的SDH告警检测、处理机制，如图中
所示：STM-1仿真盘会检测上报STM-1信号各层级的告警，同时按标准反插、
下插对应告警指示信号。因STM-1仿真盘与E1仿真盘对接采用CES仿真（非CEP）
模式，因此STM-1仿真盘会检测低阶LP/TU级告警。各告警的含义、触发机制请
参考对应告警详解。
2.4
MPLS-TP分组告警信号流
介绍以太网信号通过MPLS-TP封装映射时，MPLS-TP层相关的告警信号流。MPLS-
TP相关告警包括VC层OAM告警、VP层OAM告警。
VC层OAM告警
通过开启不同的OAM帧、检测特定OAM开销字节状态上报对应OAM告警，下图为
VC层常见主动OAM告警信号流向图。
u
VC层LOC、RDI告警
在开启VC层CV帧使能的情况下，若VC层故障（例如线路故障、Tunnel/PW标
签配置错误、网络拥塞），导致VC宿端站点在3.5倍CV帧发送周期内，未能收
到从对端发送的CV帧时，上报VC层LOC告警；并向源端反插VC层RDI告警。

u
VC层AIS告警
AIS层告警是上层/服务层（例如线路故障、VP层故障）故障后，下插AIS指示
信号到VC层，从而在VC宿端产生AIS告警。例如上图A、C站点间存在多段VP
通道和MS-PW业务，当A、B站点间VP通道故障产生VP层LOC告警后，会向VC
层下插AIS，从而在C站上报VC_AIS告警。
u
VC层CSF
A站检测到RLOS、OTRX_ABSENT、LINK_LOS或LINK_DOWN告警，在开启
VC层CSF帧使能的情况下，下插CSF告警。当C站收到从对端发送的CSF帧时，
上报VC层CSF告警，提示远端客户信号失效。
VP层OAM告警
u
VP层AIS
B站检测到线路故障（例如RLOS、OTRX_ABSENT、LINK_LOS或
LINK_DOWN告警），在开启VP层CV帧使能和FDI帧使能的情况下，下插VP层
AIS告警。C站设备接收到上游的AIS报文，上报VP_AIS告警，并抑制VP层LOC
告警的上报。
u
VP层LOC、RDI
在开启VP层CV帧使能的情况下，若VP层故障（例如例如线路故障、Tunnel标
签配置错误、网络拥塞）会下插VP层LOC告警，导致上图C站检测到VP层LOC
告警，同时向A站反插RDI报文，使A站上报VP层RDI告警。

---
> 源文档：《CiTRANS R800 R8000 系列产品 告警与性能参考 中文 A02》 第 41-42 页
