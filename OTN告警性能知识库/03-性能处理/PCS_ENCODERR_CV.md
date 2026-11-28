---
名称: PCS_ENCODERR_CV
类型: 性能
章节: 7.78
业务类型: 以太网/GE
源页码: 591
tags: [#性能, #以太网/GE]
---

# PCS_ENCODERR_CV

> `性能` / `以太网/GE` ｜ 章节 7.78 ｜ [源 PDF p591](《OTNPOTN 系列产品 告警与性能参考 B08》)

## 含义

PCS编码违例计数。

## 对系统的影响

该性能值不为0，则表示接收的业务存在误码，并且已经影响到信号的传输质量。

## 可能原因

-
客户侧输入光功率过低（[[OOP_LOW/OOPM_LOW]]）。
-
客户侧输入光功率过高（[[OOP_HIGH/OOPM_HIGH]]）。
-
机盘故障。

## 相关告警

PCS_ENCODERR_SD

## 处理步骤

1. 见PCS_ENCODERR_SD告警的处理方法。

---
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》 第 591 页
