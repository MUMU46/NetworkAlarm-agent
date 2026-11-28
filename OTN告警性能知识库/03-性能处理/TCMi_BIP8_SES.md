---
名称: TCMi_BIP8_SES
类型: 性能
章节: 7.164
业务类型: 其他
源页码: 648
tags: [#性能, #其他]
---

# TCMi_BIP8_SES

> `性能` / `其他` ｜ 章节 7.164 ｜ [源 PDF p648](《OTNPOTN 系列产品 告警与性能参考 B08》)

## 含义

TCMi（i=1～6）BIP8严重误码秒。含有30%以上[[TCMi_BIP8_CV]]误码块或含有
[[OTN_LOF/OTU_LOF]]、[[OTN_LOM/OTU_LOM]]、[[TCMi_AIS]]、[[TCMi_LCK]]、
[[TCMi_LTC]]、[[TCMi_OCI]]、[[TCMi_TIM]]告警的秒，为严重误码秒；TCMi_BIP8_SES是
其时间累加值。

## 对系统的影响

该性能值不为0，表明业务存在较严重误码且影响信号传输质量，需检查原因并及时
解决。

## 可能原因

-
输入光功率不足（[[OOP_LOW/OOPM_LOW]]）。
-
输入光功率过载（[[OOP_HIGH/OOPM_HIGH]]）。
-
光信号OSNR过低。
-
光纤参数改变。
-
机盘故障。

## 相关告警

[[TCMi_BIP8_SD]]

## 处理步骤

1. 参照[[TCMi_BIP8_SD]]的处理方法。

---
> 源文档：《OTNPOTN 系列产品 告警与性能参考 B08》 第 648 页
