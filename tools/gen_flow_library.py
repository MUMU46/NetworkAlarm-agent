#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_flow_library.py — 生成「告警处理流程图集」单文件 drawio 的入口。

架构:
  - flowlib.py        共享库(Page 类 / 样式 / ANCHOR)
  - flows/<告警>.py   每个告警一个模块(builder 函数 + 本模块 PAGES/INDEX_ENTRIES)
  - flows/__init__.py 按固定顺序聚合各模块注册表
  - 本文件(入口)      聚合注册表 → 注入 PAGE_IDS/PAGE_NAMES 到 flowlib
                       → build_index / patch_index / main(生成+校验)

新增告警流程: 在 flows/ 新建 <告警>.py + 在 flows/__init__.py 的 _MODULES 加一行。
详见 skills/otn-alarm-flowchart。遵循 _drawio生成规范.md。
"""

import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

# 项目根目录加入 sys.path (tools/ 下运行也能 import flowlib / flows)
_TOOLS_DIR = Path(__file__).resolve().parent   # tools/ (含 flowlib.py + flows/)
_PROJ_ROOT = _TOOLS_DIR.parent
for _p in (str(_TOOLS_DIR), str(_PROJ_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import flowlib
from flowlib import Page, STYLE_JUMP
from flowlib import LAYER_ORDER, LAYER_OF  # 共享分层体系 (告警索引 + intr_locate 用)
from flows import PAGES, INDEX_ENTRIES

OUT = _PROJ_ROOT / "OTN告警性能知识库/05-流程图/告警处理流程图集.drawio"

# key -> diagram id / 页名, 注入 flowlib 供 Page 与跨页跳转解析
# (须在调用任何 builder 之前完成; builder 在 main() 里才被调用)
PAGE_IDS = {key: f"page_{key}" for key, _, _ in PAGES}
PAGE_IDS["index"] = "page_index"
PAGE_IDS["index_alpha"] = "page_index_alpha"
PAGE_IDS["scene_index"] = "page_scene_index"
flowlib.PAGE_IDS = PAGE_IDS
flowlib.PAGE_NAMES = {"index": "告警索引-分层", "index_alpha": "告警索引-字母序",
                      "scene_index": "场景入口",
                      **{key: name for key, name, _ in PAGES}}

# ============================================================
# 索引页专用样式 (仅导航页使用, 不属于告警流程图 STYLE_* 规范常量)
# ============================================================
# 场景大卡片(蓝) / 查找卡片(绿)
IDX_SCENE_CARD = "rounded=1;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=13;fontStyle=1;"
IDX_FIND_CARD  = "rounded=1;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=13;fontStyle=1;"
# 顶部快捷导航按钮(灰)
IDX_NAV_BTN    = "rounded=1;whiteSpace=wrap;html=1;fillColor=#f5f5f5;strokeColor=#999999;fontSize=11;"
# 分组标题条: 信号栈层(蓝) / 场景入口(橙) / 公共子流程(紫)
IDX_HDR_LAYER  = "rounded=0;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=12;fontStyle=1;fontColor=#1e4e79;"
IDX_HDR_SCENE  = "rounded=0;whiteSpace=wrap;html=1;fillColor=#ffe6cc;strokeColor=#d79b00;fontSize=12;fontStyle=1;fontColor=#7f5200;"
IDX_HDR_PUB    = "rounded=0;whiteSpace=wrap;html=1;fillColor=#e1d5e7;strokeColor=#9673a6;fontSize=12;fontStyle=1;fontColor=#5b3a6e;"
# 分层页"公共子流程"标题条 (2026-08-15 用户手动改黄, 仅此页)
IDX_HDR_PUB_YEL = "rounded=0;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656;fontSize=12;fontStyle=1;"

# ============================================================
# 分层体系 LAYER_ORDER / LAYER_OF 已移至 flowlib (共享, 告警索引 + intr_locate 用)
# ============================================================
# 分层页列布局: 每列放哪些层 (按信号栈顺序, 列内从上到下); "公共子流程" 为特殊节
# 7 列均衡布局: 设备/其他(65)拆两段连续列, 场景入口 + 公共子流程置末列 (2026-08-15)
INDEX_LAYER_COLS = [
    ["光层/物理层"],
    ["OTU/SM段层", "ODU/PM段层", "OPU层"],
    ["FlexO层", "OSU层", "SDH段层(RS/MS/AU)"],
    ["客户/业务伴随层"],
    ["设备/其他^1"],
    ["设备/其他^2"],
    ["业务中断排查", "单盘脱管/通信异常排查", "电源/风扇/温度排查",
     "单盘异常/光模块排查", "时钟/同步排查", "公共子流程"],
]
INDEX_COL_X = [20, 245, 470, 695, 920, 1145, 1370]   # 7 列 x 起点 (列宽 210, 页宽 1580)
INDEX_NODE_W = 210
INDEX_NODE_H = 46
INDEX_HDR_H = 26
# 字母序页列布局: 9 列 (大字母组拆 1/N 连续列 + DP 均衡, 页宽约 2050)
ALPHA_COL_X = [20, 245, 470, 695, 920, 1145, 1370, 1595, 1820]
ALPHA_MAX_PART = 10   # 字母组超过该条数拆为 1/N..N/N 连续列, 保序

# 场景入口卡片 (8 个症状总入口, 摘要文字与各入口 note 对齐)
SCENE_ENTRIES = [
    ("业务中断排查\n(P0-P4 全层分发, 优先级诊断)", "intr_main"),
    ("光路中断排查\n(光层专项: 逐站扫波/测光功率)", "intr_opt_main"),
    ("误码/性能劣化排查\n(FEC→SM→PM/TCMi→SDH→客户/包)", "errdeg_main"),
    ("保护倒换异常排查\n(OLP/ODUk 1+1/OMSP/OCP路由/OCP波长)", "protect_main"),
    ("单盘脱管/通信异常排查\n(COMFAIL/DCC/OSC 中断类)", "comm_main"),
    ("电源/风扇/温度排查\n(电源21·风扇2·温度7)", "env_main"),
    ("单盘异常/光模块/激光器排查\n(28 个硬件类告警)", "bl_main"),
    ("时钟/同步排查\n(频率同步·时间输入·PTP 26 个)", "cs_main"),
]

# 链接前缀(新规范: data:page/id,X)与历史前缀(data:page/d,X)均兼容解析
_LINK_PREFIXES = ("data:page/id,", "data:page/d,")


def link_target(link_attr):
    """从 link 属性提取目标 diagram id, 兼容新(id)旧(d)两种前缀。"""
    if not link_attr:
        return None
    for pfx in _LINK_PREFIXES:
        if pfx in link_attr:
            return link_attr.split(pfx)[-1]
    return None


def find_links(diagram_el):
    """收集 diagram 内所有带 link 的节点(UserObject 或 mxCell), 返回 [(element, target_id)]。"""
    out = []
    for c in diagram_el.findall(".//*[@link]"):
        tgt = link_target(c.get("link"))
        if tgt is not None:
            out.append((c, tgt))
    return out


# ============================================================
# 告警索引页 (分层布局) + 字母序页
# ============================================================
def _alarm_entries_by_layer():
    """告警 INDEX_ENTRIES(col=left) 按 LAYER_OF 分组。返回 (by, unknown)。"""
    by = {layer: [] for layer in LAYER_ORDER}
    unknown = []
    for text, key, col in INDEX_ENTRIES:
        if col != "left":
            continue
        layer = LAYER_OF.get(key)
        if layer:
            by[layer].append((text, key))
        else:
            unknown.append((text, key))
    return by, unknown


def _public_entries():
    """公共子流程 (col=right) 条目。"""
    return [(text, key) for text, key, col in INDEX_ENTRIES if col == "right"]


def _layout_columns(p, cols_of_groups, y_start=110, x_positions=None):
    """多列分组布局。cols_of_groups = [[(header, [(text,key),...], hdr_style), ...], ...]
    每列从 y_start 纵向放置: 彩色标题条(rounded) + 其下告警节点 (process 框图);
    条目高度按文字行数自适应(1-2 行 h=46, 3 行 h=64), 避免文字溢出边框。返回各列最大 y。"""
    xs = x_positions or INDEX_COL_X
    max_y = y_start
    for ci, groups in enumerate(cols_of_groups):
        if ci >= len(xs):
            break
        x = xs[ci]
        y = y_start
        for header, items, hdr_style in groups:
            p.add_node(header, hdr_style, x=x, y=y, w=INDEX_NODE_W, h=INDEX_HDR_H)
            y += INDEX_HDR_H + 6
            for text, key in items:
                nlines = max(1, text.count("\n") + 1)
                h = INDEX_NODE_H if nlines <= 2 else 64
                p.add_node(text, STYLE_JUMP, x=x, y=y,
                           w=INDEX_NODE_W, h=h, link=key)
                y += h + 6
            y += 14  # 组间额外间距
        max_y = max(max_y, y)
    return max_y


def _hdr_style_for(layer):
    """层标题条样式: 场景入口=橙 / 公共子流程=紫 / 信号栈层=蓝。"""
    if "排查" in layer or "入口" in layer:
        return IDX_HDR_SCENE
    if layer == "公共子流程":
        return IDX_HDR_PUB
    return IDX_HDR_LAYER


def _add_nav_row(p, navs, y=50):
    """顶部快捷导航行: [(显示文字, 目标key), ...] 从左到右排列。"""
    x = 20
    for text, key in navs:
        p.add_node(text, IDX_NAV_BTN, x=x, y=y, w=190, h=40, link=key)
        x += 210


def build_scene_index():
    """场景入口: 症状入口 8 卡 + 查找途径 3 卡 + 公共子流程 11 卡, 一屏总导航页。"""
    p = Page("scene_index")
    p.return_node = False
    p.add_title("告警处理流程图集 - 场景入口", x=250, y=12, w=660)
    p.add_note("按故障现象选入口排查; 或按告警代码/业务指纹直达。点击卡片进入对应页面。",
               x=130, y=52, w=780, h=22)

    # ---- 分区 1: 按故障现象排查 (8 张蓝色大卡片, 2 行 x 4 列) ----
    y1 = 95
    p.add_note("按故障现象排查（推荐）", x=20, y=y1, w=400, h=22)
    CW, CH = 270, 100; GX, GY = 20, 18
    for i, (text, key) in enumerate(SCENE_ENTRIES):
        r, c = divmod(i, 4)
        p.add_node(text, IDX_SCENE_CARD, x=20 + c * (CW + GX), y=y1 + 30 + r * (CH + GY),
                   w=CW, h=CH, link=key)

    # ---- 分区 2: 按告警代码查找 (3 张横条绿卡片) ----
    y2 = y1 + 30 + 2 * (CH + GY) + 10
    p.add_note("按告警代码 / 业务指纹查找", x=20, y=y2, w=400, h=22)
    finds = [
        ("告警索引-分层\n(14 个层 · 179 个告警流程)", "index"),
        ("告警索引-字母序\n(A-Z 全部告警)", "index_alpha"),
        ("业务类型-告警指纹速查\n(29 条组合指纹 → 故障点)", "fingerprint_main"),
    ]
    FH = 70
    # 卡片 x/宽 (2026-08-15 用户手动收窄: 380→350/362/354, x 微调)
    find_pos = [(20, 350), (409, 362), (806, 354)]
    for (fx, fw), (text, key) in zip(find_pos, finds):
        p.add_node(text, IDX_FIND_CARD, x=fx, y=y2 + 30, w=fw, h=FH, link=key)

    # ---- 分区 3: 公共检查子流程 (11 张紫色小卡片, 5+5+1 三行) ----
    y3 = y2 + 30 + FH + 14
    p.add_note("公共检查子流程（全文件唯一，被各告警流程复用）", x=20, y=y3, w=500, h=22)
    pubs = _public_entries()
    PW, PH = 210, 52
    # 每行 5 张 (2026-08-15 用户手动调整: 原 6 列, 第 11 张落第 3 行 (20,650))
    for i, (text, key) in enumerate(pubs):
        if i < 10:
            r, c = divmod(i, 5)
            y = y3 + 30 + r * (PH + 14)
        else:
            c, y = 0, 650
        p.add_node(text, IDX_HDR_PUB, x=20 + c * (PW + 16), y=y, w=PW, h=PH, link=key)

    # ---- 底部: 使用说明入口 ----
    y4 = 740  # 用户: 公共卡 3 行后手动下移 (原 y3+30+2*(PH+14)+8=655)
    p.add_node("使用说明与图例 (打开顺序·样式规范·排查心法) →", IDX_NAV_BTN,
               x=20, y=y4, w=460, h=40, link="guide_main")
    p.add_note("本文件单文件多页面: 场景入口 → 告警索引 → 各告警处理流程; 流程内紫色节点可跨页跳转。",
               x=20, y=y4 + 52, w=1140, h=22)
    return p


def build_index():
    """告警索引-分层: 7 列均衡布局 + 彩色层标题条 + 顶部快捷导航。
    布局含 2026-08-15 用户手动调整: 说明左对齐(400→30)、分层依据说明移至顶部(y=90)、
    导航行/列区下移(+110)、公共子流程标题条改黄、底部说明移除。"""
    p = Page("index")
    p.add_title("告警处理流程图集 (按网络分层)", x=400, y=12, w=660)
    p.add_note("按 OTN 信号栈分层组织, 点击节点进入对应流程; 「设备/其他」拆两列显示。",
               x=30, y=52, w=760, h=22)
    p.add_note("分层依据: 业务中断告警排查优先级.md 的 OTN 信号栈 (光层→OTU→ODU→OPU→SDH段→客户层)。"
               "FEC 归 OTU 子层; SM_* 段开销属 OTU 层; TCMi/PM 属 ODU 层。",
               x=30, y=90, w=1500, h=30)
    _add_nav_row(p, [("← 场景入口", "scene_index"), ("按字母顺序浏览 →", "index_alpha"),
                     ("业务指纹速查 →", "fingerprint_main"), ("使用说明 →", "guide_main")], y=160)

    by, unknown = _alarm_entries_by_layer()

    def groups_for(layers):
        out = []
        for layer in layers:
            if layer == "公共子流程":
                pubs = _public_entries()
                if pubs:
                    out.append(("公共子流程 (全文件唯一)", pubs, IDX_HDR_PUB_YEL))
            elif layer == "设备/其他^1":
                items = by.get("设备/其他", [])
                half = (len(items) + 1) // 2
                out.append((f"设备/其他 ({len(items)}), 1/2", items[:half], _hdr_style_for("设备/其他")))
            elif layer == "设备/其他^2":
                items = by.get("设备/其他", [])
                half = (len(items) + 1) // 2
                out.append((f"设备/其他 ({len(items)}), 2/2", items[half:], _hdr_style_for("设备/其他")))
            else:
                items = by.get(layer, [])
                if items:
                    out.append((f"{layer} ({len(items)})", items, _hdr_style_for(layer)))
        return out

    cols = [groups_for(layers) for layers in INDEX_LAYER_COLS]
    if unknown:
        cols.append([("未分类", unknown, _hdr_style_for("未分类"))])
    _layout_columns(p, cols, y_start=220)
    return p


def _entry_h(text):
    """索引条目高度: 1-2 行 46, 3 行及以上 64 (防文字溢出)。"""
    return 64 if text.count("\n") + 1 >= 3 else 46


def _group_h(items):
    """一组(标题条 + 条目)的列内高度。"""
    return 26 + 6 + sum(_entry_h(t) + 6 for t, _ in items) + 14


def _split_parts(groups, max_part):
    """字母组拆分为连续小列, 保序。超出 max_part 条的组标 1/N..N/N 连续列。"""
    parts = []
    for letter, items in groups:
        if len(items) <= max_part:
            parts.append((f"{letter} ({len(items)})", items))
        else:
            n = (len(items) + max_part - 1) // max_part
            size = (len(items) + n - 1) // n
            for k in range(n):
                sl = items[k * size:(k + 1) * size]
                if sl:
                    parts.append((f"{letter} ({len(items)}), {k + 1}/{n}", sl))
    return parts


def _dp_balance(parts, ncol):
    """把保序 parts 序列切成 ncol 列, 动态规划最小化最大列高。返回列分组列表。"""
    hs = [_group_h(items) for _, items in parts]
    n = len(parts)
    pref = [0]
    for h in hs:
        pref.append(pref[-1] + h)
    INF = float("inf")
    dp = [[INF] * (n + 1) for _ in range(ncol + 1)]
    cut = [[0] * (n + 1) for _ in range(ncol + 1)]
    dp[0][0] = 0
    for k in range(1, ncol + 1):
        for i in range(k, n + 1):
            best, bc = INF, 0
            for j in range(k - 1, i):
                cand = max(dp[k - 1][j], pref[i] - pref[j])
                if cand < best:
                    best, bc = cand, j
            dp[k][i] = best
            cut[k][i] = bc
    cols, i, k = [], n, ncol
    while k > 0:
        j = cut[k][i]
        cols.append(parts[j:i])
        i, k = j, k - 1
    cols.reverse()
    return cols


def build_index_alpha():
    """告警索引-字母序: 全部告警按告警代码 A-Z 排列, 首字母分组, 9 列均衡布局。
    大字母组(>10 条)拆为 1/N 连续列, DP 切分最小化最大列高, 避免单列过长。"""
    p = Page("index_alpha")
    p.add_title("告警处理流程图集 (按字母顺序)", x=300, y=12, w=660)
    p.add_note("全部告警按告警代码字母序排列。点击节点进入对应流程。"
               "告警较多的字母组拆为 1/2、1/3 连续列, 按列号顺序阅读。",
               x=130, y=52, w=860, h=22)
    # 导航行/列区下移 40 (2026-08-15 用户手动调整)
    _add_nav_row(p, [("← 场景入口", "scene_index"), ("← 分层视图", "index"),
                     ("业务指纹速查 →", "fingerprint_main"), ("使用说明 →", "guide_main")], y=90)

    # 收集告警, 按首 token (告警代码) 排序; 英文 ASCII 自然排在中文字符前
    alarms = [(text, key) for text, key, col in INDEX_ENTRIES if col == "left"]
    alarms.sort(key=lambda t: t[0].replace("\n", " ").split(" ")[0])

    # 按首字母分组 (保序)
    groups_by_letter = {}
    order = []
    for text, key in alarms:
        tok = text.replace("\n", " ").split(" ")[0]
        letter = tok[0].upper() if (tok and tok[0].isascii() and tok[0].isalpha()) else "其他"
        if letter not in groups_by_letter:
            groups_by_letter[letter] = []
            order.append(letter)
        groups_by_letter[letter].append((text, key))

    parts = _split_parts([(l, groups_by_letter[l]) for l in order], ALPHA_MAX_PART)
    cols = _dp_balance(parts, len(ALPHA_COL_X))
    cols_of_groups = [[(label, items, IDX_HDR_LAYER) for label, items in col] for col in cols]
    _layout_columns(p, cols_of_groups, y_start=150, x_positions=ALPHA_COL_X)
    return p


# ============================================================
# 公共子流程调用方收集 (方案B 两级返回: 公共页底部生成"返回: 调用方"返回区)
# ============================================================
def collect_public_callers():
    """运行所有内容页 builder, 收集指向公共子流程(pub_*)的调用方。
    运行期收集(共享函数如 otu_lof._build_single 的 link 只有运行才知道);
    返回 {pub_key: [(caller_key, caller_name), ...]} (按页名排序)。
    公共页 builder 通过 flows.public.CALLERS 读取(由 main 注入)。"""
    callers = {}
    for key, name, fn in PAGES:
        if key.startswith("pub_") or key == "guide_main":
            continue
        page = fn()
        for cell in page.cells:
            if cell.tag == "UserObject" and cell.get("link"):
                tgt = link_target(cell.get("link"))
                if tgt and tgt.startswith("page_pub_"):
                    pub_key = tgt[len("page_"):]
                    callers.setdefault(pub_key, {})[key] = name
    return {pk: sorted(items.items(), key=lambda kv: kv[1]) for pk, items in callers.items()}


# ============================================================
# 主流程
# ============================================================
def main():
    force = "--force" in sys.argv
    # --update key1 key2 ...: 强制重新生成指定页面(其他页面保留)
    update_keys = []
    if "--update" in sys.argv:
        idx = sys.argv.index("--update")
        update_keys = sys.argv[idx+1:]
        for k in update_keys:
            if k not in PAGE_IDS:
                print(f"  ⚠️ 未知页面 key: {k} (忽略)")
                update_keys.remove(k)

    # 注入公共子流程调用方 (public builder 需要, force/增量均生效)
    import flows.public as public_mod
    public_mod.CALLERS = collect_public_callers()

    if force:
        # ====== 全量模式: 重建所有页面 (会覆盖手动修改, 先备份) ======
        print("[force 模式] 全量重新生成所有页面...")
        import shutil
        if OUT.exists():
            bak = OUT.with_suffix(".drawio.bak")
            shutil.copy(OUT, bak)
            print(f"  已备份到: {bak}")
        mxfile = ET.Element("mxfile")
        mxfile.set("host","Electron"); mxfile.set("modified","2026-08-11T00:00:00.000Z")
        mxfile.set("version","26.0.0")
        mxfile.set("pages", str(len(PAGES) + 3))  # 场景入口 + 告警索引-分层 + 告警索引-字母序
        # guide(说明图例)第 1 页, 其后场景入口/告警索引-分层/字母序, 再各告警页
        for key, _, fn in PAGES:
            if key == "guide_main":
                mxfile.append(fn().build())
                break
        mxfile.append(build_scene_index().build())
        mxfile.append(build_index().build())
        mxfile.append(build_index_alpha().build())
        for key, _, fn in PAGES:
            if key != "guide_main":
                mxfile.append(fn().build())
        ET.indent(mxfile, space="  ")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(mxfile).write(OUT, encoding="utf-8", xml_declaration=False)
        print(f"已生成: {OUT}")
    else:
        # ====== 增量模式 (默认): 保留已有页面, 只追加新增 ======
        print("[增量模式] 基于当前文件修改, 保留已有页面...")
        if OUT.exists():
            tree = ET.parse(OUT)
            root = tree.getroot()
            existing_ids = {d.get("id") for d in root.findall("diagram")}
        else:
            root = ET.Element("mxfile")
            root.set("host","Electron"); root.set("modified","2026-08-11T00:00:00.000Z")
            root.set("version","26.0.0")
            existing_ids = set()

        # 追加新增页面 / 更新指定页面 (已有页面保留不动, 用户手动修改不丢失)
        for key, name, fn in PAGES:
            if key in update_keys:
                # 指定更新: 移除旧页, 重新生成(在原位置插入, 避免把页挪到文件末尾)
                for i, d in enumerate(list(root)):
                    if d.tag == "diagram" and d.get("id") == PAGE_IDS[key]:
                        root.remove(d)
                        root.insert(i, fn().build())
                        break
                print(f"  更新: {name} (--update)")
            elif PAGE_IDS[key] in existing_ids:
                print(f"  保留: {name}")
                continue
            else:
                root.append(fn().build())
                print(f"  新增: {name}")

        # 索引页 (场景入口 + 告警索引-分层 + 字母序): 每次全量重建 — 导航页由 INDEX_ENTRIES 派生, 无需保留手动编辑
        # guide(说明图例)固定第 1 页, 场景入口/告警索引-分层/字母序紧随其后
        for did in (PAGE_IDS["index"], PAGE_IDS["index_alpha"], PAGE_IDS["scene_index"]):
            for d in list(root):
                if d.tag == "diagram" and d.get("id") == did:
                    root.remove(d)
        if PAGE_IDS.get("guide_main") not in {d.get("id") for d in root.findall("diagram")}:
            root.insert(0, [fn for key, _, fn in PAGES if key == "guide_main"][0]().build())
            print("  guide 页: 置最前")
        # 找 guide 当前位置, 索引页插到它之后
        idx = 0
        for i, d in enumerate(root):
            if d.tag == "diagram" and d.get("id") == PAGE_IDS.get("guide_main"):
                idx = i + 1
                break
        root.insert(idx, build_scene_index().build())
        root.insert(idx + 1, build_index().build())
        root.insert(idx + 2, build_index_alpha().build())
        print("  索引页: 重建 (场景入口 + 告警索引-分层 + 告警索引-字母序)")

        # 更新 pages 计数
        root.set("pages", str(len(root.findall("diagram"))))

        ET.indent(root, space="  ")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(root).write(OUT, encoding="utf-8", xml_declaration=False)
        print(f"已更新: {OUT}")

    # ====== 校验 ======
    tree = ET.parse(OUT); root = tree.getroot()
    print("\n[校验]")
    dids = {d.get("id") for d in root.findall("diagram")}
    print(f"  页面数: {len(dids)}")

    all01 = all("0" in [c.get("id") for c in d.findall(".//mxCell")] and
                "1" in [c.get("id") for c in d.findall(".//mxCell")] for d in root.findall("diagram"))
    print(f"  根节点 0/1: {'全部存在' if all01 else '缺失!'}")

    # 单页 id 唯一性 (drawio 打开时要求; 重复会报 Duplicate ID 加载失败)
    # 注意: UserObject 形式节点的 id 在 UserObject 上, mxCell 形式 id 在 mxCell 上
    dup_ids = 0
    for d in root.findall("diagram"):
        cnt = Counter(c.get("id") for c in d.findall(".//*[@id]") if c.get("id"))
        dups = {k: v for k, v in cnt.items() if v > 1}
        for k, v in dups.items():
            dup_ids += v
            print(f"    [重复id] [{d.get('name')}] '{k}' 出现 {v} 次")
    print(f"  单页id重复: {dup_ids} (应为0)")

    emoji = sum(len(re.findall(r'[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]', c.get("value","") + c.get("label","")))
                for d in root.findall("diagram") for c in d.findall(".//*[@value] | .//*[@label]"))
    print(f"  emoji 残留: {emoji} (应为0)")

    bad = sum(1 for d in root.findall("diagram") for _, tgt in find_links(d)
              if tgt not in dids)
    print(f"  跳转链接无效: {bad} (应为0)")

    # 边穿越 (无 waypoint 的正交边按 L/S 形建模, 与 check_edges.label_model_path 同源)
    from check_edges import label_model_path as _lmp
    def cross(x1,y1,x2,y2,rx,ry,rw,rh):
        for i in range(25):
            t=i/24; px=x1+(x2-x1)*t; py=y1+(y2-y1)*t
            if rx<px<rx+rw and ry<py<ry+rh: return True
        return False
    total_cross = 0
    for d in root.findall("diagram"):
        rects={}
        # 收集所有顶点矩形: 兼容 mxCell 形式(id 在 mxCell) 与 UserObject 形式(id 在 UserObject)
        for el in d.iter():
            vcell = None
            if el.tag == "mxCell" and el.get("vertex") == "1" and el.get("id"):
                vcell, vid = el, el.get("id")
            elif el.tag == "UserObject":
                mc = el.find("mxCell")
                if mc is not None and mc.get("vertex") == "1":
                    vcell, vid = mc, el.get("id")
            if vcell is None:
                continue
            g = vcell.find("mxGeometry")
            if g is None:
                continue
            label = el.get("label", vcell.get("value", ""))
            rects[vid]=(float(g.get("x",0)),float(g.get("y",0)),float(g.get("width",0)),float(g.get("height",0)),label)
        for c in d.findall(".//mxCell[@edge]"):
            s,t=c.get("source"),c.get("target")
            if s not in rects or t not in rects: continue
            sx,sy,sw,sh,_=rects[s]; tx,ty,tw,th,_=rects[t]
            st=c.get("style","")
            se=re.search(r'exitX=([\d.]+);exitY=([\d.]+)',st); te=re.search(r'entryX=([\d.]+);entryY=([\d.]+)',st)
            ex,ey=(sx+float(se.group(1))*sw,sy+float(se.group(2))*sh) if se else (sx+sw/2,sy+sh)
            ix,iy=(tx+float(te.group(1))*tw,ty+float(te.group(2))*th) if te else (tx+tw/2,ty)
            waypoints=[]
            arr=c.find(".//mxGeometry/Array")
            if arr is not None:
                for pt in arr.findall("mxPoint"): waypoints.append((float(pt.get("x")),float(pt.get("y"))))
            path=_lmp(ex,ey,ix,iy,st,waypoints)
            for i in range(len(path)-1):
                x1,y1=path[i]; x2,y2=path[i+1]
                for nid,(rx,ry,rw,rh,label) in rects.items():
                    if nid in (s,t): continue
                    if cross(x1,y1,x2,y2,rx,ry,rw,rh):
                        total_cross+=1; print(f"    [穿越] [{d.get('name')}] {s[-3:]}->{t[-3:]} 穿过 '{label[:16]}'")
                        break
    print(f"  边穿越节点: {total_cross} (应为0)")

    # 方向冲突
    conflict = 0
    for d in root.findall("diagram"):
        out_d=defaultdict(list); in_d=defaultdict(list)
        for c in d.findall(".//mxCell[@edge]"):
            st=c.get("style","")
            sx=re.search(r'exitX=([\d.]+);exitY=([\d.]+)',st)
            ex=re.search(r'entryX=([\d.]+);entryY=([\d.]+)',st)
            sd=(sx.group(1),sx.group(2)) if sx else None
            td=(ex.group(1),ex.group(2)) if ex else None
            out_d[c.get("source")].append(sd); in_d[c.get("target")].append(td)
        for n,dirs in out_d.items():
            if len(dirs)>1 and (sum(1 for x in dirs if x is None)>1 or len(set(dirs))<len(dirs)):
                conflict+=1; print(f"    [出边冲突] [{d.get('name')}] @{n[-4:]}")
        for n,dirs in in_d.items():
            if len(dirs)>1 and (sum(1 for x in dirs if x is None)>1 or len(set(dirs))<len(dirs)):
                conflict+=1; print(f"    [入边冲突] [{d.get('name')}] @{n[-4:]}")
    print(f"  边方向冲突: {conflict} (应为0)")

    name_ok = all(not d.get("name")[0].isdigit() for d in root.findall("diagram"))
    print(f"  标签页名无数字前缀: {'通过' if name_ok else '未通过!'}")

    # 公共子流程去重检查: pub_low/pub_high 各只有一页
    dup = [d.get("name") for d in root.findall("diagram") if "公共-" in d.get("name")]
    print(f"  公共子流程页: {dup} (各仅一份)")

    print("\n  各页面:")
    for d in root.findall("diagram"):
        rv = len([c for c in d.findall(".//mxCell[@vertex]") if not("text;" in c.get("style","") and "strokeColor=none" in c.get("style",""))])
        re_n = len(d.findall(".//mxCell[@edge]"))
        # 跳转计数: link 可能在 mxCell 或 UserObject 上, 用 find_links 统一统计
        nl = len(find_links(d))
        print(f"    {d.get('name')}: {rv}节点 {re_n}边 {nl}跳转")

    # ====== 硬性门禁 (退出码, CI 依赖) ======
    # 六项全量门槛: id重复/emoji/无效跳转/页名数字前缀/边穿越/边方向冲突, 任一项非零即失败。
    hard_fail = dup_ids > 0 or emoji > 0 or bad > 0 or not name_ok or total_cross > 0 or conflict > 0
    if hard_fail:
        print(f"\n✗ 校验失败: id重复={dup_ids} emoji={emoji} 无效跳转={bad} "
              f"页名数字前缀={'有' if not name_ok else '无'} 边穿越={total_cross} 边方向冲突={conflict}")
        sys.exit(1)
    print("\n✓ 硬性校验通过 (id重复/emoji/无效跳转/页名/边穿越/边方向冲突 全 0)")


if __name__ == "__main__":
    main()
