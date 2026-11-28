---
章节: 4 - 告警信号流
小节: 4.7 MPLS-TP分组告警信号流
源页码: 110
tags: [#概念, #信号流]
---

# MPLS-TP分组告警信号流

> 信号流图见原 PDF 第 110-112 页（位图，未转文字）。

线路盘背板侧信号异常时的告警信号流
线路盘背板侧信号异常时的告警信号流如下图所示，告警信号流说明请参考前文线
路盘波分侧信号异常说明。
4.7
MPLS-TP分组告警信号流
介绍GE/10GE/40GE/100GE LAN信号通过MPLS-TP封装映射时，MPLS-TP层相关的
告警信号流。MPLS-TP相关告警包括VC层OAM告警、VP层OAM告警：
u
VC层告警
VC层（虚通道层）位于PW的源、宿节点的支路盘之间，该层告警一般产生在
支路机盘。
u
VP层告警
VP层（虚通路）位于LSP的源、宿节点的线路盘之间，该层告警一般产生在源/
宿节点的线路盘。
VC层OAM告警
通过开启不同的OAM帧、检测特定OAM开销字节状态上报对应OAM告警，下图为
VC层常见主动OAM告警信号流向图。

u
VC层LOC、RDI告警
在开启VC层CV帧使能的情况下，若VC层故障（例如线路故障、Tunnel/PW标
签配置错误、网络拥塞），导致VC宿端支路盘在3.5倍CV帧发送周期内，未能
收到从对端发送的CV帧时，上报VC层LOC告警；并向源端反插VC层RDI告警。
u
VC层AIS告警
AIS层告警是上层/服务层（例如线路故障、VP层故障）故障后，下插AIS指示
信号到VC层，从而在VC宿端产生AIS告警。例如上图A、C站点间存在多段VP
通道和MS-PW业务，当A、B站点间VP通道故障产生VP层LOC告警后，会向VC
层下插AIS，从而在C站支路盘上报VC_AIS告警。
u
VC层CSF
A站支路盘检测到RLOS、OTRX_ABSENT、LINK_LOS或LINK_DOWN告警，
在开启VC层CSF帧使能的情况下，下插CSF告警。当C站支路盘收到从对端发送
的CSF帧时，上报VC层CSF告警，提示远端客户信号失效。

VP层OAM告警
u
VP层AIS
B站线路盘检测到线路故障（例如RLOS、OTRX_ABSENT、LINK_LOS或
LINK_DOWN告警），在开启VP层CV帧使能和FDI帧使能的情况下，下插VP层
AIS告警。C站设备接收到上游的AIS报文，上报VP_AIS告警，并抑制VP层LOC
告警的上报。
u
VP层LOC、RDI
在开启VP层CV帧使能的情况下，若VP层故障（例如例如线路故障、Tunnel标
签配置错误、网络拥塞）会下插VP层LOC告警，导致上图C站线路盘检测到VP
层LOC告警，同时向A站反插RDI报文，使A站上报VP层RDI告警。

---
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》 第 110-112 页
