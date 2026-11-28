# -*- coding: utf-8 -*-
"""
flows/sm_bei_sd.py — SM_BEI_SD 告警(SM 后向信号劣化, OTUk 层回插告警)处理流程。
源: 02-告警处理/SM_BEI_SD.md (章节 6.279, p485)。

SM 监测使能"激活"时, 下游机盘将 SM_BIP8_CV 通过 SM_BEI_CV 反插回线路, 本站
SM_BEI_CV 误码率超网管设定的"BEI信号劣化门限"即上报。回插告警, 不再额外产生
下插/回插动作; 本方向业务正常、反方向业务劣化。线路盘上报说明对端线路盘上报
SM_BIP8_SD, 支路盘上报说明支路盘上报 SM_BIP8_SD。

处理步骤为单链(定位 -> 门限配置检查 -> 解决线路误码 -> 仍存在依次更换
SM_BIP8_SD / SM_BEI_SD 误码机盘 -> 仍存在联系售后), 其中"解决线路误码故障"
按可能原因展开为独立子流程:
  光功率不足/过载 -> 复用公共子流程 pub_opwr; 光信号 OSNR 过低跳 OSNR_LOW-主流程; 光纤问题
  跳公共-线路故障排查(pub_linefault)。更换上报 SM_BIP8_SD 误码机盘(对端机盘故障)
  因 SM_BIP8_SD 有独立流程页(smbip_main), 展开为跳转处理。

两页面:
  - smbeisd_main  主流程: 定位 -> 门限配置检查(不正确则修改并回检) -> 跳
                 「线路误码排查」 -> 判消除 -> 跳「处理 SM_BIP8_SD 告警」 -> 判
                 -> 更换 SM_BEI_SD 误码机盘 -> 判 -> 售后
  - smbeisd_ber   线路误码排查: 光功率(pub_opwr) -> OSNR -> 光纤参数, 各判+处理
                 +回检, 末尾判消除, 未解决返回主流程
key 前缀 smbeisd(主流程 smbeisd_main), 避免与 smbei/smbip/smbdi 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_smbeisd_main():
    p = Page("smbeisd_main")
    p.add_title("SM_BEI_SD 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("SM 后向信号劣化 (OTUk 层回插告警, 对端 SM_BIP8_SD 误码率超网管\"BEI信号劣化门限\"回插上报) | 源: 02-告警处理/SM_BEI_SD.md p485 (章节 6.279)\n"
               "本方向业务正常、反方向业务劣化; 定位 -> 门限配置检查(不正确则修改并回检) -> 跳「线路误码排查」-> 判消除 -> 跳「处理 SM_BIP8_SD 告警」-> 判 -> 更换 SM_BEI_SD 误码机盘 -> 判 -> 售后",
               x=110, y=52, w=900, h=36)

    CX = 460
    start = p.add_node("收到 SM_BEI_SD 告警\n(SM 后向信号劣化, 回插告警)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看 SM_BEI_SD 告警\n确认网元/单盘/线路号定位", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    # 步骤2: 检查"BEI信号劣化门限"配置 -> 不正确则修改并回检
    q1 = p.add_node("\"BEI信号劣化门限\"\n设置正确?", STYLE_DECISION, x=CX-110, y=260, w=220, h=75)
    a_thr = p.add_node("修改门限配置\n(\"BEI信号劣化门限\")", STYLE_ACTION, x=CX+155, y=265, w=230, h=65)

    # 步骤3: 解决线路误码故障 -> 子流程
    j_ber = p.add_node("子流程: 线路误码排查\n(光功率/OSNR/光纤参数)", STYLE_JUMP, x=CX-140, y=370, w=280, h=55, link="smbeisd_ber")
    q2 = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=455, w=220, h=75)

    # 步骤4: 更换上报 SM_BIP8_SD 误码机盘 -> SM_BIP8_SD 有独立流程页, 展开为跳转
    j_bip8 = p.add_node("处理 SM_BIP8_SD 告警\n(对端误码机盘, 独立流程页)", STYLE_JUMP, x=CX-140, y=565, w=280, h=55, link="smbip_main")
    q3 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=655, w=220, h=75)

    # 步骤5: 更换上报 SM_BEI_SD 误码机盘
    a_bei = p.add_node("更换上报 SM_BEI_SD\n误码机盘", STYLE_ACTION, x=CX-130, y=765, w=260, h=55)
    q4 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=855, w=200, h=75)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+230, y=662.5, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=965, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q1, src_side="bottom", tgt_side="top")
    # q1: 是(设置正确)->子流程; 否(不正确)->修改门限 -> 回检 q1
    p.add_edge(q1, j_ber, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q1, a_thr, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_thr, q1, src_side="top", tgt_side="right",
               points=[(CX+270, 257), (CX+110, 257)])
    p.add_edge(j_ber, q2, src_side="bottom", tgt_side="top")
    # q2: 是(消除)->end_ok 顶部中线; 否(仍存在)->处理 SM_BIP8_SD
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q2, j_bip8, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_bip8, q3, src_side="bottom", tgt_side="top")
    # q3: 是(消除)->end_ok 左外侧通道 x=660 入左侧; 否(仍存在)->换 SM_BEI_SD 盘
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q3, a_bei, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_bei, q4, src_side="bottom", tgt_side="top")
    # q4: 否(消除)->end_ok 右外侧通道 x=870 入右侧; 是(仍存在)->售后
    p.add_edge(q4, end_ok, label="否", src_side="right", tgt_side="bottom")
    p.add_edge(q4, end_b, label="是", src_side="bottom", tgt_side="top")
    return p


def build_smbeisd_ber():
    p = Page("smbeisd_ber")
    p.return_node = (930, 779)
    p.add_title("SM_BEI_SD - 线路误码排查", x=250, y=15, w=640)
    p.add_note("子流程: 解决线路误码故障 (原文步骤3, 按可能原因展开) | 源: 02-告警处理/SM_BEI_SD.md p485\n"
               "输入光功率不足/过载复用公共子流程 pub_opwr; 光信号 OSNR 过低跳 OSNR_LOW-主流程; 光纤问题跳公共-线路故障排查(pub_linefault)",
               x=120, y=52, w=900, h=36)

    QX = 200; AX = 480; EX = 790; Y0 = 75; DY = 85
    start = p.add_node("进入子流程\n(线路误码故障排查)", STYLE_START, x=175, y=120, w=240, h=40)

    # 原因2-a: 输入光功率不足/过载 -> 公共光功率检查 -> 处理后判断
    q1 = p.add_node("告警机盘输入\n光功率正常?", STYLE_DECISION, x=190, y=180, w=210, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=470, y=185, w=230, h=65, link="pub_opwr")
    q1b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=190, y=300, w=210, h=75)

    # 原因2-b: 光信号 OSNR 过低 -> 跳 OSNR_LOW-主流程 (2026-08-21 补页)
    q2 = p.add_node("光信号OSNR\n是否过低?", STYLE_DECISION, x=190, y=414, w=210, h=75)
    a_osnr = p.add_node("OSNR_LOW-主流程\n(处理光信号劣化)", STYLE_JUMP, x=470, y=419, w=230, h=65, link="osnr_main")

    # 原因2-c: 光纤问题 -> 跳公共-线路故障排查(pub_linefault)
    q3 = p.add_node("光纤参数\n发生变化?", STYLE_DECISION, x=190, y=530, w=210, h=75)
    a_fiber = p.add_node("子流程: 线路故障排查\n(附录D)", STYLE_JUMP, x=470, y=535, w=230, h=65, link="pub_linefault")

    # 末尾: 排查后判消除, 未解决返回主流程
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=180, y=640, w=230, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=780, y=478, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=170, y=760, w=250, h=55, link="smbeisd_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 原因2-a: 光功率
    p.add_edge(q1, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q1b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q1, q1b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q1b, q2, label="否", src_side="bottom", tgt_side="top")
    # 原因2-b: OSNR (判断+处理+回检)
    p.add_edge(q2, a_osnr, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_osnr, q2, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q2, q3, label="否", src_side="bottom", tgt_side="top")
    # 原因2-c: 光纤参数 (判断+处理+回检)
    p.add_edge(q3, a_fiber, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_fiber, q3, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q3, q_end, label="否", src_side="bottom", tgt_side="top")
    # 已消除 -> end_ok (顶入 / 右外通道入右, 避免共线与穿入)
    p.add_edge(q1b, end_ok, label="是,已消除", src_side="right", tgt_side="top")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom")
    # 末尾: 仍存在 -> 返回主流程
    p.add_edge(q_end, ret, label="是", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("smbeisd_main", "SM_BEI_SD-主流程", build_smbeisd_main),
    ("smbeisd_ber", "SM_BEI_SD-线路误码排查", build_smbeisd_ber),
]
INDEX_ENTRIES = [
    ('SM_BEI_SD 告警\n(2 子页面)', "smbeisd_main", "left"),
]
