# -*- coding: utf-8 -*-
"""
flows/comm_link.py — 单盘脱管家族: 网管链路排查 + 代报网元CPE上管排查 + MCOMFAIL 告警。

内容来源: 运维经验 (2026-08 同事提供的手工 drawio 页面合并, 非《B08》手册告警笔记;
合并时修复了原稿 4 处逻辑缺陷: 链路页 ping 边无标签/防火墙判断缺「是」分支、
CPE 页「IP正常分配?」缺「是」出边且 ping CPE 节点无入边、MCOMFAIL 页回检边无标签
且「换盘后消除?」缺「是→结束」出口; 富文本(HTML)已清理为纯文本)。

7 个页面 (单盘脱管/通信异常排查总入口家族扩展, 原家族见 comm.py):
  comm_link    网管服务与设备通信链路排查: ping→框拨号/防火墙→静态路由→GNE→CPE分发
  comm_cpe     代报网元CPE上管排查: DHCP IP 分配判断→ping CPE→路由/OSPF 或 抓包四级报文分发
  comm_cpe_s1  子流程1: 无任何报文 (discover/offer/request/ack 均无)
  comm_cpe_s2  子流程2: 仅连续 discover, 无 offer/request/ack
  comm_cpe_s3  子流程3: 有 discover/offer, 无 request/ack
  comm_cpe_s4  子流程4: 有 discover/offer/request, 无 ack
  mcomfail_main MCOMFAIL(管理NE通信中断)告警主流程: 网管侧链路检查→插拔/换管理盘→售后
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP)


# ============================================================
# 页1: 网管服务与设备通信链路排查
# ============================================================
def build_comm_link():
    p = Page("comm_link")
    p.add_title("网管服务与设备通信链路排查", x=280, y=15, w=640)
    p.add_note("单盘脱管/通信异常排查子流程 | 源: 运维经验(2026-08, 非B08手册)\n"
               "定位范围: 网管服务与设备间通信路由(网管服务器/网络/EMS→设备); "
               "ping 通走设备侧配置检查(框拨号/CPE), ping 不通走网络侧检查(防火墙/路由/GNE)",
               x=60, y=52, w=1000, h=50)

    start = p.add_node("进入本子流程\n(网管与设备通信)", STYLE_START, x=340, y=120, w=240, h=42)
    a_scope = p.add_node("定位范围：网管服务与设备间通信路由", STYLE_ACTION, x=310, y=180, w=300, h=50)
    q_ping = p.add_node("ping 设备网元", STYLE_DECISION, x=340, y=260, w=240, h=75)

    # 不通(左): 网络侧检查 —— 防火墙/静态路由/GNE
    q_fw = p.add_node("检查防火墙端口是否放行?\n(如7889等网管通信端口)", STYLE_DECISION, x=20, y=380, w=260, h=90)
    a_fw = p.add_node("放行防火墙网管通信端口", STYLE_ACTION, x=20, y=520, w=260, h=50)
    a_route = p.add_node("检查静态路由/GRE隧道配置", STYLE_ACTION, x=380, y=470, w=260, h=60)
    a_gne = p.add_node("检查GNE配置\n(如NAT地址转换/IP配置等)", STYLE_ACTION, x=380, y=570, w=260, h=60)
    ret_main = p.add_node("排查处置后\n返回总入口(回检恢复)", STYLE_JUMP, x=380, y=680, w=280, h=55, link="comm_main")

    # 通(右): 设备侧检查 —— 框拨号一致性/代报路由分割/CPE
    a_dial = p.add_node("检查设备框拨号与\n网管框号一致性", STYLE_ACTION, x=750, y=265, w=250, h=60)
    a_split = p.add_node("排查代报网元上管\n引起的路由分割", STYLE_ACTION, x=750, y=355, w=250, h=60)
    q_cpe = p.add_node("故障点为代报网元CPE?", STYLE_DECISION, x=755, y=445, w=240, h=80)
    a_cpe = p.add_node("确认代报网元CPE上管问题", STYLE_ACTION, x=750, y=565, w=250, h=50)
    j_cpe = p.add_node("子流程: 代报网元CPE上管排查", STYLE_JUMP, x=735, y=650, w=280, h=55, link="comm_cpe")

    # ---- 边 ----
    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    p.add_edge(a_scope, q_ping, src_side="bottom", tgt_side="top")
    # ping: 不通(左列防火墙) / 通(右列框拨号)
    p.add_edge(q_ping, q_fw, label="不通", src_side="left", tgt_side="top")
    p.add_edge(q_ping, a_dial, label="通", src_side="right", tgt_side="left")
    # 防火墙: 否(未放行)→放行端口; 是(已放行)→静态路由 (原稿缺「是」分支, 此处补全)
    p.add_edge(q_fw, a_fw, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_fw, a_route, label="是", src_side="right", tgt_side="top")
    p.add_edge(a_fw, a_route, src_side="right", tgt_side="left",
               points=[(330, 545), (330, 500)])
    p.add_edge(a_route, a_gne, src_side="bottom", tgt_side="top")
    p.add_edge(a_gne, ret_main, src_side="bottom", tgt_side="top")
    # 设备侧链: 框拨号→代报路由分割→是否CPE
    p.add_edge(a_dial, a_split, src_side="bottom", tgt_side="top")
    p.add_edge(a_split, q_cpe, src_side="bottom", tgt_side="top")
    p.add_edge(q_cpe, a_cpe, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_cpe, j_cpe, src_side="bottom", tgt_side="top")
    p.add_edge(q_cpe, ret_main, label="否", src_side="left", tgt_side="right",
               points=[(710, 485), (710, 707)])
    return p


# ============================================================
# 页2: 代报网元CPE上管排查
# ============================================================
def build_comm_cpe():
    p = Page("comm_cpe")
    p.add_title("代报网元CPE上管排查", x=310, y=15, w=580)
    p.add_note("单盘脱管/通信异常排查子流程 | 源: 运维经验(2026-08, 非B08手册)\n"
               "定位范围: 代报网元CPE无法上管。IP 未正常分配→抓包按 DHCP 报文现象分发子流程1-4; "
               "IP 已分配→ping CPE→双向通信/路由重发布/OSPF域逐项排查",
               x=60, y=52, w=1000, h=50)

    start = p.add_node("进入本子流程\n(代报网元CPE上管)", STYLE_START, x=340, y=120, w=240, h=42)
    a_scope = p.add_node("定位范围：代报网元CPE无法上管", STYLE_ACTION, x=310, y=180, w=300, h=50)
    q_ip = p.add_node("IP是否正常分配?\n(DHCPServer)", STYLE_DECISION, x=340, y=255, w=240, h=80)

    # 是(左列): IP 已分配 → ping CPE → 双向通信/路由/OSPF
    q_ping = p.add_node("从DHCPServer节点\nping CPE设备IP", STYLE_DECISION, x=40, y=265, w=250, h=90)
    a_wait = p.add_node("确认分配IP后\n等待时长大于3分钟", STYLE_ACTION, x=40, y=415, w=250, h=60)
    a_bidir = p.add_node("检查代报网元(如U5)与CPE\n之间双向通信是否正常", STYLE_ACTION, x=40, y=505, w=260, h=60)
    a_route = p.add_node("检查路由重新发布配置", STYLE_ACTION, x=40, y=595, w=260, h=50)
    a_ospf = p.add_node("检查OSPF域一致性\n(设备管理域)\n注: ZTE自研CPE问题突出", STYLE_ACTION, x=40, y=680, w=260, h=75)

    # 否(右列): IP 未分配 → 抓包 → 四级报文分发
    a_cap = p.add_node("抓包分析DHCP报文(需人工)\n范围: 网管服务\nDHCPServer节点IP", STYLE_ACTION, x=700, y=360, w=280, h=80)
    j_s1 = p.add_node("子流程1: 无任何报文\n(discover/offer/request/ack均无)", STYLE_JUMP, x=690, y=490, w=300, h=55, link="comm_cpe_s1")
    j_s2 = p.add_node("子流程2: 仅连续discover\n无offer/request/ack", STYLE_JUMP, x=690, y=570, w=300, h=55, link="comm_cpe_s2")
    j_s3 = p.add_node("子流程3: 有discover/offer\n无request/ack", STYLE_JUMP, x=690, y=650, w=300, h=55, link="comm_cpe_s3")
    j_s4 = p.add_node("子流程4: 有discover/offer/request\n无ack", STYLE_JUMP, x=690, y=730, w=300, h=55, link="comm_cpe_s4")

    # 回检与双出口
    q_ok = p.add_node("上管成功?", STYLE_DECISION, x=340, y=820, w=220, h=80)
    end_ok = p.add_node("上管成功\n处理结束", STYLE_END_OK, x=650, y=830, w=180, h=60)
    end_bad = p.add_node("联系CPE厂家\n售后维护", STYLE_END_BAD, x=100, y=830, w=190, h=60)
    p.add_node("返回-网管链路排查", STYLE_JUMP, x=340, y=950, w=280, h=50, link="comm_link")

    # ---- 边 ----
    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    p.add_edge(a_scope, q_ip, src_side="bottom", tgt_side="top")
    p.add_edge(q_ip, q_ping, label="是", src_side="left", tgt_side="right")
    p.add_edge(q_ip, a_cap, label="否", src_side="right", tgt_side="top")
    # 左列: ping 通→等待回检; 不通→双向通信→路由→OSPF
    p.add_edge(q_ping, a_wait, label="通", src_side="bottom", tgt_side="top")
    p.add_edge(q_ping, a_bidir, label="不通", src_side="left", tgt_side="top",
               points=[(20, 310), (20, 470)])
    p.add_edge(a_wait, q_ok, src_side="right", tgt_side="left",
               points=[(320, 445), (320, 860)])
    p.add_edge(a_bidir, a_route, src_side="bottom", tgt_side="top")
    p.add_edge(a_route, a_ospf, src_side="bottom", tgt_side="top")
    # 右列: 抓包→子流程分发 (代表入口连边, 其余节点可点击跳转, 参照 comm_locate 分发模式)
    p.add_edge(a_cap, j_s1, src_side="bottom", tgt_side="top")
    p.add_edge(a_cap, j_s2, label="仅连续discover", anchors="exitX=1;exitY=0.3;entryX=1;entryY=0.5;", points=[(1005, 384), (1005, 597)])
    p.add_edge(a_cap, j_s3, label="有discover/offer", anchors="exitX=1;exitY=0.5;entryX=1;entryY=0.5;", points=[(1015, 400), (1015, 677)])
    p.add_edge(a_cap, j_s4, label="有discover/offer/request", anchors="exitX=1;exitY=0.7;entryX=1;entryY=0.5;", points=[(1025, 416), (1025, 757)])
    # 回检: 是→成功结束; 否→CPE厂家售后
    p.add_edge(q_ok, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_ok, a_bidir, label="否,未成功", anchors="exitX=0;exitY=0.25;entryX=1;entryY=0.5;", points=[(310, 840), (310, 535)])
    p.add_edge(a_ospf, end_bad, label="仍未成功", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页3-6: 子流程1-4 统一骨架 (串行检查链→上管回检→双出口)
# ============================================================
def _cpe_sub_page(key, sub_no, packet_feat, checks):
    """代报CPE上管子流程页骨架。

    checks: [(文字, y, h, 高危attrs或None), ...] 串行检查链;
    attrs 用于显式高危标注 (文字不含 HIGH_RISK_RULES 关键词时)。
    """
    p = Page(key)
    p.add_title(f"代报CPE上管-子流程{sub_no}", x=280, y=15, w=640)
    p.add_note(f"单盘脱管/通信异常排查子流程 | 源: 运维经验(2026-08, 非B08手册)\n"
               f"定位范围: 代报网元与DHCPserver节点不通 | 报文特征: {packet_feat}",
               x=60, y=52, w=1000, h=50)

    start = p.add_node(f"进入本子流程\n(子流程{sub_no})", STYLE_START, x=150, y=120, w=240, h=46)
    a_scope = p.add_node(f"定位范围：代报网元与\nDHCPserver节点不通\n({packet_feat})",
                         STYLE_ACTION, x=120, y=185, w=300, h=75)
    ids = [p.add_node(text, STYLE_ACTION, x=120, y=Y, w=300, h=h, attrs=attrs)
           for text, Y, h, attrs in checks]
    QY = checks[-1][1] + checks[-1][2] + 65
    q_ok = p.add_node("上管成功?", STYLE_DECISION, x=150, y=QY, w=200, h=75)
    end_ok = p.add_node("上管成功\n处理结束", STYLE_END_OK, x=530, y=QY + 5, w=180, h=60)
    end_bad = p.add_node("联系CPE厂家\n售后维护", STYLE_END_BAD, x=150, y=QY + 125, w=190, h=60)
    p.add_node("返回-代报CPE上管排查", STYLE_JUMP, x=420, y=QY + 125, w=280, h=55, link="comm_cpe")

    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    chain = [a_scope] + ids
    for a, b in zip(chain, chain[1:]):
        p.add_edge(a, b, src_side="bottom", tgt_side="top")
    p.add_edge(ids[-1], q_ok, src_side="bottom", tgt_side="top")
    p.add_edge(q_ok, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_ok, end_bad, label="否", src_side="bottom", tgt_side="top")
    return p


def build_comm_cpe_s1():
    checks = [
        ("检查网管节点放行\nUDP端口67/68", 300, 60, None),
        ("检查代报网元正确配置\nDHCPserver的IP", 390, 60, None),
        ("检查CPE厂家正常使能\nDHCPC client", 480, 60, None),
        ("检查代报网元可否收到\nCPE转发包(需人工抓包工具)", 570, 60, None),
    ]
    return _cpe_sub_page("comm_cpe_s1", 1, "无任何报文 discover/offer/request/ack 均无", checks)


def build_comm_cpe_s2():
    checks = [
        ("检查网管节点放行\nUDP端口67/68", 300, 60, None),
        ("检查DHCPserver的服务状态正常\n(含端口监听等)", 390, 60, None),
        ("检查DHCPserver的IP地址池\n配置正常", 480, 60, None),
    ]
    return _cpe_sub_page("comm_cpe_s2", 2, "仅连续discover 无offer/request/ack", checks)


def build_comm_cpe_s3():
    checks = [
        ("检查discover报文是否携带\noption82字段; offer报文\n是否有字段与之匹配", 300, 75, None),
        ("检查discover报文携带option82\n字段值与offer报文字段一致", 410, 60, None),
        ("联系烽火总部获取解决补丁", 500, 60,
         {"risk_level": "high", "risk_note": "加载补丁前评估业务影响"}),
    ]
    return _cpe_sub_page("comm_cpe_s3", 3, "有discover/offer 无request/ack", checks)


def build_comm_cpe_s4():
    checks = [
        ("检查DHCPserver的IP地址池\n配置正常; 中继是否匹配了\n多个地址池?", 300, 75, None),
        ("确认代报关系变更后\n强制回收该MAC设备的IP", 405, 60,
         {"risk_level": "high", "risk_note": "强制回收IP将中断该MAC设备管理会话"}),
    ]
    return _cpe_sub_page("comm_cpe_s4", 4, "有discover/offer/request 无ack", checks)


# ============================================================
# 页7: MCOMFAIL(管理NE通信中断) 告警主流程
# ============================================================
def build_mcomfail_main():
    p = Page("mcomfail_main")
    p.add_title("MCOMFAIL 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("管理NE通信中断告警(网元管理通道中断, 管理面告警不直接中断业务) | "
               "源: 运维经验(2026-08, 非B08手册, 无对应告警笔记)\n"
               "链: 查看告警定位→ping网元(不通→防火墙/IP配置, 通→框拨号)→插拔管理盘→更换管理盘→售后",
               x=60, y=52, w=1000, h=50)

    start = p.add_node("收到MCOMFAIL告警\n(管理NE通信中断)", STYLE_START, x=260, y=115, w=260, h=55)
    a_view = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=260, y=190, w=260, h=55)
    q_ping = p.add_node("ping 故障网元", STYLE_DECISION, x=270, y=270, w=240, h=70)

    # 不通(左): 网络侧 —— 防火墙端口 → 管理盘IP配置
    q_fw = p.add_node("检查防火墙端口是否放行?\n(如7889)", STYLE_DECISION, x=10, y=360, w=250, h=90)
    a_fw = p.add_node("防火墙端口修复", STYLE_ACTION, x=10, y=500, w=250, h=55)
    q_ip = p.add_node("检查管理盘IP配置是否\n与网管配置一致?", STYLE_DECISION, x=270, y=370, w=250, h=90)
    a_ip = p.add_node("修复IP地址/管理盘配置", STYLE_ACTION, x=270, y=500, w=250, h=55)

    # 通(右): 设备侧 —— 框拨号一致性
    q_dial = p.add_node("检查框拨号与网管框号\n是否一致?", STYLE_DECISION, x=640, y=360, w=240, h=90)
    a_dial = p.add_node("修正框拨号", STYLE_ACTION, x=640, y=500, w=240, h=55)

    # 硬件嫌疑: 配置检查无异常 或 修复后仍不消除 → 插拔/更换管理盘 (高危)
    a_replug = p.add_node("重新插拔网元管理盘\n【下站·高危】", STYLE_ACTION, x=270, y=720, w=240, h=60,
                          attrs={"risk_level": "high", "risk_note": "更换/插拔硬件将导致业务中断"})
    q_replug = p.add_node("插拔后\n告警消除?", STYLE_DECISION, x=280, y=830, w=220, h=80)
    a_swap = p.add_node("更换管理盘\n【下站·高危】", STYLE_ACTION, x=280, y=950, w=220, h=60,
                        attrs={"risk_level": "high", "risk_note": "更换/插拔硬件将导致业务中断"})
    q_swap = p.add_node("换盘后\n告警消除?", STYLE_DECISION, x=280, y=1050, w=220, h=80)

    # 回检汇聚与出口
    q_chk = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=270, y=560, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=680, y=700, w=190, h=60)
    end_bad = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=280, y=1220, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, a_view, src_side="bottom", tgt_side="top")
    p.add_edge(a_view, q_ping, src_side="bottom", tgt_side="top")
    p.add_edge(q_ping, q_fw, label="不通", src_side="left", tgt_side="top")
    p.add_edge(q_ping, q_dial, label="通", src_side="right", tgt_side="top")
    # 防火墙: 否→修复; 是(已放行)→管理盘IP配置
    p.add_edge(q_fw, a_fw, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_fw, q_ip, label="是", src_side="right", tgt_side="left",
               points=[(265, 405), (265, 415)])
    # 管理盘IP: 否→修复IP; 是(配置一致)→硬件嫌疑, 右侧通道绕行
    p.add_edge(q_ip, a_ip, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_ip, a_replug, label="是", src_side="right", tgt_side="right",
               points=[(570, 415), (570, 750)])
    # 框拨号: 否→修正; 是(一致)→硬件嫌疑, 右外侧通道绕底部入
    p.add_edge(q_dial, a_dial, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_dial, a_replug, label="是", src_side="right", tgt_side="b_right",
               points=[(905, 405), (905, 800), (462, 800)])
    # 修复动作 → 回检 (left/top/b_left 三向错开入)
    p.add_edge(a_fw, q_chk, src_side="bottom", tgt_side="left",
               points=[(135, 600)])
    p.add_edge(a_ip, q_chk, src_side="bottom", tgt_side="top")
    p.add_edge(a_dial, q_chk, src_side="bottom", tgt_side="b_left",
               points=[(760, 670), (314, 670)])
    # 回检: 是→结束(右侧通道); 否→插拔管理盘
    p.add_edge(q_chk, end_ok, label="是", src_side="right", tgt_side="left",
               points=[(640, 600), (640, 730)])
    p.add_edge(q_chk, a_replug, label="否", src_side="bottom", tgt_side="top")
    # 插拔→换盘 回检链 (是→end_ok 通道错开: bottom入/右外侧)
    p.add_edge(a_replug, q_replug, src_side="bottom", tgt_side="top")
    p.add_edge(q_replug, end_ok, label="是", src_side="right", tgt_side="bottom",
               points=[(775, 870)])
    p.add_edge(q_replug, a_swap, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_swap, q_swap, src_side="bottom", tgt_side="top")
    p.add_edge(q_swap, end_ok, label="是", src_side="right", tgt_side="right",
               points=[(890, 1090), (890, 730)])
    p.add_edge(q_swap, end_bad, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("comm_link", "单盘脱管-网管链路排查", build_comm_link),
    ("comm_cpe", "单盘脱管-CPE上管排查", build_comm_cpe),
    ("comm_cpe_s1", "单盘脱管-CPE上管-子流程1", build_comm_cpe_s1),
    ("comm_cpe_s2", "单盘脱管-CPE上管-子流程2", build_comm_cpe_s2),
    ("comm_cpe_s3", "单盘脱管-CPE上管-子流程3", build_comm_cpe_s3),
    ("comm_cpe_s4", "单盘脱管-CPE上管-子流程4", build_comm_cpe_s4),
    ("mcomfail_main", "MCOMFAIL-主流程", build_mcomfail_main),
]
INDEX_ENTRIES = [
    ('MCOMFAIL 告警\n(1 页面)', "mcomfail_main", "left"),
]
