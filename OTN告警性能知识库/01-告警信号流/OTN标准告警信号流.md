---
章节: 4 - 告警信号流
小节: 4.4 OTN标准告警信号流
源页码: 65
tags: [#概念, #信号流]
---

# OTN标准告警信号流

> 信号流图见原 PDF 第 65-70 页（位图，未转文字）。

4.4
OTN标准告警信号流
介绍支、线路盘在不同场景下处理OTN信号的告警信号流。不同场景包括客户侧、
波分侧信号异常，每种场景又包括ALS禁止、ALS使能场景。
ALS(激光器自动关断)是OTU盘（或支路盘+线路盘）在客户侧或线路侧发生故障后，
自动关断客户侧激光器的操作。当OCP盘与OTU盘/线路盘配合实现光通道1+1波长
保护功能时，建议配置该功能。OTU盘/支路盘客户侧激光器关断引发信号丢失，
OCP盘通过判断信号丢失来触发倒换操作，实现保护倒换。
客户侧信号异常时的告警信号流（ALS禁止场景）
以客户侧产生RLOS或OTRX_ABSENT告警、SM_TIM告警、PM_TIM/AIS/LCK/OCI、
ODU_LOF/LOM/AIS/OCI/LCK告警和PM_BIP8误码为例进行告警信号流的解释，其
余情况以此类推。

u
RLOS或OTRX_ABSENT
A站支路盘产生RLOS或OTRX_ABSENT告警（伴随产生OTU_SSF告警），向上
游的客户端设备回传SM_BDI告警，并下插ODU_AIS往下游传递至客户端设备，
在A站线路盘背板口、B站线路盘面板口、B站支路盘背板口、客户端设备均上
报ODU_AIS告警。
u
PM_TIM/AIS/LCK/OCI
A站支路盘接收到PM_TIM告警后，TIM后继响应不使能时，该告警不再向下游
进行传送；TIM后继响应使能时，下插ODU_AIS往下游传递至客户端设备，在
A站线路盘背板口、B站线路盘面板口、B站支路盘背板口、客户端设备均上报
ODU_AIS告警。
A站支路盘接收到PM_AIS、PM_LCK或PM_OCI告警后，不向下游传递；由于
我司设备与客户端设备PM连接使能默认不开启，故PM告警不会向客户端设备
回插BDI。
u
SM_TIM
A站支路盘接收到SM_TIM告警后，TIM后继响应不使能时，该告警不再向下游
进行传送。TIM后继响应使能时，下插ODU_AIS往下游传递至客户端设备。
u
ODU_LOF/LOM/AIS/OCI/LCK
A站支路盘检测到ODU_LOF/LOM/AIS/OCI/LCK告警，会下插ODU_AIS往下游
传递至客户端设备。
提示：
在支路盘、线路盘ODUk->ODUk非汇聚场景下，首站检测到ODU_LCK/
OCI告警会向下游透传，而不下插ODU_AIS；在ODUj->ODUk汇聚场景，
则下插ODU_AIS。
u
PM_BIP8误码
A站支路盘检测到PM_BIP8误码，当误码程度超过SD门限，上报PM_BIP8_SD
告警；同时误码继续向B站下游客户端设备传送，在客户端设备中可检测到误
码的相关告警，如PM_BIP8_SD。
客户侧信号异常时的告警信号流（ALS使能场景）
当上游告警传递至B站支路盘时，B站支路盘会因ALS使能关断支路盘客户侧激光器，
此时B站下游的客户端设备产生RLOS告警。告警信号流向不再赘述。

线路盘波分侧信号异常时的告警信号流（ALS禁止场景）
下图为线路盘ODUj->ODUk汇聚场景（例如A站线路盘将ODU1信号汇聚为ODU2信
号）的告警信号流；线路盘ODUk->ODUk非汇聚场景与汇聚场景区别是：非汇聚场
景PM层告警不存在回插（即图中A站线路盘不存在PM层告警,例如PM_BDI、
PM_BEI误码），其他和汇聚场景一致。

以波分侧产生RLOS或OTRX_ABSENT告警、OTU_AIS告警、PM_TIM/AIS/LCK/OCI、
SM_TIM告警、PM_BIP8误码、OPU_PLM/MSIM为示例进行告警信号流的解释，其
余情况以此类推。
u
RLOS或OTRX_ABSENT
B站线路盘产生RLOS或OTRX_ABSENT告警（伴随产生OTU_SSF告警），向A
站线路盘回传SM_BDI告警；并下插ODU_AIS往下游传递至客户端设备，在A站
线路盘背板口、B站线路盘面板口、B站支路盘背板口、客户端设备均上报
ODU_AIS告警。
u
OTU_AIS

B站线路盘检测到OTU_AIS告警，向A站线路盘回传SM_BDI告警；并下插
ODU_AIS往下游传递至客户端设备，在A站线路盘背板口、B站线路盘面板口、
B站支路盘背板口、客户端设备均上报ODU_AIS告警。
u
PM_TIM/AIS/LCK/OCI
B站线路盘接收到PM_TIM告警后，TIM后继响应不使能时，该告警不再向下游
进行传送；TIM后继响应使能时，下插ODU_AIS往下游传递至客户端设备，在
A站线路盘背板口、B站线路盘面板口、B站支路盘背板口、客户端设备均上报
ODU_AIS告警。
B站线路盘接收到PM_AIS、PM_LCK或PM_OCI告警后，不向下游传递；当PM
开销设置了PM_AIS、PM_LCK或PM_OCI插入BDI使能时，向A站线路盘回插
PM_BDI。
u
SM_TIM
B站线路盘接收到SM_TIM告警后，TIM后继响应不使能时，该告警不再向下游
进行传送；TIM后继响应使能时，会下插ODU_AIS往下游传递至客户端设备。
u
PM_BIP8误码
B站线路盘检测到PM_BIP8误码，当误码程度超过SD门限，上报PM_BIP8_SD
告警，并向A站线路盘回传PM_BEI误码性能事件；同时误码继续向B站下游客
户端设备传送，在客户端设备中可检测到误码的相关告警，如PM_BIP8_SD。
提示：
SM_BIP8_ES_LIMIT、SM_BIP_SES_LIMIT的告警信号流同图中
SM_BIP8_SD；PM_BIP8_ES_LIMIT、PM_BIP_SES_LIMIT的告警信号流
同图中PM_BIP8_SD；同时高阶的误码一般影响低阶误码，即SM层误码
会引起PM层误码。
提示：
在支路盘、线路盘ODUk->ODUk非汇聚场景下，首站检测到ODU_LCK/
OCI告警会向下游透传，而不下插ODU_AIS；在ODUj->ODUk汇聚场景，
则下插ODU_AIS。
u
OPU_PLM/MSIM

B站线路盘检测到OPU_PLM或OPU_MSIM，不向下游传递；对于OTN业务，该
告警仅在线路盘面板侧、且仅在多级映射时（例如ODU2映射至ODU4时）检测
上报，用于检测A、B站线路盘的复用结构、映射关系是否一致。
线路盘波分侧信号异常时的告警信号流（ALS使能场景）
当上游告警传递至B站支路盘时，B站支路盘会因某些告警关断支路盘客户侧激光器，
此时B站下游的客户端设备产生RLOS告警。告警信号流向不再赘述。

---
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》 第 65-70 页
