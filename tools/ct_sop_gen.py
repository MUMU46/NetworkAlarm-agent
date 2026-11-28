#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ct_sop_gen.py — CiTRANS 600 告警 SOP 生成器 (阶段3)。

从 _kb_data_ct.json 按《CiTRANS 600系列产品 告警与性能参考 D05》处理步骤忠实转换
0-8 节 SOP。分支机制整体复用 fw_sop_gen 的审计成熟件 (GOTO_RE 家族 / 环回出口抑制 /
无需处理 END_NOP / 判断步净化); 本文件只做 D05 特有形态的适配:

1. 「处理步骤-支路盘告警/-线路盘告警」多分段: 各段编号从 1 重开 → 跨段全局重编号,
   段内「➔步骤N」按段内序号重映射到全局号;
2. 条目内嵌套子枚举「1) 2) 3)」(AU_AIS 环回定位步): 顺序计数守卫防被误切为新步骤;
3. 命名空间三库防护: 与 OTN/FW 已有 SOP 同名时追加 -CT 后缀 (load_sop 目录回退链
   先命中先库, 无后缀会遮蔽前库同码 SOP)。

红线: 步骤内容照抄原文; 结构性/运维推断内容一律标 [运维补充]; 不编造。

用法: python3 tools/ct_sop_gen.py [--limit N] [--only CODE,...]
输出: CiTRANS600告警性能知识库/06-告警处理流程SOP/SOP-<代码>-<中文名|描述>.md
"""

import argparse
import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_CT_VAULT = _ROOT / "CiTRANS600告警性能知识库"
_SOP_DIR = _CT_VAULT / "06-告警处理流程SOP"
_DOC_NAME = "《CiTRANS 600系列产品 告警与性能参考 D05》"

# 分支机制复用自 fw_sop_gen (2026-08 审计沉淀件, 勿在本文件重复实现)
from fw_sop_gen import (   # 分支机制核心件; extract/resolve 经 step_branches 间接复用
    step_branches_xref, set_xref_enum_names, is_site, step_title,
    preprocess_steps_text, clean_code_dots, norm_netop, is_escalate_step,
    _cjk_squeeze,
)
from flowlib import high_risk_hit as _risk_hit

# D05 页眉/页脚噪音行 (build_kb 阶段已大部剥离, 此处兜底行内残片)
_HEADER_RE = re.compile(r"CiTRANS\s*600\s*系?列?\s*产?品?告警与性能参考")
_FIG_RE = re.compile(r"^图\s*\d+\s*[-–]\s*\d+$")
_SEG_RE = re.compile(r"^【(处理步骤[^】]*)】\s*$", re.M)


_CJK_GAP_RE = re.compile(r"(?<=[\u4e00-\u9fff])[ \u00a0\u3000]+(?=[\u4e00-\u9fff])")


def ct_preprocess(text):
    """段级文本净化: 页眉残片行剔除 / 孤立图号行与其紧随短题注剔除 /
    CJK 字符间换行空格塌缩 (2026-08-28 CT 复核: 「仍 存在」「操 作后」类 PDF
    断行空格拆散极性词与关键词, 致 OSPF_NBR_STATE_CHANGE 4-B 「仍存在」判成
    pos → pos→ESC 边被丢、条件串线; 塌缩后照抄语义不变, 仅去排版噪声)。
    忠实性: 只删排版残片与断行空格, 不动任何语义文字。"""
    text = _CJK_GAP_RE.sub("", text or "")
    out = []
    i = 0
    lines = [l for l in (text or "").split("\n")
             if not _HEADER_RE.search(l)]
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if _FIG_RE.match(s):
            # 吞掉图号行 + 紧随的一行短题注 (非空、无句读、≤24字)
            j = i + 1
            cap = lines[j].strip() if j < len(lines) else ""
            if cap and len(cap) <= 24 and not re.search(r"[。；;！？]", cap):
                i = j + 1
            else:
                i = j
            continue
        out.append(ln)
        i += 1
    return "\n".join(out)


# 2026-09-03 P4 符号伪影: 手册子项裸编号「4 如告警消失…」(CT 28 文件)与项目符
# 「¡ 是：」行, 并入步骤内容时剥行首标记; 图号丢失的「如中1所示」补「图」字
_ITEM_NOISE_RE = re.compile(r"^(?:\d{1,2}|¡)\s+(?=[\u4e00-\u9fff（(])")


def _clean_item_line(s):
    # 纯标记行 (手册 bullet 「¡」独占一行) 整行丢弃, 拼接后曾成「。 ¡ 线路速率…」伪影
    if s.strip() in ("¡", "l", "•"):
        return ""
    return _ITEM_NOISE_RE.sub("", s)


def _clean_step_text(t):
    return re.sub(r"如中(\d+)\s*所示", r"如图中\1所示", t)   # 兼容「如中1 所示」带空白形态


def parse_steps_ct(text):
    """带守卫的步骤解析 (仿 fw parse_steps):
    - 顶层新步骤仅在「编号 == 上一顶层步骤号+1」时接纳, 其余数字开头行并入当前内容 ——
      防 D05 嵌套子枚举 1)/2)/3) 与失效跳转号把一步切碎;
    - 首个编号行无条件接纳 (容错首步号缺失场景)。"""
    steps = []
    cur_no, buf = None, []
    for ln in (text or "").split("\n"):
        s = ln.strip()
        m = re.match(r"^(\d+)[.、)]\s*(.*)$", s)
        if m:
            no = int(m.group(1))
            fresh = cur_no is None
            seq_ok = cur_no is not None and no == cur_no + 1
            if fresh or seq_ok:
                if cur_no is not None:
                    steps.append((cur_no, _clean_step_text(" ".join(buf).strip())))
                cur_no, buf = no, [m.group(2)]
                continue
            # 非连续编号行 (嵌套子枚举 1)2)3) / 失效跳转号): 并入当前内容 ——
            # 2026-08-27 评审 P1-2: 此前此处落空整行被丢, 违背忠实转换红线
            buf.append(s)
            continue
        elif cur_no is not None and s:
            _cl = _clean_item_line(s)
            if _cl:
                buf.append(_cl)
            continue
        elif cur_no is not None and not s:
            continue
        # 未开始编号前的散行丢弃 (标题残留)
    if cur_no is not None:
        steps.append((cur_no, _clean_step_text(" ".join(buf).strip())))
    return [(n, c) for n, c in steps if c]


def split_segments(raw):
    """【处理步骤-X】标记切分 → [(段名或None, 段文本)]。"""
    segs, cur, name = [], [], None
    for ln in (raw or "").split("\n"):
        m = _SEG_RE.match(ln.strip())
        if m:
            segs.append((name, "\n".join(cur)))
            cur, name = [], m.group(1)
        else:
            cur.append(ln)
    segs.append((name, "\n".join(cur)))
    return [(n, t) for n, t in segs if t.strip()]


_DISPATCH_TITLE = "按【处理步骤】小节分段选择对应的排障流程"

def parse_steps_multiseg(raw):
    """D05 多分段解析主入口: 全局重编号 + 段内 goto 号重映射。
    返回 [(global_no, content, seg_label_or_None)]。

    结构性修复 (2026-08-27 走查发现): 多分段 = 手册按机盘身份并列的多套完整流程,
    段间互不引用 → 直连后第二段起全是无入边孤岛 (AU_AIS 4-E..4-J 不可达, 违反
    G0 可达性本意)。解法对齐规则6-6「wrapper 给每层一个 goto 选项」范式:
      - 注入 1 号分流首步 (_DISPATCH_TITLE), 分支文案照抄各段标记原文;
      - 各段顺延编号, 段内 ➔步骤N 在新坐标系下重映射 (段外悬空目标去箭头化,
        防 resolve_gotos 在全局坐标系误配路由, 2026-08-27 评审 P1-3);
      - dispatch 步本身不含手册 goto, gen_sop 阶段为它直接写出各段分支行
        (段首 sid 必须按 main_steps 过滤升级步后的实际位次推导 —— 按 parse
        步数累加会错一位, 2026-08-27 G0 实测 AU_AIS 线路盘段首 4-F→4-G 错配)。
    分两趟: 先收集 remap 与占位符, 再统一回填, 保证前向跳转也能解析。"""
    segments = []                              # [(seg_label_or_None, [(local_no, content)])]
    for _name, seg_text in split_segments(ct_preprocess(raw)):
        seg_steps = parse_steps_ct(preprocess_steps_text(seg_text))
        if seg_steps:
            segments.append((_name, seg_steps))

    if len(segments) <= 1:
        all_steps = []
        remap = {}
        for si, ssteps in enumerate(segments):
            lbl = segments[si][0]
            for lno, c in ssteps:
                gno = len(all_steps) + 1
                remap[(si, lno)] = gno
                all_steps.append((gno, re.sub(r"➔\s*步\s*骤\s*(\d+)",
                                              lambda m: f"⟦G{si}:{m.group(1)}⟧", c), lbl))
        return _fill_placeholders(all_steps, remap)

    # 布局: 1 号=分流首步; 其后各段顺延
    steps_out = [[1, _DISPATCH_TITLE, None]]
    remap = {}                                  # (seg_idx, local_no) -> global_no
    gno_cursor = 2
    for gi, (lbl, ssteps) in enumerate(segments):
        for lno, c in ssteps:
            remap[(gi, lno)] = gno_cursor
            steps_out.append([gno_cursor,
                              re.sub(r"➔\s*步\s*骤\s*(\d+)",
                                     lambda m, _si=gi: f"⟦G{_si}:{m.group(1)}⟧", c), lbl])
            gno_cursor += 1
    return _fill_placeholders(steps_out, remap)


_dangling_goto_count = 0


def _fill_placeholders(all_steps, remap):
    """⟦G<seg>:<local>⟧ → 「➔步骤<全局号>」(段内可解析者); 跨段/悬空目标去箭头化
    为「（原文➔步骤N）」—— 保留溯源信息但不构成路由箭头, 防 fw resolve_gotos
    在全局坐标系下把悬空段号误配到同号的他段步骤 (2026-08-27 评审 P1-3)。"""
    global _dangling_goto_count
    fixed = []

    def _rew(m):
        global _dangling_goto_count
        key = (int(m.group(1)), int(m.group(2)))
        tgt = remap.get(key)
        if tgt:
            return f"➔步骤{tgt}"
        _dangling_goto_count += 1
        return f"（原文➔步骤{m.group(2)}）"

    for g, c, lbl in all_steps:
        fixed.append((g, re.sub(r"⟦G(\d+):(\d+)⟧", _rew, c), lbl))
    return fixed


def safe_name(code):
    """SOP 文件名; 三库同名遮蔽防护: OTN→FW→CT 回退链中任何前库占用同名即加 -CT。"""
    n = re.sub(r'[\\/:*?"<>|]', "_", f"SOP-{code}")[:80]
    for lib in ("OTN告警性能知识库", "FonsWeaver告警性能知识库"):
        if (_ROOT / lib / "06-告警处理流程SOP" / (n + ".md")).exists():
            return n + "-CT"
    return n


_CN_FALLBACK = {
    # 高频 D05 家族的中文定位语 (仅用于标题可读性, 非内容编造; 取自含义首句关键词)
}


def cn_title(e):
    cn = (e.get("中文全称") or "").strip()
    if cn:
        return cn
    # 从含义首句提取短语级中文 (照抄原文片段, ≤14字), 提不出则留空
    m = re.match(r"([^。；\n]{2,14}?告警|[^。；\n]{2,14}?事件|[^。；\n]{2,14}?性能)",
                 e.get("subsections", {}).get("含义", ""))
    return m.group(1) if m else ""


def gen_sop(e):
    code = e["name"]
    cn = _cjk_squeeze(cn_title(e))
    subs = e["subsections"]
    raw_steps = subs.get("处理步骤", "")
    segs = split_segments(ct_preprocess(raw_steps)) if _SEG_RE.search(raw_steps or "") else []
    is_multiseg = len([1 for _n, t in segs if t.strip()]) > 1
    steps = parse_steps_multiseg(raw_steps) if _SEG_RE.search(raw_steps or "") else \
        [(n, c, None) for n, c in
         parse_steps_ct(preprocess_steps_text(ct_preprocess(raw_steps)))]
    if not steps:
        raw = " ".join(preprocess_steps_text(ct_preprocess(raw_steps)).split())
        if raw:
            steps = [(1, raw, None)]
    # 跨行断词塌缩 (2026-08-29, 移植 r800): 所有来源路径的步骤内容在此统一收拢
    # (ct_preprocess 只塌缩行内 CJK 空格, join 产生的跨行断词空格在此收拢)
    steps = [(n, _cjk_squeeze(c), lbl) for n, c, lbl in steps]
    esc_steps = [s for s in steps if is_escalate_step(s[1])]
    main_steps = [s for s in steps if not is_escalate_step(s[1])]
    esc_nos = {n for n, *_ in esc_steps}
    sev = e.get("severity") or "未标"
    chapter = e.get("章节", "")
    # 多分段: 各段首 sid 按 main_steps 实际枚举位次推导 (sid = 4-{chr(65+i)})。
    # 2026-08-27 修复: 此前按段内 parse 步数累加游标, 升级步被剔出 main_steps 后
    # 后续段首错一位 (AU_AIS 线路盘段首 4-F 被写成 4-G, G0 抓到段首孤岛)。
    seg_first_gnos = []
    if is_multiseg:
        _seen = []
        for _i, (_no, _c, _seg) in enumerate(main_steps):
            if _c == _DISPATCH_TITLE or _seg is None:
                continue
            if _seg not in _seen:
                _seen.append(_seg)
                seg_first_gnos.append((_i, _seg))

    L = []
    L.append("---")
    L.append(f"告警代码: {code}")
    L.append(f"告警名称: {cn or '手册未给中文名'}")   # 2026-09-03 P4⑨: 占位不加括号 (报告模板外层再包会成双括号)
    L.append(f"源文档章节: {chapter}(源 PDF p{e['page']})")
    L.append(f"告警级别: {sev}")
    L.append("适用产品: 烽火 CiTRANS 600 系列（OTN/POTN/SPN）")
    L.append("SOP版本: v1.0（自动转换）")
    L.append(f"tags: [SOP, 告警处理, {code}]")
    L.append("---\n")
    L.append(f"# {code}（{cn or '告警'}）处理 SOP\n")
    attr = (subs.get("告警类型", "") or "").strip().replace("\n", " ／ ")
    L.append(f"> 本 SOP 由{_DOC_NAME}忠实转换；处理步骤全部照抄手册原文，"
             "运维推断以「运维补充」标注，不编造。流程图页面见 8.2 节引用文档。\n")
    L.append("\n---\n")
    L.append("## 0. 文档使用说明\n")
    L.append("- **操作位置标签**：每步标注【网管】（远程网管操作）或【下站】（现场操作）。")
    L.append("- **可追溯标记**：`[手册 步骤N]` 对应手册处理步骤编号（多分段条目为跨段连续编号）；"
             "`[运维补充]` 为运维经验。")
    L.append("- **高危操作**：更换机盘/环回/拔插等中断业务操作标注「高危」。")
    L.append("- **条件句**：手册「是：…➔步骤N」类条件跳转原样保留在操作内容中。\n")
    # 1 概述
    L.append("---\n\n## 1. 告警概述\n")
    L.append("### 1.1 含义与触发机制\n")
    L.append(_cjk_squeeze(clean_code_dots(subs.get("含义", "（手册未提供）").strip())) + "\n")
    bg = (subs.get("背景信息", "") or "").strip()
    if bg:
        L.append("\n### 1.2 背景信息\n")
        L.append(_cjk_squeeze(clean_code_dots(bg)) + "\n")
    L.append(f"\n> 源：手册 {chapter}\n")
    L.append("### 1.3 对系统的影响\n")
    L.append(_cjk_squeeze(clean_code_dots(subs.get("对系统的影响", "手册未描述。").strip())) + "\n")
    L.append(f"\n### 1.4 告警级别\n\n{sev}" +
             ("（手册属性表原印值）" if sev == "通信中断" else "") + "\n")
    if attr:
        L.append(f"**告警类型/级别表（手册原文）：** {attr}\n")
    L.append("### 1.5 可能原因\n")
    reasons = [r.strip() for r in re.split(r"\n", subs.get("可能原因", "")) if r.strip()]
    reasons = [re.sub(r"^u\s*", "", r) for r in reasons]
    reasons = [_cjk_squeeze(clean_code_dots(r)) for r in reasons if r and r != "u"]
    if reasons:
        L.append("| # | 原因（手册原文） |")
        L.append("|---|------|")
        for i, r in enumerate(reasons, 1):
            L.append(f"| {i} | {r} |")
    else:
        L.append("手册未列举可能原因。")
    L.append(f"\n> 源：手册 {chapter} 可能原因\n")
    # 2 准备
    L.append("---\n\n## 2. 排查前准备\n")
    L.append("### 2.1 权限与信息准备【网管】\n")
    L.append("- [ ] 网管告警/性能查看权限")
    L.append("- [ ] 记录告警定位信息（网元、单盘、线路号）\n")
    L.append("### 2.2 现场工具清单【下站】 `[运维补充]`\n")
    L.append("- [ ] 防静电手环、插拔工具；如涉及更换，备件与在用型号一致\n")
    # 3 定位
    L.append("---\n\n## 3. 第一步：告警定位与初步判断【网管】\n")
    first_loc = next((c for _, c, *_ in steps if re.search(r"确认.{0,10}(网元|单盘|机盘|定位|线路号|网块)", c)), None)
    L.append("### 3.1 确认并定位告警\n")
    if first_loc:
        L.append(f"1. 【网管】{first_loc} `[手册 步骤定位]`\n")
    else:
        L.append(f"1. 【网管】进入网管查看 {code} 告警，确定产生该告警的网元、机盘和定位信息。 `[运维补充]`\n")
    L.append("### 3.2 排查链路图 `[运维补充]`\n")
    chain = " → ".join(f"4-{chr(65+i)}" for i in range(len(main_steps))) if main_steps else "（手册无处理步骤）"
    L.append("```\n" + chain + (" → 消除即结束（任一步消除即结束）" if main_steps else "") + "\n```\n")
    L.append("### 3.3 记录上报位置\n")
    L.append("【网管】记录：告警网元/机盘/线路号、相关告警、本告警上报时间。 `[运维补充]`\n")
    # 4 核心流程
    L.append("---\n\n## 4. 核心排查流程\n")
    if not main_steps:
        L.append("手册未给出处理步骤，参考可能原因人工排查；仍未消除进入第 7 节升级兜底。\n")
    for i, (no, content, _seg) in enumerate(main_steps):
        sid = f"4-{chr(65 + i)}"
        nxt = f"步骤 4-{chr(65 + i + 1)}" if i + 1 < len(main_steps) else "第 7 节 升级兜底"
        if is_multiseg and content == _DISPATCH_TITLE:
            # 分流首步: 分支直接指向各段首 (照抄段标记原文, 无编造);
            # g 为 main_steps 枚举位次, sid = 4-{chr(65+g)} 与下方渲染规则一致
            brs = [f"{lbl} → 进入**步骤 4-{chr(65 + g)}**" for g, lbl in seg_first_gnos]
            crit = "本告警所属的处理步骤小节属于下列哪一段（见操作内容分段说明）"
            L.append(f"### 步骤 {sid}：按小节选择对应排障流程【网管】 `[结构入口·多分段]`\n")
            L.append("- **操作位置**：【网管】")
            L.append("- **操作内容**：")
            for _g, lbl in seg_first_gnos:
                L.append(f"  - 小节「{lbl}」对应的完整排障流程见下方步骤；按实际机盘/场景身份进入。")
            L.append(f"- **判断标准**：{crit}")
            L.append("- **分支**：")
            for b in brs:
                L.append(f"  - {b}。")
            L.append("")
            continue
        pos = "下站" if is_site(content) else "网管"
        risk = _risk_hit(content)
        title = step_title(no, content)
        hdr = f"### 步骤 {sid}：{title}【{pos}{'·高危' if risk else ''}】 `[手册 步骤{no}]`"
        L.append(hdr + "\n")
        L.append(f"- **操作位置**：【{pos}】{'（高危）' if risk else ''}")
        L.append("- **操作内容**：")
        L.append(f"  1. {content}")
        crit, brs = step_branches_xref(content, i, [(n, c) for n, c, *_ in main_steps],
                                       esc_nos, nxt, self_code=code)
        L.append(f"- **判断标准**：{crit}")
        if len(brs) <= 2:
            L.append(f"- **分支**：{'；'.join(brs)}。")
        else:
            L.append("- **分支**：")
            for b in brs:
                L.append(f"  - {b}。")
        L.append("")
    # 5/6/7/8
    L.append("---\n\n## 5. 旁路排查\n\n**不适用。** 手册未给出旁路排查场景。\n")
    L.append("---\n\n## 6. 告警消除验证\n")
    L.append("### 6.1 告警回检【网管】\n")
    L.append(f"- [ ] 【网管】{code} 告警已消除。 `[运维补充]`\n")
    L.append("### 6.2 恢复确认【网管】\n")
    L.append("- [ ] `[运维补充]` 持续观察 15~30 分钟，确认告警无复发、业务正常。\n")
    L.append("---\n\n## 7. 升级与兜底\n")
    L.append("### 7.1 升级条件\n")
    if esc_steps:
        cond = " ".join(c for _, c, *_ in esc_steps)
        L.append(f"上述步骤排查完毕后告警**仍存在** → {cond} `[手册原文]`\n")
    else:
        L.append("上述步骤排查完毕后告警**仍存在** → 联系**烽火通信售后维护工程师**。 `[运维补充]`\n")
    L.append("### 7.2 交付售后信息清单 `[运维补充]`\n")
    L.append(f"- 网元名/ID、机盘/槽位、线路号、{code} 告警上报与处理时间线、已执行步骤及结果\n")
    L.append("---\n\n## 8. 附录\n")
    L.append("### 8.1 相关告警速查表\n")
    rel = (subs.get("相关告警", "") or "").strip()
    if rel:
        L.append(f"| 告警 | 关系 |\n|------|------|\n| {rel[:80]} | 手册原文 |\n")
    else:
        L.append("| — | 手册未列伴随告警 |\n")
    L.append("### 8.2 引用文档\n")
    L.append(f"- **知识库笔记**：[[{code}]]（{chapter} / p{e['page']}，CiTRANS600告警性能知识库）")
    # 2026-08-28 CT 复核: W/E 方向合并码 (RING_FORCE_SW_W/E) 的实际页面名取
    # 首码 (ct_flow_gen 用 meta.alarms[0]), 8.2 引用须与之对齐, 否则 flow_pages
    # 白名单匹配落空 (向导「图」按钮无页可跳)。
    L.append(f"- **流程图页面**：`CT-{code.split('/')[0]}-主流程`（CiTRANS600告警性能知识库/05-流程图/CiTRANS600告警处理流程图集.drawio）\n")
    risks = [(f"4-{chr(65+i)}", c) for i, (n, c, *_rest) in enumerate(main_steps) if _risk_hit(c)]
    L.append("### 8.3 高危操作清单\n")
    if risks:
        for sid, c in risks:
            L.append(f"- {re.split(r'[。；]', c)[0][:40]}…（步骤 {sid}）")
    else:
        L.append("- 本告警处理无高危操作（手册原文未涉及更换/环回/拔插）。")
    L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default=None, help="只生成指定代码 (逗号分隔, 调试)")
    args = ap.parse_args()

    data = json.loads((_ROOT / "_kb_data_ct.json").read_text(encoding="utf-8"))
    # 2026-09-13 语义审计裁决: D05 手册 PDF 告警代码字体未提取, 「参照和进行告警
    # 处理」6 处告警名丢失 (raw 原文即缺)。按上下文强推断为光功率告警 (CT 库存在
    # IOP_HIGH/IOP_LOW)。补丁在生成器内固化 (中间数据 _kb_data_ct.json 不入库,
    # 换版重解析后补丁仍生效)。
    _IOP_NAME_PATCH = (("参照和进行告警处理", "参照 IOP_LOW 和 IOP_HIGH 进行告警处理"),
                       ("参照和的告警处理方法", "参照 IOP_LOW 和 IOP_HIGH 的告警处理方法"))
    _patched = 0
    for e in data["alarm_entries"]:
        st = (e.get("subsections") or {}).get("处理步骤", "")
        for a, b in _IOP_NAME_PATCH:
            if a in st:
                st = st.replace(a, b)
                _patched += 1
        e["subsections"]["处理步骤"] = st
    if _patched:
        print(f"数据补丁: 告警名丢失修复 {_patched} 条 (参照和→IOP_LOW/IOP_HIGH)")
    # 阶段F引用目标=CT本库告警名 (覆盖 fw_sop_gen 的 FW 默认名集)
    set_xref_enum_names({e["name"] for e in data["alarm_entries"]})
    # 2026-08-28 CT 复核: 「无需处理。」类短处理步骤 (PTP_TEST/VS_LCK) 原被
    # >10 长度过滤整告警跳过 → 向导无路由。改为仅跳过真正无处理步骤 (空) 的
    # 条目; 无需处理走 NOP 分支 (END_NOP 终态, 规则 10-7)。
    alarms = [e for e in data["alarm_entries"]
              if e["subsections"].get("处理步骤", "").strip()]
    if args.only:
        want = set(args.only.split(","))
        alarms = [e for e in alarms if e["name"] in want]
    if args.limit:
        alarms = alarms[:args.limit]

    _SOP_DIR.mkdir(parents=True, exist_ok=True)
    for old in _SOP_DIR.glob("SOP-*.md"):
        old.unlink()
    n = 0
    renamed = 0
    for e in alarms:
        md = gen_sop(e)
        base = safe_name(e["name"])
        if base.endswith("-CT"):
            renamed += 1
        out = _SOP_DIR / (base + ".md")
        out.write_text(norm_netop(md) + "\n", encoding="utf-8")
        n += 1
    skipped = len(data["alarm_entries"]) - n
    print(f"生成 SOP: {n} 份 → {_SOP_DIR}")
    print(f"三库撞码加 -CT 后缀: {renamed} 份")
    print(f"跳过 (手册无处理步骤): {max(skipped, 0)} 个")
    if _dangling_goto_count:
        print(f"⚠ 悬空跨段步骤引用 (已去箭头化, 不参与路由): {_dangling_goto_count} 处", file=sys.stderr)


if __name__ == "__main__":
    main()
