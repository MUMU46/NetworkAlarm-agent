---
名称: TCMi_BDI
类型: 告警
章节: 6.294
业务类型: 其他
告警级别: 次要
源页码: 505
tags: [#告警, #其他, #次要]
---

# TCMi_BDI

> `告警` / `其他` / `次要` ｜ 章节 6.294 ｜ [源 PDF p505](《OTNPOTN 系列产品 告警与性能参考 B08》)
> **处理 SOP**：见 [[SOP-TCMi_AIS_BDI_LCK_LOM_LTC_OCI_SSF_TIM-TCMi层维护信号告警族处理]]

## 含义

TCMi（i=1～6）后向缺陷指示。
建立TCMi监测开销的的下游机盘，当其接收端存在[[RLOS]]、[[OTN_LOF/OTU_LOF]]、
[[OTN_LOM/OTU_LOM]]、[[OTU_AIS]]、[[ODU_AIS]]、[[ODU_OCI]]、[[ODU_LCK]]、
[[TCMi_AIS]]、[[TCMi_OCI]]、[[TCMi_LCK]]和[[TCMi_TIM]]等告警时，会往本端线路接口盘
的TCMi开销中回插BDI信息，本端产生TCMi_BDI告警。

## 告警级别

次要告警

## 对系统的影响

影响业务正常运行。

## 可能原因

-
客户侧输入信号包含TCMi_BDI信号。
-
下游站点的对应线路接口盘收到[[RLOS]]、[[OTN_LOF/OTU_LOF]]、OTN_LOM/
OTU_LOM、[[ODU_AIS]]、[[ODU_OCI]]、[[ODU_LCK]]、[[TCMi_AIS]]、[[TCMi_OCI]]、
[[TCMi_LCK]]和[[TCMi_TIM]]告警。

## 处理步骤

1. 进入网管查看TCMi_BDI告警，确认产生该告警的网元、机盘和定位信息。
2. 查询告警是否由客户侧上报；如果是，检查客户侧输入信号中是否包含
TCMi_BDI信号，对客户端设备进行处理。
3. 检查下游发送端站点对应线路接口盘是否存在[[RLOS]]、[[OTN_LOF/OTU_LOF]]、
[[OTN_LOM/OTU_LOM]]、[[OTU_AIS]]、[[ODU_AIS]]、[[ODU_OCI]]、[[ODU_LCK]]、
[[TCMi_AIS]]、[[TCMi_OCI]]、[[TCMi_LCK]]和[[TCMi_TIM]]等告警；如果有，根据相应
的告警处理步骤进行处理。
4. 如果告警仍存在，查看下游站点是否有TCMi_BDI告警；如果有，根据业务流向
定位触发此告警的站点，参照步骤1～步骤3进行处理。
5. 如果告警仍存在，请联系烽火通信售后维护工程师。

---
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》 第 505 页
