---
章节: 附录 C
标题: 以太网双向断业务功能
源页码: 679
tags: [#附录, #C]
---

# 附录C 以太网双向断业务功能

附录C 以太网双向断业务功能
路由器和OTN设备支路盘采用以太网光口对接，要求当接入点业务故障或者OTN网
络故障时，收发业务能够同时倒换到备用路径。确保业务路径上收发时延一致，以
满足以太网业务同路由的要求。这就要求OTN设备支持以太网双向断业务功能。
以太网双向断业务功能是OTU盘（或支路盘+线路盘）在客户侧或线路侧发生故障后，
运用告警传递和反插机制通知下游站点以及上游站点，达到正反向客户侧链路统一
倒换的机制。
以太网双向断功能的要素
图C-1
以太网双向断功能的要素
u
故障出现点：分为客户侧故障和线路侧故障，两种故障触发正反向链路中断的
告警信号传递有所不同。
u
信号传递方向：分为正向和反向，正向是故障出现后，沿着信号流方向。反向
是逆着信号流的方向，通过一些回插维护信号的机制，使逆向产生告警并传
递。
u
业务映射方式：分为BMP和GFP，两种映射方式产生的双向断触发告警不同。
BMP通常是业务映射到OPUk再映射到ODUk，线路上插入的大多是例如
OPU_CSF类的告警；GFP通常是业务直接映射到GFP再映射到ODUk，线路上插
入的大多是例如GFP_CSF类的告警。

u
以太网速率：分为GE业务和10GE/40GE/100GE/200GE/400GE业务等，GE业务
需要考虑链路工作模式是否为自协商，在自协商情况下GE业务通过C1C2直接
传递故障信息；10GE/40GE/100GE/200GE/400GE业务无需考虑自协商情况，该
类业务通过标准的OAM指示信号Local Fault和Remote Fault传递故障信息，触发
双向链路中断。
客户侧故障
客户设备与A站之间发生故障，太网双向断业务功能沿“1”→“2”→“3”→
“4”→“5”→“6”顺序进行传递，其中“1”→“2”→“3”为正向，“4”→
“5”→“6”为反向，分别介绍在每个检测点发生的告警和事件。
图C-2
双向断处理机制-客户侧故障

附录C 以太网双向断业务功能
表C-1
以太网双向断业务告警和事件-客户侧故障
业务类型
映射方式
正向检测点告警和事件
反向检测点告警和事件
1号
2号
3号
4号
5号
6号
GE
GMP:
GE→OPU→ODU→OTU
GFP:
GE→GFP→ODU→OTU
LINK_
DOWN
PACKET_SD
GMP:OPU_CSF
GFP:OPU_CSF
/GFP_CSF
开启“双向断业务
使能开关”时，由
C1C2字节触发正向
链路down
如GE口采用自协商
模式，则客户设备
正、反向链路down
如GE口采用非自协
商模式，则客户设
备正向链路down，
反向链路不受影响
GMP:Remote Fault
GFP:GFP_CSF
GMP:透传
GFP:接收到GFP_
CSF，插C1C2字节
10GE
25GE
40GE
50GE
100GE
200GE
400GE
BMP:10GE/25GE/40-
GE/50GE/100GE/200-
GE/400GE→OPU→O-
DU→OTU
GFP:10GE/25GE/40-
GE/50GE/100GE→GF-
P→ODU→OTU
IMP:25GE/50GE/200-
GE/400GE→OPU→O-
DU→OTU
LINK_
DOWN
PACKET_SD
LOC_FAULT
BMP:OPU_CSF
GFP:OPU_CSF
/GFP_CSF
IMP:OPU_CSF
开启“双向断业务
使能开关”时，插
入Local Fault，触发
正向链路down
客户设备正向链路
down，反插Remote
Fault
BMP:透传
GFP:GFP_RDI
IMP:在OPU的
payload里面插入
Remote Fault载荷
Remote Fault，触发
反向链路down

线路侧故障
A站与B站之间发生故障，太网双向断业务功能沿“1”→“2”→“3”→“5”→
“6”和“1”→“4”→“6”的顺序进行传递，其中“1”→“2”为正向，“3”→
“5”→“6”和“4”→“6”为反向，分别介绍在每个检测点发生的告警和事件。
图C-3
双向断处理机制-线路侧故障

附录C 以太网双向断业务功能
表C-2
以太网双向断业务告警和事件-线路侧故障
业务类型
映射方式
正向检测点告警和事件
反向检测点告警和事件
1号
2号
3号
4号
5号
6号
GE
GMP:
GE→OPU→ODU→O-
TU
GFP:
GE→GFP→ODU→O-
TU
表C-3
开启“双向断业务使
能开关”时，由
C1C2字节触发正向
链路down
如GE口采用自协
商模式，则客户设
备正、反向链路
down
如GE口采用非自
协商模式，则客户
设备正向链路
down，反向链路
不受影响
PM_BDI
PM_BEI_SD
GMP:透传
GFP:GFP_CSF
GMP:透传
GFP:接收到GFP_
CSF，插C1C2字节
10GE
25GE
40GE
50GE
100GE
200GE
400GE
BMP:10GE/25GE/40-
GE/50GE/100GE/200-
GE/400GE→OPU→O-
DU→OTU
GFP:10GE/25GE/40-
GE/50GE/100GE→GF-
P→ODU→OTU
IMP:25GE/50GE/200-
GE/400GE→OPU→O-
DU→OTU
表C-3
开启“双向断业务使
能开关”时，插入
Local Fault，触发正
向链路down
客户设备正向链路
down，反插
Remote Fault
PM_BDI
PM_BEI_SD
BMP:Remote Fault
GFP:GFP_RDI
IMP:Remote Fault
Remote Fault，触发反
向链路down

线路侧触发告警为ODUk高阶告警，告警层次如图C-4所示，告警族包含的告警如
表C-3。
图C-4
ODUk高阶告警示意图
表C-3
触发告警族
告警层级
SF类告警
SD类告警
ODUk高阶告警
u
OTN_LOF/OTN_LOM/SM_TIM
u
ODUk_AIS/ODUk_OCI/ODUk_LCK
u
PM_AIS/PM_LCK/PM_OCI/PM_TIM/PM_BDI/PM_BEI_SD
u
TCMi_AIS/TCMi_LCK/TCMi_OCI/TCMi_LTC/TCMi_TIM
u
OPU_CSF/GFP_CSF/GFP_FDI
u
PM_BIP8_SD
u
TCMi_BIP8_SD
u
PCS_BIP8_SD
操作步骤-开启以太网双向断功能
提示：
u
对接数通设备时，OTN设备以太网双向断功能配置建议如下：
GFP_F映射时，若对接的数通设备支持以太网双向断功能，并使
用LF/RF自动生成，则OTN设备以太网双向断功能保持默认关
闭；
若对接的数通设备不支持以太网双向断功能，则OTN设备以太
网双向断功能需配置开启。
u
对接数通设备的保护场景中，OTN设备倒换、数通设备无需倒换时，
建议设置数通设备端口的拖延计时为200ms，并修改BFD检测周期为
50ms×3。修改BFD检测周期的操作步骤如下：
1)
删除已有的BFD配置。
2)
新建BFD配置，设置BFD检测周期参数。
1.
在网管主拓扑中双击目标网元，打开目标网元的“网元管理器”。

附录C 以太网双向断业务功能
2.
在“操作树”窗格中选择“开销管理”→“数据业务”，弹出“数据业务”选
项卡。
3.
选中目标接口条目，开启接口的“双向断业务使能开关”并设置以太网双向断
时延。
提示：
若线路侧加载路由保护时，为保证路由保护优先倒换，需设置以太网双
向断时延，推荐设置为2S。
4.
单击“激活”，将配置数据下载至设备。

---
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》 第 679-685 页
