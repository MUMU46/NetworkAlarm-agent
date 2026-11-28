---
章节: 附录 A
标题: ALS触发告警
源页码: 667
tags: [#附录, #A]
---

# 附录A ALS触发告警

附录A ALS触发告警
ALS功能
ALS(激光器自动关断)是OTU盘（或支路盘+线路盘）在线路侧发生故障后，自动关
断正反向客户侧激光器的操作。
u
OTU盘ALS功能
1)
线路侧故障，检测到OTUk层的SF、SD类告警。
2)
反插OTUk层的BDI、BEI类告警。
3)
关断客户侧激光器。
4)
检测到OTUk层的BDI、BEI类告警。
5)
关断客户侧激光器。
图A-1
ALS功能示意图（OTU路盘）
4 正向激光器自动关断：如图中“1”→“3”流程。
4 反向激光器自动关断：如图中“1”→“2”→“4”→“5”流程。
u
支路盘+线路盘ALS功能
1)
线路侧故障，检测到OTUk层的SF、SD类告警。
2)
反插OTUk层的BDI、BEI类告警。
3)
检测到ODUk层的SF、SD类告警。

4)
反插ODUk层的BDI、BEI类告警。
5)
关断客户侧激光器。
6)
检测到OTUk层的BDI、BEI类告警。
7)
检测到ODUk层的BDI、BEI类告警。
8)
关断客户侧激光器。
图A-2
ALS功能示意图（支线路盘）
4 正向激光器自动关断：如图中“1”→“3”→“5”流程。
4 反向激光器自动关断：如图中“1”→“2”→“6”→“7”→“8”和
“1”→“3”→“4”→“2”→“6”→“7”→“8”流程。
该功能对应网管“网元管理器”→“OTN物理端口”→“正向自动光路保护/反向自
动光路保护”功能。
适用场景
当OCP盘与OTU盘/线路盘配合实现光通道1+1波长保护功能时，建议配置。
OTU盘/支路盘客户侧激光器关断引发信号丢失，OCP盘通过判断信号丢失来执行倒
换操作，实现保护倒换。
ALS触发告警
正反向激光器自动关断SF类、SD类、BDI类、BEI类告警说明如下。

附录A ALS触发告警
表A-1
触发正向激光器自动关断的告警
告警类型
线路号：告警
SF类
OTU盘波分侧
支路盘背板侧
u
...LPORT：RLOS/OTRX_ABSENT
u
..._ODUk：OTU_LOF/LOM
u
..._ODUk：ODUk_AIS/OCI/LCK
u
..._ODUk：PM_AIS/LCK/OCI/TIM
u
..._ODUk：TCMi_AIS/LCK/OCI/LTC/TIM
u
..._ODUk：OPU_CSF/GFP_CSF/GFP_FDI
SD类
OTU盘波分侧
支路盘背板侧
u
..._ODUk：PM_BIP8_SD
u
..._ODUk：TCMi_BIP8_SD
注1：正向激光器关断：检测到上述告警类且网管配置正向关断激活时关闭客户侧激光器，并上
报FP_LASER_OFF。
注2：OTN的SM/PM/TCMi告警依据所做开销的层次，为监测使能激活检测到的告警。
注3：TIM由TIM后继响应使能是否激活决定是否触发该功能。
表A-2
触发反向激光器自动关断的告警
告警类型
线路号：告警
BDI类
OTU盘波分侧
支路盘背板侧
u
..._ODUk：PM_BDI
u
..._ODUk：TCMi_BDI
BEI类
OTU盘波分侧
支路盘背板侧
u
..._ODUk：PM_BEI_SD
u
..._ODUk：TCMi_BEI_SD
注1：反向激光器关断：检测到上述告警，且网管配置反向激光器关断使能，则关断相应支路客
户侧激光器，并上报RP_LASER_OFF。
注2：OTN的SM/PM/TCMi告警依据所做开销的层次，为监测使能激活检测到的告警。

---
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》 第 667-669 页
