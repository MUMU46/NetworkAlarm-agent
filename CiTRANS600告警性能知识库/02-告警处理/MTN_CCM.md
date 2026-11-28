---
名称: MTN_CCM
类型: 告警
章节: 6.158
业务类型: SPN/MTN
告警级别: 紧急
源页码: 266
tags: [#告警, #SPN/MTN, #紧急]
---

# MTN_CCM

> `告警` / `SPN/MTN` / `紧急` ｜ 章节 6.158 ｜ [源 PDF p266](《CiTRANS 600系列产品 告警与性能参考 D05》)

## 含义

MTN时隙配置失配。当本端与对端MTN Client时隙相关配置不一致时，产生该告警。

## 告警属性

紧急
通信

## 对系统的影响

该MTN Client接口上业务不通。

## 可能原因

-
MTN Group静态配置模式下，本端MTN Client配置的client num、时隙数量、时
隙编号与对端MTN Client配置不一致。
-
MTN Group动态配置模式下，本端MTN Client配置的client num、client时隙数量
与对端MTN Client配置不一致。

提示：
本端与对端的MTN Group工作模式一般配置为一致，即同为静态模式或
同为动态模式。

## 处理步骤

1. 进入网管查看MTN_CCM告警，确定该告警机盘所在的网元、机盘和定位信
息。
2. 在“多业务管理”中，检查本端对应MTN Group工作模式为静态模式还是动态
模式。

-
若为静态模式，检查本端MTN Client Num与对端MTN Client Num值设置是否一
致。若不一致，请修改为一致。
提示：
时隙相关配置均在子网配置界面配置，配置后自动映射到网元管理器界面，
网元管理器界面的参数一般用于查看。
-
若为动态模式，由系统自动匹配本端与对端的MTN Client Num，无须配置MTN
Client Num。
3. 若告警仍存在，检查本端MTN Client接口与对端MTN Client接口对应的“MTN
Client控制口的时隙配置”中的占用时隙数量、时隙编号是否一致。

  - 若为MTN Group静态模式，检查本端MTN Client口的时隙数量、时隙编号
与对端MTN Client口设置是否一致。若不一致，请修改为一致。
  - 若为MTN Group动态模式，检查本端MTN Client口的时隙数量与对端MTN
Client口设置是否一致。若不一致，请修改为一致。动态模式下，时隙编号
无须配置。
4. 若告警仍存在，请联系烽火通信售后维护工程师。

---
> 源文档：《CiTRANS 600系列产品 告警与性能参考 D05》 第 266 页
