#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
r800_sop_gen.py — CiTRANS R800/R8000 告警 SOP 生成器 (阶段3)。

从 _kb_data_r800.json 按《CiTRANS R800 R8000 系列产品 告警与性能参考 中文 A02》处理步骤忠实转换
0-8 节 SOP。分支机制整体复用 fw_sop_gen 的审计成熟件 (GOTO_RE 家族 / 环回出口抑制 /
无需处理 END_NOP / 判断步净化); 生成骨架复制 ct_sop_gen (A02 与 D05 同 Arbortext 管线、
条目版式逐字同构, 勘察底账 docs/CiTRANSR800手册研究-适配评估.md), 本文件只做 R800 特有替换:

1. 数据源/输出目录/文档指涉换 R800;
2. 命名空间四库防护: 与 OTN/FW/CT 已有 SOP 同名时追加 -R800 后缀 (load_sop 目录回退链
   先命中先库, 无后缀会遮蔽前库同码 SOP);
3. 页眉残片正则换 R800/R8000 页眉。

红线: 步骤内容照抄原文; 结构性/运维推断内容一律标 [运维补充]; 不编造。

用法: python3 tools/r800_sop_gen.py [--limit N] [--only CODE,...]
输出: CiTRANSR800告警性能知识库/06-告警处理流程SOP/SOP-<代码>-<中文名|描述>.md
"""

import argparse
import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_R800_VAULT = _ROOT / "CiTRANSR800告警性能知识库"
_SOP_DIR = _R800_VAULT / "06-告警处理流程SOP"
_DOC_NAME = "《CiTRANS R800 R8000 系列产品 告警与性能参考 中文 A02》"

# 分支机制复用自 fw_sop_gen (2026-08 审计沉淀件, 勿在本文件重复实现)
from fw_sop_gen import (   # 分支机制核心件; extract/resolve 经 step_branches 间接复用
    step_branches, is_site, step_title, preprocess_steps_text,
    clean_code_dots, norm_netop, is_escalate_step,
    resolve_gotos, _judge_crit, _loop_clear_label,
)
from flowlib import high_risk_hit as _risk_hit

# A02 页眉/页脚噪音行 (build_kb 阶段已大部剥离, 此处兜底行内残片)
_HEADER_RE = re.compile(r"R800\s*/\s*R8000\s*系?列?\s*产?品?告警与性能参考")
_FIG_RE = re.compile(r"^图\s*\d+\s*[-–]\s*\d+$")
_SEG_RE = re.compile(r"^【(处理步骤[^】]*)】\s*$", re.M)


def r800_preprocess(text):
    """段级文本净化: 页眉残片行剔除 / 孤立图号行与其紧随短题注剔除 /
    CJK 字符间换行空格塌缩 (2026-08-28 随 CT 复核同款: 「仍 存在」类断行空格
    拆散极性词致分支误判)。忠实性: 只删排版残片与断行空格, 不动语义文字。"""
    text = re.sub(r"(?<=[\u4e00-\u9fff])[ \u00a0\u3000]+(?=[\u4e00-\u9fff])", "", text or "")
    # 按钮名丢失兜底 (2026-08-29 走查 VCLB/VPLB/VSLB_LOS 4-B): 手册 PDF 提取时
    # 丢按钮名留「单击 。」, 动作不可执行 —— 按防编造红线改功能性描述, 不造名
    text = re.sub(r"单击\s*。", "单击相应功能按钮", text)
    # 一句双义回检句式标点归一 (2026-08-29 走查修复, RS_LOF 步骤5 实锤): 「…排除
    # 上述故障后告警仍存在，➔N」的 goto 条件实为「排除故障后仍存在」, 但从句精炼
    # 按「如」前缀取到首个逗号, 把 goto 挂到消失侧 → 「消失→升级」语义倒置。
    # 仅重排标点成回检范式 (词句全保留): 「…排除上述故障。操作后，若告警仍存在，➔N」
    text = re.sub(r"((?:排除|清除|更换)[^。，；]{0,16})后告警仍存在，\s*➔\s*步骤\s*(\d+)",
                  r"\1。操作后，若告警仍存在，➔步骤\2", text)
    out = []
    i = 0
    lines = [l for l in (text or "").split("\n")
             if not _HEADER_RE.search(l)]
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        # PDF 子弹残片行首剥离 (4/u/¡ 项目符): 真编号行带 .、) 后缀不受影响
        s = re.sub(r"^[34](?=\s+[^\s\d.、)])", "", s)
        s = re.sub(r"^[u¡](?=\s*\S)", "", s)
        if _FIG_RE.match(s):
            # 吞掉图号行 + 紧随的一行短题注 (非空、无句读、≤24字)
            j = i + 1
            cap = lines[j].strip() if j < len(lines) else ""
            if cap and len(cap) <= 24 and not re.search(r"[。；;！？]", cap):
                i = j + 1
            else:
                i = j
            continue
        out.append(s)
        i += 1
    return "\n".join(out)


def _cjk_squeeze(text):
    """跨行断词塌缩: CJK 字符间空白消除。

    r800_preprocess 只塌缩「行内」CJK 空格; PDF 跨行断词 (原文「请更\\n换为…」)
    在步骤缓冲行 join 时才变成「更 换」空格, 此前从未收拢 —— 2026-08-29 LLM 差分
    发现全库 283 份 776 处 (若告 警仍存在/操 作后/步 骤5 族):
    ① 裸词「更换」被拆散致高危漏标 (FLEXE_LOGA 两步); ② 用户可见文本带断词;
    ③ goto 正则/关键词匹配全部受害。在步骤内容装配点统一收拢 (模板短语
    「第 7 节 升级兜底」/书名空格在生成模板侧, 不经过此处, 不受影响)。"""
    return re.sub(r"(?<=[\u4e00-\u9fff])[ \u00a0\u3000]+(?=[\u4e00-\u9fff])", "", text or "")


# 2026-09-03 P4 符号伪影: A02 项目符「¡ 是：」行并入时剥行首标记 (R800 6 文件)
_ITEM_NOISE_RE = re.compile(r"^(?:\d{1,2}|¡)\s+(?=[\u4e00-\u9fff（(])")


def _clean_item_line(s):
    # 纯标记行 (手册 bullet 「¡」独占一行) 整行丢弃, 拼接后曾成「。 ¡ 线路速率…」伪影
    if s.strip() in ("¡", "l", "•"):
        return ""
    return _ITEM_NOISE_RE.sub("", s)


def parse_steps_r800(text):
    """带守卫的步骤解析 (仿 fw parse_steps):
    - 顶层新步骤仅在「编号 == 上一顶层步骤号+1」时接纳, 其余数字开头行并入当前内容 ——
      防 A02 嵌套子枚举 1)/2)/3) 与失效跳转号把一步切碎;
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
                    steps.append((cur_no, " ".join(buf).strip()))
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
        steps.append((cur_no, " ".join(buf).strip()))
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


# ── R800 本地分支增强 (2026-08-28 逐告警复核修复, 不动 fw 共享件) ────────────
# 根因: fw _step_branches_core 的 by_tgt 同目标去重为降噪设计, 但 A02 手册大量
# 「是：处置…若仍存在➔N / 否：➔N」双条件同目标形态会被吞掉一侧 —— 否向无选项
# 可应答 (向导死答案, audit 有兜底不报死路, 全库 173 步命中); 是向同理 92 步。
_PAIR_RE = re.compile(r"(?<![未不])是[：:]\s*([^。；]{0,60}?)[，。]?\s*➔\s*步骤\s*(\d+)"
                      r"|否[：:]\s*([^。；]{0,60}?)[，。]?\s*➔\s*步骤\s*(\d+)")

# 「…无需处理，➔步骤N」内联续走句式 (SSM_SD 手册步骤2): 无需处理是**本步**的
# 处置说明 (该可能原因属上游侧变化, 本站无处置动作), 不是整告警的终态语义。
# fw NOP 模板按「无需处理类告警」误建 END_NOP 终态 → 向导在「正常场景」提前
# 终结, 步骤 3-5 永不可达 (2026-08-28 用户反馈)。CT 库同型同病 (SOP-SSM_SD)。
_NOP_INLINE_RE = re.compile(r"无需处理[，,][^。]{0,12}?➔\s*步骤\s*(\d+)")

# 场景条件双答句式 (CONTEXT_PACKET_LOS 步骤6): 「时钟状态为Acquiring或
# Holdover：网络时钟异常，需同步网络时钟。操作后，若告警仍存在，➔步骤7」——
# 多场景各自带处置动作、同目标续走。fw by_tgt 同目标去重只留一条通用「仍存在」
# 选项, 场景答案与各自动作全部不可见 (用户反馈 4-F 只剩截断残句)。
_SCENE_GOTO_RE = re.compile(
    r"([^。；：]{2,28})[：:](.{0,120}?)(?:操\s*作\s*后[，,]?)?若告警仍存在[，,]?➔\s*步骤\s*(\d+)")

# 跨告警引用路由化 (2026-08-28 SSM_SD 用户反馈): 「是/否：参照X(和Y)…处理…。
# 操作后若仍存在，➔步骤N」句型 (误码族 12+ 份 + SSM_SD/BRIDGE/VC_CSF/LP_RDI/
# VP_AIS/OOCR/RS_TIU/ETH_LOC/LP_SD 等), 以及无 是/否 标记的「若X，参照Y…处理」
# 导语式 (FLEXE 族 4-B/TU_LOP 4-B) —— fw 机制把「参照X处理」折叠成选项括注或
# 整体丢弃, 处置动作执行点丢失且未路由到 X 的 SOP (走查分析模式④「跨 SOP 引用
# 未路由化」)。改为: 引用侧选项 → 转入 [[X]] 处理 (引擎嵌套子向导, 目标 SOP 终态
# 回本步回检主告警, sop_wizard 2026-08-28 步骤级 to_sop 语义), 并按原文补
# 「处理后已消除→处理结束 / 仍存在→步骤N」回检分支; 对侧裸 是/否 选项改写为
# 判断答案词 (有/无、正常/不正常、存在/不存在上述告警)。
_XREF_HEAD_RE = re.compile(
    r"(?:(?P<side>是|否)[：:]\s*(?:如果?[^。；，]{0,24}?，)?|(?P<cnd>(?:若|如果)[^。；，]{1,24}?)[，,])?"
    r"(?P<ref>参照|参见|参考|按照?)")   # 2026-08-29: 前缀可选 + 增「参考」——
# 「参考BFD_DOWN步骤…若告警仍存在➔N」(LAG_DOWN/LAG_MEMBER_DOWN)、「参考VP层
# VP_LOC告警的处理步骤」(VC_RDI/VP_RDI 4-D 整步引用) 无 是/否/若 前缀, 此前漏路由
_XREF_VERB_RE = re.compile(r"[^。；]{0,28}?(?:处\s*理|排\s*除|清\s*除|解\s*决|确\s*认)")   # 换行残片容错; 确认/解决=LAG_DOWN「参考BFD_DOWN步骤进行确认并解决」型
_XREF_RECHECK_RE = re.compile(r"仍\s*存在[^\n]{0,8}?➔\s*步\s*骤\s*(\d+)")
_XREF_GOTO_RE = re.compile(r"➔\s*步\s*骤\s*(\d+)")
# 引用侧问句提取 (比 fw _JUDGE_QUESTION 宽 6 字并排除顿号, 「存在VP_LOC等影响
# 业务接收的告警」型长谓词不丢失)
_XREF_Q_RE = re.compile(r"是否([^。；，！、]{1,18}?)(?=[。；，！、]|$)")
_XREF_NAMES = None


def _xref_names():
    """R800 本库告警名集合 (引用目标必须是同手册告警, 防随机大写串误路由)。"""
    global _XREF_NAMES
    if _XREF_NAMES is None:
        data = json.loads((_ROOT / "_kb_data_r800.json").read_text(encoding="utf-8"))
        _XREF_NAMES = {e["name"] for e in data["alarm_entries"]}
    return _XREF_NAMES


def _scan_codes(text, start, names):
    """start 起逐个匹配已知告警名 (长名优先), 以 、/和 分隔; 返回 (codes, end)。
    只收真实告警名 (含 MS_误码越限类告警 类中文名), 不靠大写正则猜。
    2026-08-29: 容忍层前缀 (「VP层VP_LOC告警」/「VC层VC_LOC告警」, VC_RDI/VP_RDI
    手册写法), 首个码前可带 [高低上下]?[层|通道|路径]。"""
    codes, i = [], start
    by_len = sorted(names, key=len, reverse=True)
    while True:
        rest = text[i:]
        m0 = re.match(r"[高低上下]?(?:层|通道|路径)\s*", rest)
        base = i + (m0.end() if m0 else 0)
        rest2 = text[base:]
        cand = next((n for n in by_len if rest2.startswith(n)), None)
        if cand is None:
            break
        codes.append(cand)
        i = base + len(cand)
        sep = re.match(r"\s*[、和]\s*", text[i:])
        if not sep:
            break
        i += sep.end()
    return codes, i


def _neg_word(x):
    """判断答案词的否定侧: 有X→无X, 其余前缀「不」(已否定则原样)。"""
    if x.startswith("有"):
        return "无" + x[1:]
    if x.startswith(("不", "未", "无")):
        return x
    return "不" + x


def _xref_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code=""):
    """跨告警引用句型分支重写 (step_branches_r800 阶段 E), 返回新 brs。
    self_code: 本 SOP 告警码 —— 目标=自身时不路由 (自我转入无意义, 走查
    LLM 评审 PK_LOS「环回上报PK_LOS告警的面板口」描述句曾被误路由)。"""
    names = _xref_names()
    for m in _XREF_HEAD_RE.finditer(content):
        codes, cend = _scan_codes(content, m.end(), names)
        if not codes:
            continue
        if codes and set(codes) <= {self_code}:
            continue
        vm = _XREF_VERB_RE.match(content, cend)
        if vm is None:
            continue
        # 引用侧从句区域: 到下一 是/否： 标记 (对侧的 goto 不得串入)
        rest = content[vm.end():]
        stop = re.search(r"[是否][：:]", rest)
        region = rest[:stop.start()] if stop else rest
        to = None
        gm = _XREF_RECHECK_RE.search(region) or _XREF_GOTO_RE.search(region)
        if gm:
            res = resolve_gotos([("xref", int(gm.group(1)), None)],
                                i, main_steps, esc_nos)
            if res:
                _c, tgt, _s = res[0]
                to = ("第 7 节 升级兜底" if tgt == "ESC"
                      else (nxt if tgt == "NEXT" else f"步骤 {tgt}"))
        if to is None:
            to = nxt        # 原文未给续走去向 → 顺序推进 (手册步骤序列)
        # 判断步答案词: 优先问句谓词; 多码引用泛化「存在/无上述告警」;
        # 「若/如果X，参照…」无标记变体取否定侧词 (X 即条件)
        q = _XREF_Q_RE.search(content[:m.start()])
        x = re.sub(r"\s+", "", q.group(1)) if q else ""   # 折叠换行残片空白
        side = m.group("side")
        if len(codes) >= 2 and x.startswith(("存在", "有")):
            word, other = "存在上述告警", "无上述告警"
            if side == "是" or side is None:
                word_raw = x
            else:
                word_raw = _neg_word(x)
        elif side == "是":
            word, other = (x or "是"), (_neg_word(x) if x else "否")
            word_raw = x or "是"
        elif side == "否":
            word = _neg_word(x) if x else "否"
            word_raw = word
            other = x or "是"
        else:                   # 「若/如果X，参照…」或裸「参考X…」(2026-08-29 扩型)
            cn0 = m.group("cnd")
            if cn0:
                cn = re.sub(r"^(?:如果|若)", "", cn0)
                neg_c = bool(re.match(r"^[不未无]", cn))
                if x:
                    word, other = ((_neg_word(x), x) if neg_c else (x, _neg_word(x)))
                else:
                    word = cn or "该条件成立"
                    other = (word[1:] if neg_c else "不" + word)
            else:
                # 裸引用 (LAG_DOWN「参考BFD_DOWN步骤进行确认并解决…」/VP_RDI 4-D
                # 整步引用): 转入词点名引用目标, 不猜条件
                word = f"按{codes[0]}处理" if len(codes) == 1 else f"按{codes[0]}等处理"
                other = None
            word_raw = word
        # 转入词去重 (2026-08-29 走查 VS_RDI 4-B: 两条转入线同词「存在上述告警」,
        # 用户只能靠去向名区分) —— 已出现过的泛化词退化为点名码
        if word and any(l.startswith(word) for l in brs):
            word = (f"存在{codes[0]}等告警" if len(codes) >= 2
                    else f"存在{codes[0]}告警")
        tgts = "、".join(f"[[{c}]]" for c in codes)
        repl = [f"{word} → 转入 {tgts} 处理",
                "处理后本告警已消除 → 处理结束",
                f"处理后本告警仍存在 → 进入**{to}**"]
        # 折叠旧线的识别前缀: 泛化词 (存在上述告警) + 引用侧极性原始词
        # (TU_LOP「有光信号传输故障告警（清除…后仍存在）」型, 词来自问句未泛化)
        drop_px = {p for p in (word, word_raw) if p and len(p) >= 2}
        out, inserted = [], False
        for line in brs:
            lm = re.match(r"^(.*?)\s*→\s*(.+)$", line)
            cond = (lm.group(1) if lm else line).strip()
            if lm and (any(c in line for c in codes) or
                       any(cond.startswith(p) for p in drop_px)):
                # fw 折叠的引用侧旧线 (含目标代码, 或条件与转入词同前缀 ——
                # TU_LOP「有光信号传输故障告警（清除线路高阶告警后仍存在）」型)
                # 原位换成三线, 防同条件双选项
                if not inserted:
                    out.extend(repl)
                    inserted = True
                continue
            if cond.startswith("该侧告警消失"):
                continue              # 通用消失出口由显式「已消除」线取代 (防重复选项)
            if other is not None and lm and cond.strip("* ") in ("是", "否"):
                b = cond.strip("* ")
                w = word if (side == b or side is None and b == "是") else other
                line = f"{w} → {lm.group(2)}"   # 对侧裸 是/否 → 判断答案词
            out.append(line)
        if not inserted:
            out.extend(repl)
        brs = out
    return brs


# 清单式跨告警引用 (2026-08-29 LLM 差分, 48 告警 51 处): 「查询是否存在高级别
# 告警，如RLOS、RS_LOF、…等」「…清除RS_EXC、MS_EXC…」—— 无「参照/参见」引导词,
# _XREF_HEAD_RE 不认; 引用停留在操作内容文本, 未路由到目标 SOP (走查模式④清单型
# 残留)。识别: 已知告警名顿号链 + 链后 40 字内有 处理/消除/排除 动词 (纯「伴随
# 告警如X」列举无动词不入), 产出与 _XREF rewrite 同构的三线 (转入/已消除/仍存在)。
_XREF_ENUM_HEAD_RE = re.compile(r"(?:如|清除|包括|参见|上报|、|和|有|存在)\s*")


def _xref_enum_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code=""):
    """清单式跨告警引用路由化 (阶段 F, 在 _xref_rewrite 之后)。"""
    names = _xref_names()
    for m in _XREF_ENUM_HEAD_RE.finditer(content):
        codes, cend = _scan_codes(content, m.end(), names)
        if not codes:
            continue
        # 2026-08-29 走查修复: ① 码后紧跟「告警的」= 定语修饰 (「环回上报PK_LOS
        #   告警的面板口」是在描述环回对象, 不是要转入的告警); ② 目标=自身不路由
        if re.match(r"\s*告警的", content[cend:]):
            continue
        if codes and set(codes) <= {self_code}:
            continue
        # 已路由码集 = 全部转入行内的 [[X]] (多码转入一行含多个链, 只抓首个会漏,
        # 后续子链头将重复改写 —— AU_AIS 4-H 八码链曾重复出 3 组三线)
        used = set(re.findall(r"\[\[([^\]]+)\]\]",
                              "\n".join(l for l in brs if "转入" in l)))
        if any(c in used for c in codes):
            continue          # 已被 参照式 rewrite 路由过
        region_all = content[cend:]
        stop = re.search(r"[是否][：:]", region_all)
        region = region_all[:stop.start()] if stop else region_all[:160]
        # 动词窗取 region_all 前 60 字 (是：截断前): 处置动词常在「是：清除…」
        # 子句内 (AU_AIS 4-H), 只看截断前会整族漏路由
        if not re.search(r"处\s*理|消\s*除|排\s*除|清\s*除", region_all[:60]):
            continue          # 清单后无处置动词 = 纯列举, 不路由
        # 回检去向: 优先「仍存在➔N」(常在是侧子句内), 裸 goto 只认截断前 (防否侧串入)
        gm = _XREF_RECHECK_RE.search(region_all[:160]) or _XREF_GOTO_RE.search(region[:80])
        to = nxt
        if gm:
            res = resolve_gotos([("enum", int(gm.group(1)), None)], i, main_steps, esc_nos)
            if res:
                _c, tgt, _s = res[0]
                to = ("第 7 节 升级兜底" if tgt == "ESC"
                      else (nxt if tgt == "NEXT" else f"步骤 {tgt}"))
        q = _XREF_Q_RE.search(content[:m.start()])
        x = re.sub(r"\s+", "", q.group(1)) if q else ""
        word, other = (("存在上述告警", "无上述告警") if len(codes) >= 2
                       else (f"上报{codes[0]}", f"未上报{codes[0]}"))
        # 转入词去重 (同 _xref_rewrite; VS_RDI 型双转入线同词防呆)
        if any(l.startswith(word) for l in brs):
            word = (f"存在{codes[0]}等告警" if len(codes) >= 2
                    else f"存在{codes[0]}告警")
            other = (f"无{codes[0]}等告警" if len(codes) >= 2
                     else f"无{codes[0]}告警")
        tgts = "、".join(f"[[{c}]]" for c in codes)
        repl = [f"{word} → 转入 {tgts} 处理",
                "处理后本告警已消除 → 处理结束",
                f"处理后本告警仍存在 → 进入**{to}**"]
        px4 = x[:4] if len(x) >= 4 else x
        out = []
        for line in brs:
            lm = re.match(r"^(.*?)\s*→\s*(.+)$", line)
            cond = (lm.group(1) if lm else line).strip()
            if any(c in line for c in codes) or \
                    cond.startswith(("存在", "若消除", "消除", "该侧告警消失")) or \
                    (px4 and px4 in cond):
                continue      # fw 折叠的引用侧旧线/通用消失线, 由三线取代
            if lm and cond.strip("* ") in ("是", "否"):
                b = cond.strip("* ")
                line = f"{word if b == '是' else other} → {lm.group(2)}"  # 裸是/否 → 答案词
            out.append(line)
        brs = repl + out
    return brs


def _cond_head(s):
    return re.sub(r"\s+", "", s or "")[:8]


def step_branches_r800(content, i, main_steps, esc_nos, nxt, self_code=""):
    """fw step_branches 的 R800 增强包装:
    A. 答案覆盖补齐 — 重提 是：/否：➔步骤N 双条件, 任一侧在 fw 产出分支中
       无可应答选项时补一条「是/否（条件）→ 去向」;
    B. 条件 44 字硬截断回切 — fw _cond_from_marker 的 cond[:44] 断在词中间且
       截丢闭括号, 连带 sop_parser 括号感知拆不出「；」第二分支 (PPS_ALM 4-C
       丢 4-E / 1PPS_LOS 4-D 丢 END_OK 同根因), 改按句界回切并补配平括号;
    C. 环回步泛化判断标准 — 「环回/自环后按操作内容原文判定…」非完整谓词
       (规范 2.3), 优先用原文的是非问句;
    D. 「无需处理，➔步骤N」内联续走 (SSM_SD 步骤2) — 观察步双答同去向,
       不落 END_NOP 终态 (提前终结吞掉后续步骤)。"""
    # D. 「无需处理，➔步骤N」内联续走: 观察步双答同去向, 绕过 fw NOP 终态模板
    mn = _NOP_INLINE_RE.search(content)
    if mn:
        gotos = resolve_gotos([("无需处理", int(mn.group(1)), None)], i,
                              main_steps, esc_nos)
        if gotos:
            to = gotos[0][1]
            to_s = ("第 7 节 升级兜底" if to == "ESC"
                    else (nxt if to == "NEXT" else f"步骤 {to}"))
            crit = _judge_crit(content) or "该步观察结果是否成立"
            mq = re.search(r"是否(.{1,14})$", crit)
            pw = mq.group(1) if mq else "成立"
            return crit, [f"{pw}（无需处理）→ 进入**{to_s}**",
                          f"未{pw} → 进入**{to_s}**"]
    # D2. 级别分流 NOP (2026-08-29 走查: M_系列主备不同步「若为提示告警，无需处理。
    # 若为紧急告警，➔步骤2」被通用 NOP 模板归一, 纯查看步被配处置判词) ——
    # 忠实还原手册的级别判别两分支, 提示级=无需处理 (END_NOP), 紧急级=续走
    ml = re.search(r"若为([^，。；]{1,12})，?无需处理[。；]?\s*若为([^，。；]{1,12})，?➔\s*步骤\s*(\d+)",
                   content)
    if ml:
        gotos = resolve_gotos([("级别", int(ml.group(3)), None)], i,
                              main_steps, esc_nos)
        if gotos:
            _c, tgt, _s = gotos[0]
            to = nxt if tgt == "NEXT" else f"步骤 {tgt}"
            return ("告警级别属于提示级还是紧急级（手册按级别分流处理）",
                    [f"{ml.group(1)} → 无需处理",
                     f"{ml.group(2)} → 进入**{to}**"])
    # E2. 环回多场景分支展开 (2026-08-29 走查: HP_PLM 4-E 四对「是/否：故障位置。
    # 处置动作，若告警仍存在➔N」被同目标折叠成单一选项, 本端/客户侧场景不可达) ——
    # 每对忠实展开为「故障位置（处置动作后仍存在）→ 步骤N」, 消失侧保留环回消失出口
    _c = content.replace("¡", "。")
    scen = list(re.finditer(
        r"(?<![未不])(是|否)[：:]\s*([^。；，]{2,20}?)[。．]\s*([^。；]{1,40}?)[，,]?\s*若告警仍存在[，,]?\s*➔\s*步骤\s*(\d+)",
        _c))
    if len(scen) >= 3 and re.search(r"环回|自环", _c):
        lines, seen_heads = [], set()
        for sm_ in scen:
            res = resolve_gotos([("sc", int(sm_.group(4)), None)], i,
                                main_steps, esc_nos)
            if not res:
                continue
            _c2, tgt, _s = res[0]
            to_s = ("第 7 节 升级兜底" if tgt == "ESC"
                    else (nxt if tgt == "NEXT" else f"步骤 {tgt}"))
            head = sm_.group(2).strip()[:18]
            act = re.sub(r"\s+", "", sm_.group(3)).strip(" ，,")[:16]
            if not head or head in seen_heads:
                continue
            seen_heads.add(head)
            lines.append(f"{head}（{act}后仍存在） → 进入**{to_s}**"
                         if act else f"{head} → 进入**{to_s}**")
        if len(lines) >= 2:
            crit = _judge_crit(content) or "环回后告警是否消失（各故障场景的处置见操作内容原文）"
            return crit, lines + [_loop_clear_label(content)]
    crit, brs = step_branches(content, i, main_steps, esc_nos, nxt)

    # B. 44 字截断回切 (优先从原文延到最近句读补全截丢的尾巴; 无处延则句界回切)
    fixed = []
    csrc = re.sub(r"\s+", "", content)
    for line in brs:
        m = re.match(r"^(.*?)\s*→\s*(.+)$", line)
        if not m:
            fixed.append(line)
            continue
        cond, to = m.group(1), m.group(2)
        # 模板残尾清理 (SD 4-B「…设置合理。 。 是」型: 极性标记折叠残留)
        _cond2 = re.sub(r"[。；;，,]\s*[。；;，,]\s*[是否]?\s*$", "", cond).strip()
        if _cond2 != cond:
            cond = _cond2
            line = f"{cond} → {to}"
        if len(cond) >= 40 and not re.search(r"[。；，）)]$", cond):
            cn = re.sub(r"\s+", "", cond)
            pos = csrc.find(cn)
            if pos >= 0:
                # 尾巴在原文 +12 字内有句读 → 补全 (BRIDGE「…VP_LOC处理|告警」型)
                m2 = re.compile(r"[。；，]").search(csrc, pos + len(cn))
                if m2 and m2.start() - (pos + len(cn)) <= 12:
                    cond = csrc[pos:m2.start()]
            if not re.search(r"[。；，）)]$", cond):
                cut = re.split(r"[。；，]", cond)
                cond2 = cut[0].strip()
                for seg in cut[1:]:
                    if len(cond2) + 1 + len(seg) <= 42:
                        cond2 += "，" + seg
                    else:
                        break
                open_n, close_n = cond2.count("（"), cond2.count("）")
                if open_n > close_n:
                    cond2 += "）" * (open_n - close_n)
                cond = cond2
            line = f"{cond} → {to}"
        fixed.append(line)
    # 回切可能把两条不同长度的原文条件裁成同文 (VPNFRR 4-C「清除…RLOS…」
    # 双胞胎行) → 整行去重
    brs = list(dict.fromkeys(fixed))

    # A. 答案覆盖补齐
    extra = []
    for pm in _PAIR_RE.finditer(content.replace("¡", "。")):
        if pm.group(2) is not None:            # 是：…➔步骤N
            side, clause, tgt_no = "是", pm.group(1) or "", int(pm.group(2))
        else:                                  # 否：…➔步骤N
            side, clause, tgt_no = "否", pm.group(3) or "", int(pm.group(4))
        gotos = resolve_gotos([(clause or side, tgt_no, None)], i, main_steps, esc_nos)
        if not gotos:
            continue
        _c, tgt, _s = gotos[0]
        head = _cond_head(clause)
        to = ("第 7 节 升级兜底" if tgt == "ESC"
              else (nxt if tgt == "NEXT" else f"步骤 {tgt}"))
        covered = False
        for line in brs + extra:
            lm = re.match(r"^(.*?)\s*→\s*(.+)$", line)
            lc = _cond_head(lm.group(1)) if lm else ""
            lt = (lm.group(2) if lm else "")
            if line.startswith(side) or lc.startswith(side) or \
                    (head and head in lc):
                covered = True
                break
            # 环回步引擎兜底选项按极性语义覆盖对应侧
            if "环回后告警消失" in line and side == "是":
                covered = True
                break
            if "环回后告警仍存在" in line and side == "否":
                covered = True
                break
            # 通用否定兜底 (未消除/仍存在→同目标) 可服务否向答案
            if side == "否" and line.startswith(("未消除", "仍存在", "告警仍存在")) \
                    and to.replace(" ", "") in lt.replace(" ", ""):
                covered = True
                break
        if covered:
            continue
        # 列表引导语碎片不作判词 (2026-08-29 走查 LINK_LOS 4-F「需考虑以下情况
        # （1) 光模块类型…后仍存在）」), 裸 side 已有承载时不补
        if clause and (re.search(r"需考虑|以下情况|\d[)）]", clause) or len(clause) > 20):
            continue
        label = f"{side}（{clause.strip(' ，,：:')}）" if clause else side
        extra.append(f"{label} → 进入**{to}**")

    # A2. 场景条件双答 (「时钟状态为X：…➔N」型): 场景答案与处置动作入选项。
    # 过滤: PDF 弹头符(¡/4/u)剥除; 纯是/否由 A 段处理; 条件头含动作/观察词
    # (修改|查看|…) 的是误捕获的动作句 (MS_AIS 4-E「…光口接收光功率…观察…」
    # 曾成半句垃圾选项), 不入。
    for sm in _SCENE_GOTO_RE.finditer(content.replace("¡", "。")):
        cond_head = re.sub(r"^[¡4u\s]+", "", sm.group(1).strip())
        act = sm.group(2).strip()
        tgt_no = int(sm.group(3))
        if len(cond_head) < 4 or re.fullmatch(r"[是否]", cond_head) or \
                re.search(r"修改|观察|查看|注意|检查|更换|清除|如图|见图|如下图"
                          r"|需考虑|以下情况|\d[)）]", cond_head):
            continue
        gotos = resolve_gotos([(cond_head, tgt_no, None)], i, main_steps, esc_nos)
        if not gotos:
            continue
        _c2, tgt2, _s2 = gotos[0]
        to2 = ("第 7 节 升级兜底" if tgt2 == "ESC"
               else (nxt if tgt2 == "NEXT" else f"步骤 {tgt2}"))
        head_n = re.sub(r"\s+", "", cond_head)
        if any(head_n and head_n in re.sub(r"\s+", "", line)
               for line in brs + extra):
            continue
        act_brief = re.split(r"[。，]", act)[0].strip()[:16]
        label = f"{cond_head}（{act_brief}后仍存在）" if act_brief else cond_head
        extra.append(f"{label} → 进入**{to2}**")
    brs = brs + extra

    # C. 环回步泛化判断标准 → 原文是非问句
    if crit.startswith("环回/自环后按操作内容原文判定"):
        mq = re.search(r"(环回|自环|回环)[^。；]{0,30}?是否([^。；，]{1,14})", content)
        if mq:
            crit = f"{mq.group(0)}（是/否两向的后续处置见操作内容原文）"
        else:
            mq2 = re.search(r"是否([^。；，]{1,14})", content)
            crit = (f"环回后{mq2.group(0)}（是/否两向的后续处置见操作内容原文）"
                    if mq2 else crit)

    # E. 跨告警引用路由化 (见 _XREF_RE 注释; 在 A/A2/B/C 之后, 折叠旧线原位置换)
    brs = _xref_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code)
    # F. 清单式引用路由化 (2026-08-29 LLM 差分; 「如X、Y等告警…处理」无参照引导词型)
    brs = _xref_enum_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code)
    # G. 同名分支收敛 (2026-08-29 走查 SD 4-D: 两条「上报CRC_ERR」一转入一直达
    # 升级, 误选直达线会跳过 CRC_ERR 处理) —— 同条件保信息量大 (转入/续查) 侧,
    # 丢弃同条件直达升级兜底的重复线
    kept, _conds = [], set()
    for line in brs:
        lm = re.match(r"^(.*?)\s*→\s*(.+)$", line)
        if lm:
            c = lm.group(1).strip()
            if c in _conds and re.search(r"升级兜底\s*\*?\*?\s*$", lm.group(2).strip()):
                continue
            _conds.add(c)
        kept.append(line)
    brs = kept
    # 上限 8→10: 清单式三线 (转入/已消除/仍存在) 叠加在既有判断步分支上时
    # 8 会截掉真实去向线 (AU_AIS 4-H 八告警引用型实测 9 线)
    return crit, brs[:10]


def is_escalate_step_r800(content):
    """升级步判定加首子句守卫: SWR 手册步骤2「检查…伴随告警。是：…待维护人员
    完成…清除倒换。否：➔步骤3」含「维护人员」被 fw is_escalate_step 整步折叠
    进 7.1, 主流程丢一步 (2026-08-28 复核)。真正的升级步 (「汇总信息，联系
    售后」) 首子句本身就是升级语义; 首子句是检查/处置动作的不得折叠。"""
    if not is_escalate_step(content):
        return False
    first = re.split(r"[。；]", content)[0]
    return is_escalate_step(first)

def parse_steps_multiseg(raw):
    """A02 多分段解析主入口: 全局重编号 + 段内 goto 号重映射。
    返回 [(global_no, content, seg_label_or_None)]。

    多分段 = 手册按机盘身份并列的多套完整流程, 段间互不引用 → 直连后第二段起
    全是无入边孤岛 (违反 G0 可达性本意)。解法对齐规则6-6「wrapper 给每层一个
    goto 选项」范式 (承 ct_sop_gen 2026-08-27 两轮走查修复):
      - 注入 1 号分流首步 (_DISPATCH_TITLE), 分支文案照抄各段标记原文;
      - 各段顺延编号, 段内 ➔步骤N 在新坐标系下重映射 (段外悬空目标去箭头化,
        防 resolve_gotos 在全局坐标系误配路由);
      - dispatch 步本身不含手册 goto, gen_sop 阶段为它直接写出各段分支行
        (段首 sid 必须按 main_steps 过滤升级步后的实际位次推导)。
    分两趟: 先收集 remap 与占位符, 再统一回填, 保证前向跳转也能解析。"""
    segments = []                              # [(seg_label_or_None, [(local_no, content)])]
    for _name, seg_text in split_segments(r800_preprocess(raw)):
        seg_steps = parse_steps_r800(preprocess_steps_text(seg_text))
        if seg_steps:
            segments.append((_name, seg_steps))

    if len(segments) <= 1:
        all_steps = []
        remap = {}
        # 正确解包 (潜伏 bug: 旧写法 `for lno, c in ssteps` 迭代 (段名, 步骤表)
        # 二元组, 单一命名段条目会把段名当步骤解 → 崩溃/乱解; 现网数据恰无此
        # 形态才未爆, 2026-08-28 复核修)
        for si, (_lbl, ssteps) in enumerate(segments):
            lbl = _lbl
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
    在全局坐标系下把悬空段号误配到同号的他段步骤 (ct_sop_gen 评审 P1-3 同款)。"""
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
    """SOP 文件名; 四库同名遮蔽防护: OTN→FW→CT→R800 回退链中任何前库占用同名即加 -R800。"""
    n = re.sub(r'[\\/:*?"<>|]', "_", f"SOP-{code}")[:80]
    for lib in ("OTN告警性能知识库", "FonsWeaver告警性能知识库", "CiTRANS600告警性能知识库"):
        if (_ROOT / lib / "06-告警处理流程SOP" / (n + ".md")).exists():
            return n + "-R800"
    return n


def cn_title(e):
    cn = (e.get("中文全称") or "").strip()
    if cn:
        return cn
    # 从含义首句提取短语级中文 (照抄原文片段, ≤14字), 提不出则留空
    m = re.match(r"([^。；\n]{2,14}?告警|[^。；\n]{2,14}?事件|[^。；\n]{2,14}?性能)",
                 e.get("subsections", {}).get("含义", ""))
    if m:
        return m.group(1)
    # 2026-08-28 兜底: 含义首子句直接作名 (SSM_SD「SSM等级劣化。」类无「告警」
    # 后缀族, 此前 75 条落「（手册未给中文名）」)。条件从句/超长句不作名。
    first = re.split(r"[。；\n]", (e.get("subsections", {}).get("含义", "") or "").strip())[0]
    first = re.sub(r"^[u4\s]+", "", first.strip()).strip()
    if 2 <= len(first) <= 16 and not re.match(r"^(当|若|如果|一旦|此时|在|正常|无)", first) \
            and not re.search(r"[：:，]$", first):
        return first
    return ""


# ── 含义小节泄漏步骤回收 (2026-08-28 用户反馈 CONTEXT_PACKET_LOS) ────────────
# A02 个别条目 PDF 跨页排版把处理步骤尾部切进「含义」小节 (CONTEXT_PACKET_LOS:
# 处理步骤止于步骤6 且含悬空 ➔步骤7, 步骤7/8 在含义里)。此处按「悬空 goto +
# 含义中紧接续编号」窄条件把编号块拼回处理步骤尾部, 并从 1.1 含义显示中剔除
# (SOP 对手册的忠实高于对 build_kb 误切分的忠实); 文字全部照抄不改写。
_LEAK_ACT_RE = re.compile(r"(环回|更换|拔插|查看|检查|联系|汇总|单击|进入网管|提升|修改)")


def _recover_leaked_steps(subs):
    """返回 (处理步骤原文+回收块, 含义原文-回收块)。无条件命中时原样返回。"""
    steps_raw = subs.get("处理步骤", "") or ""
    mean = subs.get("含义", "") or ""
    if not steps_raw or not mean:
        return steps_raw, mean
    nums = [int(m.group(1)) for m in re.finditer(r"^(\d+)[.、]\s*\S", steps_raw, re.M)]
    if not nums:
        return steps_raw, mean
    maxn = max(nums)
    dangling = {int(g) for g in re.findall(r"➔\s*步骤\s*(\d+)", steps_raw)
                if int(g) > maxn}
    if not dangling:
        return steps_raw, mean
    m0 = re.search(rf"^{maxn + 1}[.、]\s*\S", mean, re.M)
    if not m0:
        return steps_raw, mean
    block = mean[m0.start():].rstrip()
    if not _LEAK_ACT_RE.search(block):
        return steps_raw, mean
    # 显示侧含义: 步骤块之前的参考表残片 (Acquired/Holdover 状态说明等, 与
    # 步骤同页排版被一起切进含义) 一并剔除 —— 含义保留到「产生该告警/事件」句止
    mean_disp = mean[:m0.start()].rstrip()
    mm = re.search(r"产生该(?:告警|事件|性能)[。.!]", mean_disp)
    if mm:
        mean_disp = mean_disp[:mm.end()].rstrip()
    return steps_raw.rstrip() + "\n" + block, mean_disp


def gen_sop(e):
    code = e["name"]
    cn = _cjk_squeeze(cn_title(e))
    subs = e["subsections"]
    # 含义小节泄漏的尾部步骤先回收 (CONTEXT_PACKET_LOS 步骤7/8), 1.1 显示剔除
    raw_steps, mean_txt = _recover_leaked_steps(subs)
    segs = split_segments(r800_preprocess(raw_steps)) if _SEG_RE.search(raw_steps or "") else []
    is_multiseg = len([1 for _n, t in segs if t.strip()]) > 1
    steps = parse_steps_multiseg(raw_steps) if _SEG_RE.search(raw_steps or "") else \
        [(n, c, None) for n, c in
         parse_steps_r800(preprocess_steps_text(r800_preprocess(raw_steps)))]
    if not steps:
        raw = " ".join(preprocess_steps_text(r800_preprocess(raw_steps)).split())
        if raw:
            steps = [(1, raw, None)]
    # 跨行断词塌缩 (2026-08-29 LLM 差分): 所有来源路径的步骤内容在此统一收拢
    steps = [(n, _cjk_squeeze(c), lbl) for n, c, lbl in steps]
    esc_steps = [s for s in steps if is_escalate_step_r800(s[1])]
    main_steps = [s for s in steps if not is_escalate_step_r800(s[1])]
    esc_nos = {n for n, *_ in esc_steps}
    sev = e.get("severity") or "未标"
    # 多分段: 各段首 sid 按 main_steps 实际枚举位次推导 (sid = 4-{chr(65+i)})。
    # 承 ct_sop_gen 2026-08-27 修复: 升级步被剔出 main_steps 后段首会错一位。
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
    L.append(f"源文档章节: 4.{e['number']}(源 PDF p{e['page']})")
    L.append(f"告警级别: {sev}")
    L.append("适用产品: 烽火 CiTRANS R800/R8000 系列")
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
    L.append(_cjk_squeeze(clean_code_dots((mean_txt or "（手册未提供）").strip())) + "\n")
    bg = (subs.get("背景信息", "") or "").strip()
    if bg:
        L.append("\n### 1.2 背景信息\n")
        L.append(_cjk_squeeze(clean_code_dots(bg)) + "\n")
    L.append(f"\n> 源：手册 4.{e['number']}\n")
    L.append("### 1.3 对系统的影响\n")
    L.append(_cjk_squeeze(clean_code_dots(subs.get("对系统的影响", "手册未描述。").strip())) + "\n")
    L.append(f"\n### 1.4 告警级别\n\n{sev}" +
             ("（手册属性表原印值）" if sev == "通信中断" else "") + "\n")
    if attr:
        L.append(f"**告警类型/级别表（手册原文）：** {attr}\n")
    L.append("### 1.5 可能原因\n")
    reasons = [r.strip() for r in re.split(r"\n", subs.get("可能原因", "")) if r.strip()]
    reasons = [re.sub(r"^u\s*", "", r) for r in reasons]
    reasons = [re.sub(r"^[34](?=\s+[^\s\d.、)])", "", r) for r in reasons]
    reasons = [_cjk_squeeze(clean_code_dots(r)) for r in reasons if r and r != "u"]
    # 图号行 + 紧随短题注行剔除 (AU_AIS「图4-1 / AU_AIS透传示意图」混入原因表)
    cleaned, skip_next_caption = [], False
    for r in reasons:
        if re.match(r"^图\s*\d+\s*[-–—]\s*\d+$", r.strip()):
            skip_next_caption = True
            continue
        if skip_next_caption and len(r.strip()) <= 24 and \
                not re.search(r"[。；;！？，]", r):
            skip_next_caption = False
            continue
        skip_next_caption = False
        cleaned.append(r)
    reasons = cleaned
    if reasons:
        L.append("| # | 原因（手册原文） |")
        L.append("|---|------|")
        for i, r in enumerate(reasons, 1):
            L.append(f"| {i} | {r} |")
    else:
        L.append("手册未列举可能原因。")
    L.append(f"\n> 源：手册 4.{e['number']} 可能原因\n")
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
        crit, brs = step_branches_r800(content, i, [(n, c) for n, c, *_ in main_steps],
                                       esc_nos, nxt, self_code=code)
        # 2026-09-13 审计裁决 (语义审计 R800「若操作后」孤词残片, VP_AIS 4-B):
        # 「若操作后，本端X告警仍存在，➔N」被截成裸条件「若操作后」的残片线,
        # 语义已被同组「处理后本告警仍存在」线覆盖 (同去向) → 后置过滤去残片
        brs = [b for b in brs
               if not (re.match(r"^[* ]*(若|如果)?操作后[，,。]?\s*→", b)
                       and any(l.startswith("处理后本告警仍存在") for l in brs))]
        # A02 个别步骤无显式续步条件 (无 ➔步骤N/是 否分支, 如 OSPF_NBR_STATE_CHANGE
        # 4-C/4-D、RX/TX_FLOW_TH 4-D): step_branches 只产出终态分支, 引擎在有真分支时
        # 不再默认推进 → 下一步成向导黑洞 (G0 抓到)。补结构推进分支 —— 编号步骤顺序
        # 推进是手册结构语义, 非内容编造。多分段的段末步除外: 段间是并列流程,
        # 段末「仍存在→升级」外无顺序语义, 补推进会跨段漏接 (支路盘段末→线路盘段首)。
        nxt_step = main_steps[i + 1] if i + 1 < len(main_steps) else None
        seg_end = is_multiseg and _seg is not None and nxt_step is not None \
            and nxt_step[2] != _seg
        if nxt_step is not None and not seg_end and not any("步骤 4-" in b for b in brs):
            brs.append(f"本步处置完成且未出现上述升级情形 → 进入**步骤 4-{chr(65 + i + 1)}** `[结构推进]`")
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
    L.append(f"- **知识库笔记**：[[{code.replace('/', '_')}]]（4.{e['number']} / p{e['page']}，CiTRANSR800告警性能知识库）")
    # 流程图页名对齐 r800_flow_gen 实际产出 (取首码; 斜杠页名 drawio 不合法且
    # 解析器拒绝 → meta.flow_pages 空, Web/mermaid 页面定位降级)
    page_code = code.split("/")[0]
    L.append(f"- **流程图页面**：`R800-{page_code}-主流程`（CiTRANSR800告警性能知识库/05-流程图/CiTRANSR800告警处理流程图集.drawio）\n")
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

    data = json.loads((_ROOT / "_kb_data_r800.json").read_text(encoding="utf-8"))
    alarms = [e for e in data["alarm_entries"]
              if len(e["subsections"].get("处理步骤", "")) > 10]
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
        if base.endswith("-R800"):
            renamed += 1
        out = _SOP_DIR / (base + ".md")
        out.write_text(norm_netop(md) + "\n", encoding="utf-8")
        n += 1
    skipped = len(data["alarm_entries"]) - n
    print(f"生成 SOP: {n} 份 → {_SOP_DIR}")
    print(f"三库撞码加 -R800 后缀: {renamed} 份")
    print(f"跳过 (手册无处理步骤): {max(skipped, 0)} 个")
    if _dangling_goto_count:
        print(f"⚠ 悬空跨段步骤引用 (已去箭头化, 不参与路由): {_dangling_goto_count} 处", file=sys.stderr)


if __name__ == "__main__":
    main()
