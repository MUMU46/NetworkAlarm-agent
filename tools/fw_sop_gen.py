#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fw_sop_gen.py — FonsWeaver 告警 SOP 生成器 (任务2)。

从 _kb_data_fw.json (三手册并集) 按手册处理步骤忠实转换 0-8 节 SOP 模板。
红线: 步骤内容照抄原文 (含 780B「➔步骤N」条件句原样保留在操作内容);
结构性/运维推断内容一律标 [运维补充]; 无流程图 (标注待补充)。

用法: python3 tools/fw_sop_gen.py [--limit N] [--only CODE,...]
输出: FonsWeaver告警性能知识库/06-告警处理流程SOP/SOP-<代码>-<中文名>.md
"""

import argparse
import json
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_FW_VAULT = _ROOT / "FonsWeaver告警性能知识库"
_SOP_DIR = _FW_VAULT / "06-告警处理流程SOP"

# 高危词表单一来源: 统一引用 flowlib (2026-08-21 三处词表合一,
# 原本地 10 词与 flowlib 规则表/sop_audit 互有缺失, 同一句操作判定结果相左);
# _risk_hit 含引用剥离(引号/书名号内命令名、可插拔形容词), 与审计侧同源
from flowlib import high_risk_hit as _risk_hit

ESCALATE_KW = ("售后", "维护工程师", "升级")
# 软件升级类「升级」是网管操作不是升级兜底 (SOFTWARE_UPGRADE_UNCONFIRMED
# 「执行软件包升级确认操作」), 命中判定前剥离 (2026-08-28 CT 复核);
# 匹配前先塌缩空白 —— PDF 断行「软件 升级」(M_*DIF 族 4-A) 不剥离会误报升级步
_SW_UPGRADE_RE = re.compile(r"[软固]件包?升级|版本升级|升级确认|升级操作|升级包")


def _escalate_kw_hit(text):
    t = re.sub(r"\s+", "", text or "")
    return any(k in _SW_UPGRADE_RE.sub("", t) for k in ESCALATE_KW)
FIELD_KW = ("网管", "OTNM2000", "查询", "查看", "核对", "确认", "检查", "设置", "修改", "单击")
SITE_KW = ("下站", "现场", "到对端", "拔插", "插拔", "拔出", "重新插入", "插好", "更换", "机盘备件",
           "环回", "自环", "尾纤", "光纤连接器", "清洁", "光功率计",
           # 2026-08-28 FW 复样批次 08: 裸「替换」移除 (「替换法」是逻辑排查法非现场动作,
           # LP_TIM 4-C/LP_UNEQ 4-B 纯网管操作曾被误标下站; 机盘备件替换等物理场景由更换/机盘备件覆盖);
           # 补 重新连接/重接 (MIS_CON 4-B 「重新进行光纤连接」现场物理动作)
           "重新连接", "重接")

# 2026-08-16 审计修复: 「无需处理」类步骤建 END_NOP 出口; 环回/自环诊断步骤不再
# 把「已消除」直接映射为处理结束 (环回下告警消失只证明本端自洽, 需按原文继续定位)。
NOP_RE = re.compile(r"无需处理|无需\s*处理|等待恢复")
# 正常/预期场景词: 原文问「是否为正常需求」但未写「无需处理」字样的步骤, 正常侧
# 无处置也无回检 (告警按预期持续), 建 END_NOP 出口防误导向升级
# (2026-08-21 挂账清理: MANUAL_CONTROL 4-B / FORCE_SWITCH 4-B 同型)
NOP_SCENE_RE = re.compile(r"是否为正常需求|正常需求|计划内|测试期间|预期设置")
# 环回诊断触发词: 排除域词「环回口/环回地址/环回接口/环回帧」(loopback 接口/
# 地址是配置对象不是环回测试, PREFIX_CONFLICT 4-B 曾被误套环回诊断模板,
# 2026-08-29 走查确认; 「环回法/环回后/尾纤环回」仍命中)
LOOP_RE = re.compile(r"环回(?![口地接帧])|自环(?!口)")
# 条件极性标记 (用于判定 ➔步骤N 去向覆盖了哪一侧; 否定词优先)
POL_MARKERS = (("否：", "neg"), ("否:", "neg"), ("未消失", "neg"), ("未消除", "neg"),
               ("仍存在", "neg"), ("不正常", "neg"), ("不存在", "neg"),
               ("是：", "pos"), ("是:", "pos"), ("消失", "pos"), ("消除", "pos"),
               ("正常", "pos"), ("存在：", "pos"))
GOTO_RE = re.compile(r"➔\s*步\s*骤\s*(\d+)")


def norm_netop(text):
    """网管名统一: OTNM2000 → 网管 (先连写后单名, 防 '网管网管')。"""
    return text.replace("OTNM2000网管", "网管").replace("OTNM2000", "网管")


def clean_code_dots(text):
    """变体告警名点号归一: 「IOP_LOW.」尾点与「产生.MS_EXC.的」前后包裹点
    (三手册并集的 780B 变体残留, 手册增强清单 B; 代码表归一未覆盖正文/含义引用)。
    注: 代码前导不用 \\b — 中文字符也属 \\w, 「产生AIS.」无词边界。"""
    text = re.sub(r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9_]{2,})\.(?=[^A-Za-z0-9_.]|$)", r"\1", text)
    text = re.sub(r"(?<=[\u4e00-\u9fff])\.(?=[A-Z][A-Z0-9_]{2,})", "", text)
    return text


def _cjk_squeeze(text):
    """跨行断词塌缩: CJK 字符间空白消除 (2026-08-29 移植自 r800_sop_gen, R800 LLM 差分沉淀)。

    preprocess_steps_text 只净化行内排版残片; PDF 跨行断词 (原文「请更\\n换为…」) 在
    步骤缓冲行 join 时才变成「更 换」空格, 此前从未收拢 —— FW 全库 779 处/191 文件
    (若告 警仍存在/操 作后/更换 转发异常 族): ① 裸词「更换」被拆散致高危漏标;
    ② 用户可见文本带断词; ③ goto 正则/关键词匹配全部受害。在步骤内容装配点统一
    收拢 (模板短语「步骤 4-X」/「第 7 节」/书名空格在生成模板侧, 不经过此处)。"""
    return re.sub(r"(?<=[\u4e00-\u9fff])[ \u00a0\u3000]+(?=[\u4e00-\u9fff])", "", text or "")


# 手册页眉/页脚残留 (挂账清单 B 类): 处理步骤与可能原因中混入的页眉整行
_HEADER_RE = re.compile(r"FonsWeaver\s*[\dA-Z/ ]{0,20}告警与性能参考|自动交换光网络节点设备告警与性能参考")


def _strip_headers(text):
    """按行剔除页眉残留 (含义/对系统的影响等整段文本用)。"""
    return "\n".join(l for l in (text or "").split("\n") if not _HEADER_RE.search(l))


def preprocess_steps_text(text):
    """忠实净化: (a) 菜单路径箭头 “...”→“...” 转全角＞(防止被当分支目标);
    (b) 裸手册条目交叉引用行 '3-121' → '（参见手册条目 3.121）'(点号格式不匹配步骤 id);
    (c) PDF 项目符『4』乱码残片: 行中「。 4 是：」与行首「4 是：/4 否：」的孤立 4 去除;
    (d) 变体告警名点号 → clean_code_dots;
    (e) 手册页眉残留行 (如「FonsWeaver 780C / D/E 自动交换光网络节点设备告警与性能参考」)
        整行删除 (挂账清单 B 类: 操作文本混入页眉残片)。"""
    lines = []
    for ln in (text or "").split("\n"):
        s = ln.strip()
        if re.fullmatch(r"\d{1,2}-\d{1,3}", s):
            continue  # 780B PDF 页脚页码行(3-70 等): 改写成「参见手册条目」属伪引用, 直接删除 (2026-08-28 FW 复核, 71 份清零)
        ln = re.sub(r'(["”」])→(["“「])', r"\1＞\2", ln)
        ln = re.sub(r"([。；，])\s*4\s+(?=[是否告警仍：:不这该光电源查检])", r"\1", ln)
        ln = re.sub(r"^(\s*)4\s+(?=[是否告警仍：:不这该光电源查检])", r"\1", ln)
        # (c2) 空宾语句读残迹「类型：。」(FW LOS 2「判断告警机盘的类型：。」)
        ln = re.sub(r"：\s*。", "：", ln)
        # (c3) 双目标 goto 规范化「➔步骤4或5」→「➔步骤4或➔步骤5」(MS_SD/MS_SES_LIMIT
        #     手册写法; 此前只抓首个数字, 第二个残留原文经重编号后成「步骤5或5」无义编号)
        ln = re.sub(r"(➔\s*步\s*骤\s*\d+)\s*或\s*(\d+)", r"\1或➔步骤\2", ln)
        ln = clean_code_dots(ln)
        if _HEADER_RE.search(ln) and re.fullmatch(r"[^。；;]{0,40}(FonsWeaver\s*[\dA-Z/ ]{0,20})?(自动交换光网络节点设备)?告警与性能参考[^。；;]{0,10}", ln.strip()):
            continue  # (e) 手册页眉残留行整行删除 (仅当整行即页眉, 防误删含正文的长行)
        # (f) 行内页眉残片剔除 (2026-08-22 P2): PDF 提取把页眉拼进正文行中部
        #     (如「…更换支路 盘。设备告警与性能参考。若告警仍存在…」), 整行删除会丢正文;
        #     残片形态: 「FonsWeaver 780C/D/E…告警与性能参考」及其尾段「设备告警与性能参考」
        ln = re.sub(r"FonsWeaver\s*[\dA-Z/ ]{0,24}(自动交换光网络节点设备)?告警与性能参考\s*", "", ln)
        ln = re.sub(r"(自动交换光网络节点设备)?告警与性能参考\s*", "", ln) if "告警与性能参考" in ln and "FonsWeaver" not in ln else ln
        ln = re.sub(r"\s{2,}", " ", ln).strip()
        lines.append(ln)
    out = "\n".join(lines)
    # (g) D05 原印空顿号吃码恢复 (2026-08-30 FC-2): 「是：参照、、处理告警」——手册
    #     编辑工件, 参照清单被印成连续顿号。按同节前文的告警枚举清单回填
    #     (如「是否存在VC_LOC、VC_MMG、VC_UNM等…告警。是：参照、、处理」→
    #     「参照VC_LOC、VC_MMG、VC_UNM处理」), 找不到枚举则保持原样 (忠实优先)。
    def _refill(m):
        head = out[max(0, m.start() - 300):m.start()]
        # 枚举=告警码形态 (ASCII 码段, 防吞中文散文), 且末次枚举须紧邻参照处 (≤80 字)
        lists = [(mm.group(1), mm.start())
                 for mm in re.finditer(r"([A-Za-z0-9_/]{2,}(?:、[A-Za-z0-9_/]{2,}){1,})", head)]
        if not lists:
            return m.group(0)
        enum, pos = lists[-1]
        if len(head) - pos > 80:
            return m.group(0)
        return "参照" + enum
    out = re.sub(r"参照[、、\s]{2,}(?=处理|进行)", _refill, out)
    return out


# 2026-09-03 P4 符号伪影: FW 手册子项裸编号「4 如…」/项目符「¡ 是：」行并入时
# 剥行首标记 (FW 20+7 文件), 残留曾致报告动作行出现孤立编号「4 如告警消失」
_ITEM_NOISE_RE = re.compile(r"^(?:\d{1,2}|¡)\s+(?=[\u4e00-\u9fff（(])")


def _clean_item_line(s):
    # 纯标记行 (手册 bullet 「¡」独占一行) 整行丢弃, 拼接后曾成「。 ¡ 线路速率…」伪影
    if s.strip() in ("¡", "l", "•"):
        return ""
    return _ITEM_NOISE_RE.sub("", s)


def parse_steps(text):
    """处理步骤文本 → [(no, content)]。编号行 '1. xxx' / '1) xxx'。
    连续编号守卫 (2026-08-28 移植 CT): 仅「编号 == 上一顶层步骤号+1」才接纳新步骤,
    其余数字开头行 (环回子枚举 1)/2)/3)、手册自指/重开编号) 并入当前步骤内容 ——
    否则多段重号会 clobber 段内 goto 重映射, 步骤链断裂 (AU_LOP 线路盘段实测)。"""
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
            buf.append(s)          # 非连续编号: 并入当前步骤 (忠实保留)
            continue
        elif cur_no is not None and s:
            _cl = _clean_item_line(s)
            if _cl:
                buf.append(_cl)
    if cur_no is not None:
        steps.append((cur_no, " ".join(buf).strip()))
    return [(n, c) for n, c in steps if c]


# ── 多段处理步骤 (2026-08-28 FW 复核: 移植 CT D05 方案) ──────────────────────
# build_kb subhead_variant 归一后, 「处理步骤（个别光口…）/处理步骤-支路盘告警」等
# 变体小节头合并进同一 subsection, 各段编号从 1 重开 (MS_SD 族 2 段、AU_AIS 支路/
# 线路盘段)。段间互不引用, 直连必成孤岛 (CT G0 实测) → 分流首步 + 全局重编号 +
# 段内 ➔步骤N 重映射 (跨段悬空去箭头化保溯源, 防全局坐标系误配)。
_SEG_RE = re.compile(r"^【(处理步骤[^】]*)】\s*$", re.M)
_DISPATCH_TITLE = "按【处理步骤】小节分段选择对应的排障流程"
_LEAD_NOP_RE = re.compile(r"无需处理|自动消除|正常.{0,12}消除")


def _split_segments(raw):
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


def _lead_nop_step(raw):
    """首个编号行之前的导语句 (CARD_SWITCH「无需处理，待倒换动作完成后，告警将
    自动消除」曾被 parse_steps 静默丢弃 → 终态语义降级)。仅含 正常/无需处理 语义
    时收编为 0 号伪步骤 (NOP 分支模板接手), 否则维持丢弃 (排版残片)。"""
    m = re.search(r"^\s*((?:[^【\n][^\n]{6,140}?))(?=\n\s*\d+[.、)])", raw or "", re.M)
    if not m:
        return None
    lead = re.sub(r"\s{2,}", " ", m.group(1)).strip(" ：:，,")
    if lead and _LEAD_NOP_RE.search(lead):
        return (0, lead, None)
    return None


def parse_steps_multiseg(raw):
    """【处理步骤-X】多段 → [(no, content, seg_label)]。
    多段: 1 号=分流首步, 各段顺延全局重编号; 单段/无标记: 行为与旧 parse 等价。"""
    segments = []
    for _name, seg_text in _split_segments(raw or ""):
        seg_steps = parse_steps(preprocess_steps_text(seg_text))
        if seg_steps:
            segments.append((_name, seg_steps))
    lead = _lead_nop_step(raw or "")
    if not segments:
        return [lead] if lead else []
    if len(segments) == 1:
        out = [(n, c, segments[0][0]) for n, c in segments[0][1]]
        return ([lead] if lead else []) + out
    steps_out = ([[1, _DISPATCH_TITLE, None]] if not lead else
                 [[1, lead[1], None], [2, _DISPATCH_TITLE, None]])
    remap, gno = {}, len(steps_out) + 1
    for gi, (lbl, ssteps) in enumerate(segments):
        for lno, c in ssteps:
            remap[(gi, lno)] = gno
            steps_out.append([gno, re.sub(r"➔\s*步\s*骤\s*(\d+)",
                                          lambda m, _si=gi: f"⟦G{_si}:{m.group(1)}⟧", c), lbl])
            gno += 1

    def _rew(m):
        tgt = remap.get((int(m.group(1)), int(m.group(2))))
        return f"➔步骤{tgt}" if tgt else f"（原文➔步骤{m.group(2)}）"

    return [(g, re.sub(r"⟦G(\d+):(\d+)⟧", _rew, c), lbl) for g, c, lbl in steps_out]


# 双场景单步拆分 (2026-08-28 FW 复核): FCS_ERR 族「若A…更换X；若B…更换Y」与
# COMFAIL「引导句 + 单块/多块机盘上报两向子弹」被并作单步时, 场景适用模板只认
# 首个若子句, 「非场景→第 7 节」吞掉另一场景的处置动作 (向导不可执行)。
_SCENE_SPLIT_MIN_ACT = re.compile(
    r"更换|替换|拔插|插拔|重新插入|插好|清洁|调整|复位|修改|设置|下发|下载|环回|自环|熔接")
_SCENE_BULLET_RE = re.compile(
    r"(?:[-•]|(?<=[\s。；])4)\s*"
    r"((?:单块|多块|多条|仅|只有|所有|部分|个别|各|当|若)[^：。]{2,26}："
    r".+?)(?=(?:\s(?:[-•]|4)\s*(?:单块|多块|多条|仅|只有|所有|部分|个别|各|当|若)[^：。]{2,26}：)|$)",
    re.S)


def split_scene_steps(steps3):
    """双场景步骤拆分。返回 (新 steps3, 拆分组 [[idx,...], ...])。
    仅当步骤无 ➔ goto 箭头且场景子句均含处置动词时拆, 防误伤。"""
    out, groups = [], []
    for st in steps3:
        no, content, lbl = st
        parts = None
        if "➔" not in content:
            # 形态A: 「若A…；若B…」分号子句全为场景+动作 (FCS_ERR 族)
            clauses = [c.strip(" ；;，,") for c in re.split(r"[；;]", content) if c.strip()]
            scene_a = [c for c in clauses
                       if re.match(r"^(当|若)", c) and _SCENE_SPLIT_MIN_ACT.search(c)]
            if len(clauses) >= 2 and len(scene_a) == len(clauses) and len(scene_a) >= 2:
                parts = scene_a
        if parts is None and "➔" not in content:
            # 形态B: 引导句 + 「- X：动作」子弹 (COMFAIL)
            bullets = _SCENE_BULLET_RE.findall(content)
            intro = _SCENE_BULLET_RE.split(content)[0].strip(" ：:，,")
            if len(bullets) >= 2 and len(intro) >= 8:
                parts = [f"若{b.strip(' 。')}" for b in bullets]
                out.append((no, intro, lbl))          # 引导句独立成步 (定位/分判断)
        if parts and len(parts) >= 2:
            idxs = []
            for p in parts:
                p = p.strip(" ；;。") + "。"
                if not re.match(r"^(当|若)", p):
                    p = "若" + p                       # 让条件适用模板接手「非场景」出口
                idxs.append(len(out))
                out.append((no, p, lbl))
            groups.append(idxs)
        elif parts is None:
            out.append(st)
    return out, groups

def _clauses(content):
    """按句拆分 (PDF bullet ¡ 作句读); 网管与现场动作同句时再按逗号细拆, 供按句判定位置。"""
    t = content.replace("¡", "。")
    parts = re.split(r"[。；;！]", t)
    out = []
    for q in parts:
        if any(k in q for k in ("网管", "OTNM2000")) and any(k in q for k in SITE_KW):
            out += re.split(r"[，,]", q)
        else:
            out.append(q)
    return [c.strip() for c in out if c.strip()]


def is_site(content):
    """按句判定: 存在不含网管词的现场操作句 → 【下站】(修「进入网管查看…重新拔插」被网管一票否决)。"""
    for c in _clauses(content):
        if any(k in c for k in SITE_KW) and not any(k in c for k in ("网管", "OTNM2000")):
            return True
    return False


_NEG_MASK = (("未消除", "‹N1›"), ("未消失", "‹N2›"), ("仍存在", "‹N3›"),
             ("不正常", "‹N4›"), ("不存在", "‹N5›"))
# 掩码后再查极性; ‹N› 掩码只用于清洗文本, 不做极性来源
# (「若告警仍存在，➔」的「仍存在」是 goto 句自身条件从句, 或属前一句, 判极性会张冠李戴)
POL_MARKERS_M = (("否：", "neg"), ("否:", "neg"),
                 ("是：", "pos"), ("是:", "pos"), ("消失", "pos"), ("消除", "pos"),
                 ("正常", "pos"), ("存在：", "pos"))
_POL_WORDS = ("是", "否", "消除", "消失", "存在", "正常")


def _mask_neg(t):
    for a, b in _NEG_MASK:
        t = t.replace(a, b)
    return t


def _unmask(t):
    for a, b in _NEG_MASK:
        t = t.replace(b, a)
    return t


def _side_before(text, pos):
    """掩码文本中 pos 之前最近的极性标记 → (位置, side, 关键词) 或 None。
    与 goto 同句的标记 (如「若告警仍存在，➔」内被掩码的 ‹N3›) 是条件从句本身,
    跳过, 只认句读边界之前的极性标记。
    2026-08-29 例外: 紧贴 goto 的「是：/否：」是 goto 自带的应答标记 (中间无其他
    文本), 属合法极性来源且最高优先 —— 此前被同句跳过规则排除, 回退成问句谓语
    「是否正常」的「正常」当标记, _cond_from_marker 又把标记词从原句删掉, 产出
    「检查线路是否。 是」残句选项 (E1_CASMFL 4-C / E1_RMFAI / LASER_TCT 等
    三库 ~40 处, 浏览器走查 LLM 评审 W1 族)。"""
    best = None
    for kw, side in POL_MARKERS_M:
        j = text.rfind(kw, 0, pos)
        if j < 0:
            continue
        if kw in ("是：", "是:", "否：", "否:"):
            between = text[j:pos]
            if between.strip() == kw:
                return (j, side, kw)   # goto 自带应答标记, 直接命中
            # 非紧贴的 是：/否： 应答标记仍优先于裸极性词 (有句读边界即合法极性源)
            if not re.search(r"[。；;！]", between):
                continue
            if best is None:
                best = (j, side, kw)
            continue
        # 问句谓词守卫 (2026-08-29 FW/CT 走查 J1 残句族): 「查看告警是否消除」的
        # 「消除」是疑问宾语非断言 —— 被偷作标记后 .replace(kw) 从原句删词, 产出
        # 「等待5～10分钟，查看告警是否。若告警仍存在」残句 (CRC_ERR/E1_CRC/
        # EFM_LOS 两库同型)。前文紧邻「是否」的极性词跳过。
        if text[max(0, j - 2):j] == "是否":
            continue
        # 动词短语守卫 (2026-08-29 第二轮): 「排查…并消除环路」(CPU_USE_PER_OVER)
        # /「该告警会自动消除」(PTP_CLOCK_STATUS_SWITCH) 的「消除」是动作谓语成分
        # 非极性断言 —— 被偷作标记删词后产出「并环路」「会自动。」残句。
        if text[max(0, j - 1):j] in ("并", "或", "自动"):
            continue
        between = text[j:pos]
        if not re.search(r"[。；;！]", between):
            continue  # 标记与 goto 同句 (条件从句内的「仍存在」等), 非极性来源
        if best is None or (best[2] not in ("是：", "是:", "否：", "否:") and j > best[0]):
            best = (j, side, kw)
    return best


def _clean_cond(s):
    s = re.sub(r"^[0-9\s\u00a0\u3000:：、\-–—*．.]+", "", s or "")
    # 子步标号残片「) 」/「）」前导 (HP_EXC 4-E「3)」拆分残留, 2026-08-29 走查)
    s = re.sub(r"^[\s)）]+", "", s)
    s = re.sub(r"^[\s\u00a0\u3000]+", "", s)
    # 环回观察句引导: 条件取「告警是否消失：」之后 (MS_RDI/MS_SD 4-E 判词曾取整段
    # 环回注意事项+观察句, 2026-08-29 第二轮 J1 截片族)
    mq = re.search(r"告警是否消失[：:]", s)
    if mq:
        s = s[mq.end():]
    s = re.sub(r"^如(?:果)?", "", s)
    # 叠词残片「仍（仍上报）」(HP_TIM: 原文「仍然上报」被折叠处理后的残迹)
    s = re.sub(r"仍（(仍[^）]{0,6})）", r"\1", s)
    s = re.sub(r"^[查观]看?\s*(本)?告警是否(消除|消失)[：:]?\s*", "", s)
    # 是/否标记剥离后的句读残尾: 「…是否。 是」「…正常。 否」 (2026-08-28 CT 复核)
    s = re.sub(r"[。.]\s*[是否]$", "", s)
    return _unmask(s).strip(" ，,：:").strip()


_JUDGE_QUESTION = re.compile(r"是否([^。；，！]{1,12}?)(?=[。；，！]|$)")
# 是/否子句尾回检从句: 「动作。若告警仍存在」/「动作。操作后，若告警仍存在」
# 2026-08-29 放宽句读前缀为可选 —— PDF 常丢「调整业务时隙操作后」中的句号,
# 此前不匹配整段落入 [:44] 截断, 产出「在"SDH/MSTP电路"选项卡中，右键单击业务
# 条目」类动作中段截片判词 (LP_PLM/LP_SLM/LP_UNEQ 4-B 同型)
_RECHECK_TAIL = re.compile(r"(?:[。；]\s*)?(?:操作后，)?若告警(?:仍存在|未消除|未消失)[，。]*$")
# 裸回检短语 (无任何区分信息, 是/否两侧常雷同 → 需前置标记精炼区分)
_BARE_RECHECK_RE = re.compile(
    r"(?:操作后[，,]?)?(?:若|如果)?(?:本)?告警(?:仍存在|仍然存在|未消除|未消失)[，。]?|仍存在|未消除|未消失")


def _cond_from_marker(t, mk, goto_pos):
    """条件文本 = 标记句整句(含前置动作, 到 goto 前)。2026-08-21 保留动作句:
    是/否子句各带 goto 时, 动作是区分两个同条件 goto 的唯一依据。
    2026-08-21(2) 判断步净化: 「检查…是否X。是：动作。若告警仍存在，➔N」型
    (OTRX_ABSENT 4-B / LASER_CCT 4-C 同型) → 条件=判断结果词(可拔插/不可拔插)
    + 动作回检括注, 替代动作句整句作选项 (对齐 OTN 判断步选项风格)。"""
    j, side, kw = mk
    base = max(t.rfind("。", 0, j), t.rfind("；", 0, j), t.rfind("；", 0, j),
               t.rfind("！", 0, j), t.rfind(";", 0, j))
    seg = t[base + 1:goto_pos]
    cond = _clean_cond(seg.replace(kw, "", 1))
    if not cond:
        return cond
    if kw in ("是：", "是:", "否：", "否:"):
        mq = _JUDGE_QUESTION.search(t[:j])
        if mq and _RECHECK_TAIL.search(cond):
            x = mq.group(1)
            # 判词校验: 只认短 CJK 谓词 (正确/正常/消除…); 列表引导语/嵌套碎片
            # 不作判词 (LINK_LOS 4-F「需考虑以下情况：1)…」型, 2026-08-29 走查)
            if not re.fullmatch(r"[\u4e00-\u9fff]{1,6}", x or ""):
                x = ""
            word = x if side == "pos" else ("不" + x if not x.startswith("不") else x)
            act = _RECHECK_TAIL.sub("", cond).strip(" ，,：：")
            if act and act != x:
                # 组装超长时截动作段而非整串 (2026-08-28 CT 复核: [:44] 整串截断
                # 砍掉收尾「存在）」, 选项悬挂「…后仍」; 预算给动作段, 保住闭合
                # 括号与回检词); 2026-08-29 超预算先按句界取首句动作
                budget = 44 - len(word) - 6
                if len(act) > budget:
                    first = re.split(r"[。；]", act)[0].strip(" ，,")
                    act = (first if first and len(first) <= budget
                           else act[:max(budget - 1, 6)] + "…")
                cond = f"{word}（{act}后仍存在）"
            else:
                cond = word
            return cond[:44]
    if not any(w in cond for w in _POL_WORDS):
        cond = ("是：" if side == "pos" else "否：") + cond
    return cond[:44]


NEG_OWN = re.compile(r"否[：:]|未消除|未消失|仍存在|仍上报|不正常|不存在|无新增|未恢复|无光|过低|过弱|发送失效|无输出|无发送|无接收|收无光")
POS_OWN = re.compile(r"(?<![未不无])消失|(?<![未不无])消除|正常")


def _own_side(clause):
    """goto 所在从句自身的极性: 否定词优先, 再肯定词 (「无新增误码」=否定侧)。"""
    if NEG_OWN.search(clause):
        return "neg"
    if POS_OWN.search(clause):
        return "pos"
    return None


def extract_gotos(content):
    """原文条件跳转 → [(cond, 手册步骤号|'NEXT', side)]。
    极性判定: ①goto 所在从句自身含 否：/仍存在/无新增/消失 等 → 直接定极性(最忠实);
    ②从句无信号 → 回退跨句极性标记 (需句读边界, 防标记句被误配)。"""
    t = _mask_neg(content.replace("¡", "。"))
    out, seen = [], set()
    gots = list(GOTO_RE.finditer(t))
    multi = len(gots) > 1
    prev_end = 0   # 子句回溯不越过上一 goto 句尾 (2026-08-28 FW 复核):
    for m in gots:  # 「是：…➔步骤5。 否：➔步骤5」第二 goto 曾吞进前一 goto 整句, 否侧条件变残缺长串被折叠 (MS_RDI 4-D / LINK_LOS 4-F 同型)
        base = max(t.rfind("。", prev_end, m.start()), t.rfind("；", prev_end, m.start()),
                   t.rfind("；", prev_end, m.start()), t.rfind("！", prev_end, m.start()),
                   t.rfind(";", prev_end, m.start()))
        clause = t[base + 1:m.start()]
        prev_end = m.end()
        own = _own_side(_unmask(clause))
        cond = ""
        # own 为否定类且本步骤有多个 goto、句读边界前有是/否极性标记时, 回退用前置标记
        # (带动作子句)区分: 「是:拔插光模块。仍存在→步N / 否:拔插机盘。仍存在→步M」两个 goto
        # 条件雷同且无法区分 (LASER_CCT 4-C / OTRX_ABSENT 4-B 同型)。
        # 单 goto 时 own 自足, 不回退 —— 否则标题句的「正常/消除」会覆盖本子句的「无光/过低」
        # (2026-08-21: RLOS 4-D/4-E「若无光功率…」被错配成标题句极性 pos、cond 取标题+页眉)
        mk_before = _side_before(t, m.start()) if (own == "neg" and multi) else None
        if own:
            side = own
            seg = re.split(r"[。；;！]", clause)[-1]
            cond = _clean_cond(seg)
            # 条件段精炼 (2026-08-21): 「若无光功率或光功率过低，说明…故障，」→ 取「若无光功率或光功率过低」
            # 条件主干 (到首个逗号), 防把「说明…」等描述混入选项条件
            m2 = re.match(r"^(?:若|如|当|如果)[^，。；;！]{2,40}", cond)
            if m2:
                cond = m2.group(0)
            # 前置标记精炼 (2026-08-28 CT 复核收窄): 仅当自身条件空/泛化/裸回检
            # 短语/与已收 goto 雷同 (LASER_CCT 双「操作后，若告警仍存在」需标记
            # 区分) 时才用标记句重写; 唯一描述性条件 (PTP_PASSIVE_OFFSET_OVERFLOW
            # 4-C「不正常」) 此前被跨 goto 的「正常：」标记重写成「若各站均正常，
            # ➔步骤5；…不正常」, 选项标签携带未解析箭头串线
            dup = any(c2 == cond for c2, _, _ in out)
            if mk_before and (not cond or cond == "继续" or dup  # 裸是/否仅在与已收条件重复(dup)时才用标记改写消歧; 否则作直接应答选项 (MS_RDI 4-D 否侧曾被标记句碎片覆盖后折叠丢失)
                              or _BARE_RECHECK_RE.fullmatch(cond)
                              or re.search(r"右键单击|选项卡|快捷菜单|菜单栏|选择“", cond)):
                # 2026-08-29: 动作截片 (UI 操作句被取作条件) 也允许标记改写 ——
                # 放宽后的 _RECHECK_TAIL + 首句截断会产出「不X（首句动作后仍存在）」
                # 完整形态 (LP_PLM/LP_SLM/LP_UNEQ 4-B 同型)
                _mc = _cond_from_marker(t, mk_before, m.start())
                # 长度守卫 (2026-08-28 FW 复样): 标记句跨过上一 goto 句尾时产出残缺长串
                # (LINK_LOS 4-F 「检查两端的光模块是否。需考虑…」), 超长时保留裸是/否作直接应答选项
                cond = _mc if (_mc and len(_mc) <= 40) else cond
        else:
            mk = mk_before or _side_before(t, m.start())
            # 2026-08-28 极性修复: 前置标记回退只用于条件精炼 (区分雷同 goto,
            # LASER_CCT 4-C 型), 不覆盖 goto 条件从句自身的极性 ——
            # 「是:清除…。若告警仍存在➔N」的 goto 自含「仍存在」属继续排查侧
            # (neg), 回退成 pos 后「消失→处理结束」出口不再补, 判断菱形只剩
            # 单分支 (RCONTEXT_ACCESS_FAIL 4-B 同型)
            side = own if own else (mk[1] if mk else own)
            _mc = _cond_from_marker(t, mk, m.start()) if mk else ""
            cond = _mc if (_mc and len(_mc) <= 40) else ""
        if not cond:
            if side:
                j = clause or t[:m.start()]
                if re.search(r"消失|消除", j):
                    # 无处置动作的查看步不声称「处置后」 (2026-08-29 走查 M_系列)
                    if re.search(r"拔插|更换|清洁|调整|还原|排除|复位|设置|修改", content):
                        cond = "处置后仍存在" if side == "neg" else "处置后消除"
                    else:
                        cond = "未消除" if side == "neg" else "已消除"
                else:
                    # 子句截断优先 (裸是/否丢失处置链语义, RS_TIM 4-E 曾变裸「是→第7节」)
                    seg2 = _clean_cond(re.split(r"[。；;！]", _unmask(clause))[-1]) if clause else ""
                    if len(seg2) > 30:
                        # 2026-08-29 走查: 含「仍然上报」时截到该短语并保留原词
                        # (旧特例截 28 字再加「（仍上报）」产出「…一致后，（仍上报）」悬空括注)
                        if "仍然上报" in seg2:
                            cut = seg2.find("仍然上报")
                            cond = seg2[:cut] + "仍然上报" if cut >= 8 else seg2
                        else:
                            cond = seg2[:30]
                    else:
                        cond = seg2 or ("是" if side == "pos" else "否")
            else:
                # 2026-08-22 S1 (TF 4-C 分发链丢边): 无极性标记的 goto 退化「继续」后,
                # 下游 keep-first 规则会把第二条分发边整个丢弃 (TF 步骤3「部分接口→步骤7」)。
                # 多 goto 时改用子句描述性条件, 使分发型步骤两条边都保留;
                # 单 goto 维持「继续」(零涟漪, 不改既有分支文案)。
                if multi:
                    seg = re.split(r"[。；;！]", clause)[-1] if clause else ""
                    cond = _clean_cond(seg) or "继续"
                    # 去 PDF 噪声前缀: 「（参见手册条目 3.181）」括注与残留的行首「4 」项目符
                    cond = re.sub(r"^（参见手册条目[^）]*）\s*", "", cond)
                    cond = re.sub(r"^[34](?=\s*[告光检更插进查否是没])", "", cond).strip()
                else:
                    # 2026-08-22 P2: 无条件句的顺序推进不再用占位「继续」(不可读、无判据),
                    # 改为中性执行确认 —— 不声称任何观察结果, 不编造判断条件 (防编造红线)
                    cond = "已按操作内容执行"
        key = (cond, int(m.group(1)))
        if key not in seen:
            seen.add(key)
            out.append((cond, int(m.group(1)), side))
    for m in re.finditer(r"([^。；;！]{2,44}?)[，,]?\s*转\s*下\s*一\s*步", t):
        seg = m.group(1)
        mk = _side_before(seg + "。", len(seg))
        if mk:
            cond = _clean_cond(seg)
            if cond and (cond, "NEXT") not in seen:
                seen.add((cond, "NEXT"))
                out.append((cond, "NEXT", mk[1]))
    return out


def resolve_gotos(gotos, cur_i, main_steps, esc_nos):
    """手册步骤号 → 4-X sid / 'ESC' / 'NEXT'。当前步骤之后唯一出现才映射 (子列表重编号防歧义);
    仅早于当前步骤的目标视为不可靠, 丢弃。"""
    idx_by_no = {}
    for j, st_ in enumerate(main_steps):
        idx_by_no.setdefault(st_[0], []).append(j)
    res = []
    for cond, tgt, side in gotos:
        if tgt == "NEXT":
            res.append((cond, "NEXT", side))
            continue
        if tgt in esc_nos:
            res.append((cond, "ESC", side))
            continue
        cands = [j for j in idx_by_no.get(tgt, []) if j > cur_i]
        if len(cands) == 1:
            res.append((cond, f"4-{chr(65 + cands[0])}", side))
    return res


def step_branches(content, i, main_steps, esc_nos, nxt):
    """步骤分支保真: 无需处理→END_NOP; 原文 ➔步骤N 条件跳转→真实去向;
    环回类未覆盖侧降级为「处置后回检」action 分支; 「当/若…上报」条件适用步骤
    补「非该场景→跳过」出口。返回 (判断标准, [分支句])。"""
    crit, brs = _step_branches_core(content, i, main_steps, esc_nos, nxt)
    # 条件适用步骤补「非该场景→跳过」出口 (AGENTS 规则 10-4; 否则其他场景被强制
    # 执行该步骤, 含高危)。三型头部:
    #   当/若…上报/产生/出现 (原有);
    #   当…时， (2026-08-29 FW/CT 走查 L3: 「当告警网元为CiTRANS 680时」「（可选）
    #     当告警机盘为S1O4盘时」「当端口实际流量＞端口的带宽时」 — CFG_MISMATCH/
    #     CONTEXT_FAIL/RX_FLOW_TH/CONTEXT_PACKET_LOS 等, 此前无出口);
    #   在…(的)应用中 (RS_BBE_LIMIT 4-I「在长距离传输的应用中」)。
    m = re.match(r"^(当|若)(.{2,26}?)(上报|产生|出现)", content)
    if m:
        skip = f"非「{m.group(2)}{m.group(3)}」场景 → 进入**{nxt}**"
        brs = [skip] + brs
    else:
        # （可选）前缀剥离 (CONTEXT_FAIL 4-B「（可选）当告警机盘为S1O4盘时」)
        head_txt = re.sub(r"^（可选）\s*", "", content)
        m2 = re.match(r"^当(.{2,26}?)时[，,]", head_txt)
        if m2:
            brs = [f"非「{m2.group(1)}」场景 → 进入**{nxt}**"] + brs
        else:
            m3 = re.match(r"^在(.{2,20}?)的?应用中", head_txt)
            if m3:
                brs = [f"非「{m3.group(1)}」应用场景 → 进入**{nxt}**"] + brs
    brs = _fix_disposal_exit(brs)
    return crit, brs[:7]


# 处置侧缺出口族重写 (2026-08-30, FW/CT 走查第三轮候选):
# 「cond：动作，…若告警仍存在 → 进入**步骤 N**」型分支把处置动作折进条件标签成
# 裸 goto (LTI 4-B「不在位：重新设置网管线路时钟配置…」型) —— 处置无执行点。
# 重写为动作回检链: 「cond → 【网管】动作，重新配置后回检（仍存在 → 步骤 N）」,
# 解析后成 action+fallback (选中先执行处置, 回检仍存在才续走指定步骤)。
_DISPOSAL_EXIT_RE = re.compile(
    r"^([^：:→\n]{1,14})：(.+?)，[^→]*?若告警仍存在\s*→\s*进入\*\*步骤\s*([^*]+)\*\*。?$")
_DISPOSAL_VERB_RE = re.compile(r"重新设置|重新配置|设置|修改|更换|清洁|取消")


def _fix_disposal_exit(brs):
    out = []
    for br in brs:
        m = _DISPOSAL_EXIT_RE.match(br)
        if m and _DISPOSAL_VERB_RE.search(m.group(2)):
            out.append(f"{m.group(1)} → 【网管】{m.group(2)}，重新配置后回检"
                       f"（仍存在 → 步骤 {m.group(3)}）")
        else:
            out.append(br)
    return out


# ── 清单式跨 SOP 引用路由化 (阶段 F, 2026-08-29 移植自 r800_sop_gen) ──────────
# 「查询是否存在高级别告警，如RLOS、RS_LOF、…等」「…清除RS_EXC、MS_EXC…」—— 引用
# 停留在操作内容文本, 未路由到目标 SOP (走查模式④清单型残留)。识别: 已知告警名顿号链
# + 链后处置动词, 产出三线 (转入[[X]]处理 / 处理后已消除→结束 / 仍存在→续查),
# 引擎嵌套子向导承接 (sop_wizard 步骤级 to_sop 语义, 目标 SOP 终态回本步回检主告警)。
_XREF_ENUM_HEAD_RE = re.compile(r"(?:如|清除|包括|参见|上报|处理|、|和)\s*")
# 「处理」动词前置认可 (2026-08-29 第二轮): 「是：处理MS_EXC、…等告警。操作后，
# 若告警仍存在➔3」链后 60 字内无处置动词 (动词即 head 本身), HP_EXC FW/CT 同型;
# head∈{处理,清除} 时视为动词已满足
_XREF_ENUM_HEAD_IS_VERB = {"处理", "清除"}
_XREF_RECHECK_RE = re.compile(r"仍\s*存在[^\n]{0,8}?➔\s*步\s*骤\s*(\d+)")
_XREF_GOTO_RE = re.compile(r"➔\s*步\s*骤\s*(\d+)")
_XREF_Q_RE = re.compile(r"是否([^。；，！、]{1,18}?)(?=[。；，！、]|$)")
_XREF_ENUM_NAMES = None    # 告警名集合, 可注入 (ct_sop_gen 生成前设自己的数据源)


def set_xref_enum_names(names):
    """注入本库告警名集合 (引用目标必须是同手册告警, 防随机大写串误路由)。
    fw 默认 _kb_data_fw.json; ct_sop_gen 在 main() 里先 set 再生成。"""
    global _XREF_ENUM_NAMES
    _XREF_ENUM_NAMES = set(names)


def _xref_enum_names():
    global _XREF_ENUM_NAMES
    if _XREF_ENUM_NAMES is None:
        data = json.loads((_ROOT / "_kb_data_fw.json").read_text(encoding="utf-8"))
        _XREF_ENUM_NAMES = {e["name"] for e in data["alarm_entries"]}
    return _XREF_ENUM_NAMES


def _scan_codes(text, start, names):
    """start 起逐个匹配已知告警名 (长名优先), 以 、/和/或 分隔; 返回 (codes, end)。
    只收真实告警名, 不靠大写正则猜 (r800 同款)。
    2026-08-29 与 r800 同步: 容忍层前缀 (「VP层VP_LOC告警」/「VC层VC_LOC告警」手册
    写法), 首个码前可带 [高低上下]?[层|通道|路径]。
    2026-08-29 FW/CT 走查第二轮扩展:
      ① 斜杠重复对「IOP_LOW/IOP_LOW.」(PDF 断行产物, FW LOF/LOS/FEC_C_SD) —— 同名
        重复只收一次;
      ② 共享尾缀斜杠简写「RS_ES/SES/UAS_LIMIT」= RS_ES_LIMIT/RS_SES_LIMIT/RS_UAS_LIMIT
        (MS_SD/MS_RDI 手册写法) —— 首段全码 + 后续缩写段拼最近 _ 后缀展开;
      ③ 「或」分隔 (CT LINK_FAULT「EFM_LOS或LINK_LOS告警」);
      ④ 首码前定语「对应/远端上报的」(SD CT「按照对应LOC…」/MTN_RDI「解决远端上报的
        MTN_LOC告警」)。"""
    codes, i = [], start
    # 引导词与码之间的空白 (PDF 残迹「参照 CARD_ABSENT的处理方法」) 跳过
    ws = re.match(r"\s+", text[i:])
    if ws:
        i += ws.end()
    # 首码前定语 (对应/远端上报的/本端上报的…): 有界跳过, 后跟真实码才认
    lead = re.match(r"(?:对应|相应|上述|远端|本端|对端)(?:[\u4e00-\u9fff]{0,3}上报的?|上报的?|的)?", text[i:])
    if lead and lead.group(0) != "":
        probe = i + lead.end()
        by_len0 = sorted(names, key=len, reverse=True)
        if any(text[probe:].startswith(n) for n in by_len0):
            i = probe
    by_len = sorted(names, key=len, reverse=True)
    unknown_skips = 0
    while True:
        rest = text[i:]
        m0 = re.match(r"[高低上下]?(?:层|通道|路径)\s*", rest)
        base = i + (m0.end() if m0 else 0)
        rest2 = text[base:]
        cand = next((n for n in by_len if rest2.startswith(n)), None)
        if cand is None:
            # 裸共享尾缀组 (无全码头): 「RS_ES/SES/ UAS_LIMIT」→ RS_ES_LIMIT/
            # RS_SES_LIMIT/RS_UAS_LIMIT (MS_SD/MS_RDI 手册写法, 2026-08-29 走查)
            m_bare = re.match(r"([A-Z]+(?:_[A-Z]+)?)((?:\s*/\s*[A-Z]+)+)\s*(_[A-Z]+)", rest2)
            if m_bare:
                suffix = m_bare.group(3)
                base0 = m_bare.group(1).split("_")[0] + "_"
                expanded = [m_bare.group(1) + suffix] + \
                    [base0 + seg + suffix for seg in re.split(r"\s*/\s*", m_bare.group(2)[1:])]
                hit = [x for x in expanded if x in names]
                if len(hit) >= 2:
                    codes.extend(x for x in hit if x not in codes)
                    i = base + m_bare.end()
                    sep = re.match(r"\s*[、和或]\s*", text[i:])
                    if sep:
                        i += sep.end()
                        continue
                    break
            # 未知大写码跳过 (MS_SD 2「RS_SD、RS_UAS、RS_ES/SES/ UAS_LIMIT等」:
            # RS_UAS 为 RS_UAS_LIMIT 缩写但非独立条目名, 卡住链尾的斜杠组;
            # 限 2 次; 跳过对象限定 全大写/斜杠/点码形 token+分隔, 不会吃中文正文)
            if unknown_skips < 2:
                skip = re.match(r"[A-Z][A-Za-z0-9/._\s]{0,16}?[、和或]\s*", rest2)
                if skip:
                    i = base + skip.end()
                    unknown_skips += 1
                    continue
            break
        codes.append(cand)
        i = base + len(cand)
        # ① 斜杠重复对: /同码[.] 吞掉 (IOP_LOW/IOP_LOW.)
        dup = re.match(r"/%s\.?" % re.escape(cand), text[i:])
        if dup:
            i += dup.end()
        # ② 共享尾缀斜杠简写: RS_ES/SES/ UAS_LIMIT → RS_ES_LIMIT/RS_SES_LIMIT/RS_UAS_LIMIT
        #    后续缩写段拼 首段前缀(RS_) + 尾缀(_LIMIT); 部分命中也收 (组内 RS_UAS_LIMIT
        #    仅并集 SOP 时其余两个独立 SOP 不应整组跳过, 2026-08-29 走查 rr2)
        elif text[i:i + 1] == "/" and "_" in cand:
            m_slash = re.match(r"/([A-Z]+)((?:\s*/\s*[A-Z]+)+)\s*(_[A-Z]+)", text[i:])
            if m_slash:
                prefix = cand.split("_")[0] + "_"
                suffix = m_slash.group(3)
                expanded = [cand + suffix] + \
                    [prefix + seg + suffix for seg in re.split(r"\s*/\s*", m_slash.group(2)[1:])]
                hit = [x for x in expanded if x in names]
                if len(hit) >= 2 and cand in hit:
                    codes.extend(x for x in hit[1:] if x not in codes)
                    i += len(m_slash.group(0))
        # ③ 斜杠异码分隔 (LP_RDI 3「LP_SLM/LP_PLM或LP_UNEQ」): '/' 后紧跟另一真实码
        if text[i:i + 1] == "/":
            nxt = text[i + 1:]
            nxt_code = next((n for n in by_len if nxt.startswith(n)), None)
            if nxt_code and nxt_code not in codes:
                i += 1
                continue
        sep = re.match(r"\s*[、和或]\s*", text[i:])
        if not sep:
            break
        i += sep.end()
    return codes, i


def _neg_word(x):
    """判断答案词的否定侧: 有X→无X, 其余前缀「不」(已否定则原样)。r800 同款。"""
    if x.startswith("有"):
        return "无" + x[1:]
    if x.startswith(("不", "未", "无")):
        return x
    return "不" + x


# ── 叙事式跨 SOP 引用路由化 (阶段 E, 2026-08-29 自 r800_sop_gen 移植) ─────────
# 「是/否：参照X(和Y)…处理…。操作后若仍存在，➔步骤N」句型 (FW/CT 走查 L1×85:
# IOP_LOW/HIGH、RS_BBE_LIMIT、AU_AIS、LOS 族等「参照X的处理方法」), 以及无 是/否
# 标记的「若X，参照Y…处理」导语式 —— 此前 fw 链只有清单式阶段 F (如/清除/包括头),
# 参照式引用停留在操作内容文本未路由 (AGENTS 规则 10-6b 要求「上报该告警→转入[[X]]」)。
# 产出三线: 转入[[X]]处理 / 处理后已消除→处理结束 / 处理后仍存在→步骤N (引擎嵌套
# 子向导, 目标 SOP 终态回本步回检主告警); 对侧裸 是/否 改写为判断答案词。
_XREF_REF_HEAD_RE = re.compile(
    r"(?:(?P<side>是|否)[：:]\s*(?:如果?[^。；，]{0,24}?，)?|(?P<cnd>(?:若|如果)[^。；]{1,24}?)[，,])?"
    r"(?P<ref>参照|参见|参考|按照?|解决)")   # 解决=CT MTN_RDI「查看并解决远端上报的MTN_LOC告警」
_XREF_REF_VERB_RE = re.compile(r"[^。；]{0,28}?(?:处\s*理|排\s*除|清\s*除|解\s*决|确\s*认)")


# ── 指示引用路由化 (阶段 E', 2026-08-29 FW/CT 走查第二轮) ─────────────────────
# 「类别引用+前句枚举」型: 检查句枚举伴随告警码, 处置句用指示代词/类别词回指 ——
#   MTN_LOC 3「检查…是否有IOP_LOW、IOP_HIGH、RLOS、LINK_DOWN等告警。若有，参考对应
#   告警处理步骤清除上述告警」;
#   MS_RDI 4/MS_SD 2「检查…是否有再生段告警，如有RLOS、RS_SD…等，需按(再生段|该)
#   告警的处理方法进行处理」;
#   HP_RDI 2「查看…是否存在AU_AIS、AU_LOP、HP_UNEQ、HP_TIM等告警。是：清除对端接收
#   侧机盘的告警」;
#   LINK_FAULT 段2「查看…是否存在EFM_LOS或LINK_LOS告警。若存在，优先清除这些告警」。
# 阶段 E/F 只认码链紧邻引导词的形态, 指示回指的码在前句 —— 对枚举码生成转入三线。
_XREF_ANAPHOR_RE = re.compile(
    r"(?:参考对应告警处理步骤|按(?:再生段|该|上述|对应)?告警的处理方法|"
    r"(?:优先)?清除(?:上述|这些|对端[^。；]{0,10}|远端[^。；]{0,10})?告警|"
    r"处理(?:、|等|上述|这些)?[^。；]{0,4}?告警)")   # HP_EXC CT「处理、、、等告警」(码在前句枚举)


def _xref_anaphor_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code=""):
    """指示引用路由化 (阶段 E'): 枚举码在前句、处置句指示回指的形态。
    回溯窗: 引用短语前 200 字内最近的 码枚举链 (检查句「是否有X、Y…等告警」或
    「如有X、Y…等」); 无枚举 (LINK_FAULT 段1「相关光模块或机盘告警」) 不路由。"""
    names = _xref_enum_names()
    for m in _XREF_ANAPHOR_RE.finditer(content):
        # 已路由码集 = 全部转入行内的 [[X]] (防与阶段 E/F 双路由)
        used = set(re.findall(r"\[\[([^\]]+)\]\]",
                              "\n".join(l for l in brs if "转入" in l)))
        # 回溯最近的检查句枚举: 「(是否有|如有|存在)…码链…等?告警」
        # (引导词后不吞并正文, 码链由 _scan_codes 自行扫描)
        back = content[max(0, m.start() - 200):m.start()]
        enum_m = None
        for em in re.finditer(r"(?:是否(?:存在|有)|如有?|均?存在)", back):
            codes, cend = _scan_codes(back, em.end(), names)
            if not codes:
                # 定语+开引号跳过 (VC_LOC/VP_LOC 4-D「例如存在线路故障告警“IOP_LOW、
                # IOP_HIGH、LINK_LOS、PK_LOS”，参考对应告警处理步骤」—— 码在引号内)
                gap = re.match(r"[^。；A-Za-z_]{0,14}", back[em.end():])
                if gap and gap.group(0):
                    codes2, cend2 = _scan_codes(back, em.end() + gap.end(), names)
                    if codes2:
                        codes, cend = codes2, cend2
            # 枚举尾: 「等(…0-12字)告警/等，」终结 (「等影响业务接收的告警」VP_AIS),
            # 或链后直接「告警。」终结 (LINK_FAULT「EFM_LOS或LINK_LOS告警。」);
            # 或闭引号+承接语后首逗号 (VC_LOC「”,参考对应告警处理步骤操作后，」);
            # 容忍链内未知码
            if codes and re.match(r"\s*[”\"]?(?:[^。；]{0,48}?等[^。；]{0,12}?\s*(?:告警|[，,。])|"
                                  r"[^。；]{0,26}?告警[”\"]?[。；，]|"
                                  r"[^。；]{0,26}?[，,。])", back[cend:]):
                enum_m = (codes, em)
        if not enum_m:
            continue
        codes, em = enum_m
        if self_code:
            codes = [c for c in codes if c != self_code]
        codes = [c for c in codes if c not in used]
        if not codes:
            continue
        # 引用短语后 80 字内的回检/推进 goto (「操作后若告警仍存在➔N」)
        fwd = content[m.end():m.end() + 120]
        gm = _XREF_RECHECK_RE.search(fwd) or _XREF_GOTO_RE.search(fwd[:60])
        to = nxt
        if gm:
            res = resolve_gotos([("ana", int(gm.group(1)), None)], i, main_steps, esc_nos)
            if res:
                _c, tgt, _s = res[0]
                to = ("第 7 节 升级兜底" if tgt == "ESC"
                      else (nxt if tgt == "NEXT" else f"步骤 {tgt}"))
        word, other = (("存在上述告警", "无上述告警") if len(codes) >= 2
                       else (f"上报{codes[0]}", f"未上报{codes[0]}"))
        tgts = "、".join(f"[[{c}]]" for c in codes)
        repl = [f"{word} → 转入 {tgts} 处理",
                "处理后本告警已消除 → 处理结束",
                f"处理后本告警仍存在 → 进入**{to}**"]
        # 折叠被回指的旧线: 含枚举码的行原位换三线; 裸「是：…清除/处理…」应答行
        # 同属回指侧一并折叠; 「否：➔N」推进线保留 (无码不在回指范围)
        out, inserted = [], False
        for line in brs:
            lm = re.match(r"^(.*?)\s*→\s*(.+)$", line)
            cond = (lm.group(1) if lm else line).strip()
            hit = lm and (any(c in line for c in codes)
                          or (cond.strip("* ") == "是"
                              and re.search(r"清除|处理|排除", lm.group(2))))
            if hit and not inserted:
                out.extend(repl)
                inserted = True
                continue
            out.append(line)
        if not inserted:
            out = repl + out
        brs = out
    return brs


def _xref_ref_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code=""):
    """叙事式 (参照/参见/参考/按照/解决) 跨告警引用分支重写 (阶段 E, 在清单式
    阶段 F 之前)。self_code: 本 SOP 告警码 —— 目标=自身不路由 (自我转入无意义)。"""
    names = _xref_enum_names()
    for m in _XREF_REF_HEAD_RE.finditer(content):
        codes, cend = _scan_codes(content, m.end(), names)
        if self_code:
            codes = [c for c in codes if c != self_code]
        if not codes:
            continue
        # 已路由码集 = 全部转入行内的 [[X]] (防与其他机制双路由)
        used = set(re.findall(r"\[\[([^\]]+)\]\]",
                              "\n".join(l for l in brs if "转入" in l)))
        if any(c in used for c in codes):
            continue
        vm = _XREF_REF_VERB_RE.match(content, cend)
        # 动词前置认可: ref 引导词本身是处置动词 (解决/处理/清除) 时已满足 ——
        # CT MTN_RDI「查看并解决远端上报的MTN_LOC告警。」码后无动词
        if vm is None and m.group("ref") not in ("解决", "处理", "清除"):
            continue
        # 引用侧从句区域: 到下一 是/否： 标记 (对侧的 goto 不得串入)
        rest = content[(vm.end() if vm else cend):]
        stop = re.search(r"[是否][：:]", rest)
        region = rest[:stop.start()] if stop else rest
        to = None
        gm = _XREF_RECHECK_RE.search(region) or _XREF_GOTO_RE.search(region[:80])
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
        # 「若/如果X，参照…」无标记变体取否定侧词 (X 即条件); 裸引用点名目标
        q = _XREF_Q_RE.search(content[:m.start()])
        x = re.sub(r"\s+", "", q.group(1)) if q else ""
        side = m.group("side")
        if len(codes) >= 2 and x.startswith(("存在", "有")):
            word, other = "存在上述告警", "无上述告警"
            word_raw = x if (side == "是" or side is None) else _neg_word(x)
        elif side == "是":
            word, other = (x or "是"), (_neg_word(x) if x else "否")
            word_raw = x or "是"
        elif side == "否":
            word = _neg_word(x) if x else "否"
            word_raw = word
            other = x or "是"
        else:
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
                word = f"按{codes[0]}处理" if len(codes) == 1 else f"按{codes[0]}等处理"
                other = None
            word_raw = word
        # 转入词去重: 已出现过的泛化词退化为点名码 (用户只能靠去向名区分)
        if word and any(l.startswith(word) for l in brs):
            word = (f"存在{codes[0]}等告警" if len(codes) >= 2
                    else f"存在{codes[0]}告警")
        tgts = "、".join(f"[[{c}]]" for c in codes)
        repl = [f"{word} → 转入 {tgts} 处理",
                "处理后本告警已消除 → 处理结束",
                f"处理后本告警仍存在 → 进入**{to}**"]
        drop_px = {p for p in (word, word_raw) if p and len(p) >= 2}
        out, inserted = [], False
        for line in brs:
            lm = re.match(r"^(.*?)\s*→\s*(.+)$", line)
            cond = (lm.group(1) if lm else line).strip()
            if lm and (any(c in line for c in codes) or
                       any(cond.startswith(p) for p in drop_px)):
                # fw 折叠的引用侧旧线 (含目标代码, 或条件与转入词同前缀) 原位换三线
                if not inserted:
                    out.extend(repl)
                    inserted = True
                continue
            if cond.startswith("该侧告警消失"):
                continue              # 通用消失出口由显式「已消除」线取代 (防重复)
            if other is not None and lm and cond.strip("* ") in ("是", "否"):
                b = cond.strip("* ")
                w = word if (side == b or side is None and b == "是") else other
                line = f"{w} → {lm.group(2)}"   # 对侧裸 是/否 → 判断答案词
            out.append(line)
        if not inserted:
            out.extend(repl)
        brs = out
    return brs


# FW/CT 相对 r800 的两个收窄守卫 (r800 有阶段 E 参照式 rewrite 前置 + LLM 差分逐条
# 复核兜底; FW/CT 无阶段 E, 参照式引用保持现状, 静态守卫防误路由):
#   ① 链首守卫: head 前紧接已知告警名 = 「参照LOS、LOF、…」类链中续接 (、/和 非链首),
#      半链路由会漏掉首码 (HP_AIS「参照LOS、LOF、RS_EXC…」曾只路出 [LOF,…] 丢 LOS);
#   ② 告警宾语守卫: 处置动词须作用于告警 (清除…告警/处理…误码/按相关/码重复) ——
#      「多个机盘上报POWERALM告警，排除设备供电电源故障」类条件句动词宾语是电源故障
#      非告警, 转入 [[POWERALM]] 是误路由 (POWERALM1V2 族 4 份 + BRIDGE LOCK 链同型)。
_XREF_ALARM_OBJ_RE = re.compile(
    r"(?<!无需)(?<!无须)(?:处理|消除|排除|清除)[^。；]{0,24}(?:告警|误码)|按相关")


def _xref_enum_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code=""):
    """清单式跨告警引用路由化 (阶段 F)。返回新 brs。
    self_code: 本 SOP 的告警代码 —— 链中剔除 (环回步「环回上报PK_LOS告警的面板口」
    是本告警定位描述非跨 SOP 引用, 转入自身构成自环, PK_LOS 4-C 实测)。"""
    names = _xref_enum_names()
    for m in _XREF_ENUM_HEAD_RE.finditer(content):
        codes, cend = _scan_codes(content, m.end(), names)
        if self_code:
            codes = [c for c in codes if c != self_code]
        if not codes:
            continue
        # ① 链首守卫: head 前紧接已知告警名 → 链中续接、非链首, 跳过 (防参照式半链)
        before = content[:m.start()].rstrip()
        if any(before.endswith(n) for n in names):
            continue
        # 已路由码集 = 全部转入行内的 [[X]] (多码转入一行含多个链, 后续子链头会重复改写)
        used = set(re.findall(r"\[\[([^\]]+)\]\]",
                              "\n".join(l for l in brs if "转入" in l)))
        if any(c in used for c in codes):
            continue          # 已路由过
        region_all = content[cend:]
        stop = re.search(r"[是否][：:]", region_all)
        region = region_all[:stop.start()] if stop else region_all[:160]
        head_word = m.group(0).strip()
        # 动词检查: head 本身是处置动词 (处理/清除) 时已满足 (动词前置链型);
        # 否则链后 60 字内须有处置动词 = 纯列举不路由
        if (head_word not in _XREF_ENUM_HEAD_IS_VERB
                and not re.search(r"处\s*理|消\s*除|排\s*除|清\s*除", region_all[:60])):
            continue
        # ② 告警宾语守卫: 动词作用于告警 (排除「排除电源故障」类条件句误路由);
        #    窗口含 head 动词 + 码链 (动词前置型「处理CARD_TCT告警」的动词在链前)
        win = content[m.start():m.start() + 100]
        if not (_XREF_ALARM_OBJ_RE.search(win) or any(c in win for c in codes)):
            continue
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
                new_c = word if b == "是" else other
                # 裸是/否 → 答案词; 但改写词与三线条件重复时保留原是/否 ——
                # (MS_RDI 4-C「是=光功率正常」与本告警无关, 改写「存在上述告警→4-D」
                #  会与转入线同条件双去向; r800 无此形态)
                if new_c not in (r.split(" → ")[0] for r in repl):
                    line = f"{new_c} → {lm.group(2)}"
            out.append(line)
        brs = repl + out
    return brs


def step_branches_xref(content, i, main_steps, esc_nos, nxt, self_code=""):
    """step_branches + 叙事式/清单式引用路由化 (阶段 E→F)。fw/ct 生成链走此入口;
    r800_sop_gen 仍用原 step_branches (其本地 step_branches_r800 自带阶段 E/F),
    本函数对 R800 输出零影响。上限 7→10: 清单式三线叠加在既有判断步分支上时
    7 会截掉真实去向线 (r800 同款 AU_AIS 八告警引用型实测 9 线);
    2026-08-29 阶段 E 移植后再放宽到 12 (参照式三线 + 清单式三线 + 既有判断分支)。"""
    crit, brs = step_branches(content, i, main_steps, esc_nos, nxt)
    brs = _xref_ref_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code)
    brs = _xref_anaphor_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code)
    brs = _xref_enum_rewrite(content, i, main_steps, esc_nos, nxt, brs, self_code)
    return crit, brs[:12]


_REMOTE_LOOP_RE = re.compile(r"环回对端|对端[^。；]{0,12}环回|在对端站[^。；]{0,20}环回|环回[^。；]{0,8}对端")


def _loop_clear_label(content):
    """环回步消失侧标签 (方向感知, 2026-08-28 FW 复样):
    本端环回 → 消失证明本端自洽 (故障在上游/对端/线路);
    对端环回 (MS_RDI 4-F 型) → 消失说明对端线路盘故障或线路故障,
    处置动作是换对端光模块/机盘或线路排查, 标签随之。"""
    if _REMOTE_LOOP_RE.search(content):
        return ("环回后告警消失（对端线路盘/线路故障）→ "
                "按操作内容原文处置（换对端光模块/机盘或线路排查），完成后回检 `[运维补充]`")
    return ("环回后告警消失（本端自洽）→ 解除环回并按操作内容原文继续定位/排查，完成后回检 `[运维补充]`")


def _step_branches_core(content, i, main_steps, esc_nos, nxt):
    if NOP_RE.search(content) or NOP_SCENE_RE.search(content):
        # 无处置动作的说明/查看步不得声称「处置后」 (2026-08-29 走查: M_SWITCH/
        # OSPF_NBR 等纯说明步被配处置判词, 读者会问做了什么处置)
        if re.search(r"拔插|更换|清洁|调整|还原|排除|复位|设置|修改", content):
            return ("是否属于原文所述的正常/预期场景",
                    ["属于原文所述正常场景（见操作内容）→ 无需处理",
                     "非预期且处置后告警消除 → 处理结束",
                     f"处置后未消除 → 进入**{nxt}**"])
        return ("是否属于原文所述的正常/预期场景",
                ["属于原文所述正常场景（见操作内容）→ 无需处理",
                 "非预期场景但告警已消除/消失 → 处理结束",
                 f"非预期场景且告警仍存在 → 进入**{nxt}**"])
    gotos = resolve_gotos(extract_gotos(content), i, main_steps, esc_nos)
    # 「取消/撤销/解除/关闭环回」是治理动作不是环回诊断, 不套诊断模板
    is_loop = bool(LOOP_RE.search(content)) and \
        not re.search(r"(取消|撤销|解除|关闭|去除|清除|不使能|禁止|停用)[^。]{0,10}(环回|自环)", content)
    if gotos:
        # 丢弃极性-去向矛盾 与 同目标弱条件重复;
        # 无极性标记 (side=None) 的多条 goto: 首条保留 (前向边), 后续条仅当条件为
        # 描述性且互异时保留 —— 分发型步骤 (TF 步骤3「所有接口→步骤4 / 部分接口→步骤7」)
        # 的第二条边不再被丢弃 (2026-08-22 S1); 泛化条件 (继续/是/否) 仍只留首条防误导
        ACT_KW = ("拔插", "更换", "清洁", "调整", "还原", "排除")
        _GENERIC = {"继续", "是", "否", ""}
        # 2026-08-28 CT 复核: pos→ESC 仅当条件声称「消除/消失」才是语义矛盾 (处置
        # 后消除≠升级兜底); 「正常→售后」类检查通过侧升级是手册真实路径
        # (PTP_PASSIVE_OFFSET_OVERFLOW 4-C 各站均正常→步骤5/OSPF_NBR_STATE_CHANGE
        # 4-B 处置后仍存在→步骤6), 一刀切丢弃会吞掉真实升级出口
        gotos = [g for g in gotos
                 if not (g[2] == "pos" and g[1] == "ESC"
                         and re.search(r"消除|消失", g[0]))]
        first_none = True
        kept_none_conds = set()
        gotos2 = []
        for g in gotos:
            if g[2] is None:
                c = g[0].strip()
                if first_none:
                    first_none = False
                    kept_none_conds.add(c)
                    gotos2.append(g)
                elif c not in _GENERIC and c not in kept_none_conds:
                    kept_none_conds.add(c)
                    gotos2.append(g)
                continue
            gotos2.append(g)
        gotos = gotos2
        by_tgt = {}
        for g in gotos:
            by_tgt.setdefault(g[1], []).append(g)
        # 同目标折叠 (2026-08-28 CT 复核): 处置型条件 (含动作词/回检词) 每目标保留
        # 一条最高动作词命中; 直接应答型条件 (是/否/描述性判定结果, 无处置) 不再
        # 被折叠吞掉 —— 此前「否：➔步骤3」侧被「更换…仍存在」折叠合并, 向导里
        # 检查正常的用户无选项可答 (1PPS_LOS 4-B/4-D 同型, CT 全库 ~35 处)
        _RECHECK_RE = re.compile(r"仍存在|未消除|未消失|仍报")
        gotos = []
        for v in by_tgt.values():
            treat = [g for g in v if any(k in g[0] for k in ACT_KW)
                     or _RECHECK_RE.search(g[0])]
            direct = [g for g in v if g not in treat]
            if treat:
                gotos.append(max(treat, key=lambda g: sum(k in g[0] for k in ACT_KW)))
            gotos.extend(direct[:2])
        brs, covered, seen = [], set(), set()
        treat_any = any(any(k in g[0] for k in ACT_KW) or _RECHECK_RE.search(g[0])
                        for g in gotos)
        nxt_sid = nxt.replace("步骤 ", "") if nxt.startswith("步骤 ") else None
        for cond, tgt, side in gotos:
            if side:
                covered.add(side)
            if is_loop:
                cond = {"处置后消除": "环回后告警消失（上游/对端来障）",
                        "处置后仍存在": "环回后告警仍存在（本端故障侧）"}.get(cond, cond)
            elif cond == "处置后消除" and tgt not in ("ESC", "NEXT"):
                # 「是」型条件不必然等于告警消除 (可能是「存在某状况→继续处置」),
                # 用证据锚定措辞, 不声称消除 (防与出口抑制联动后失去结束出口)
                cond = "是（按原文执行该侧处置）"
            line = (f"{cond} → 进入第 7 节 升级兜底" if tgt == "ESC"
                    else f"{cond} → 进入**{nxt if tgt == 'NEXT' else '步骤 ' + tgt}**")
            if line not in seen:
                seen.add(line)
                brs.append(line)
        # 消失侧补位 (2026-08-28 CT 复核): 有处置动作的步骤即便 pos 侧已被直接
        # 应答覆盖, 也要保留「该侧告警消失→处理结束」回检出口 —— 处置后消除是
        # 回检语义的另一半, 只有「仍存在→续查」会让换完备件已消除的用户无出口
        has_clear_exit = any(re.search(r"消失|消除", b) and "处理结束" in b for b in brs)
        if ("pos" not in covered or (treat_any and not has_clear_exit)) and not is_loop:
            brs.append("该侧告警消失（按原文完成该侧处置后）→ 处理结束")
        elif "pos" not in covered and is_loop:
            brs.append(_loop_clear_label(content))
        if "neg" not in covered:
            brs.append("环回后告警仍存在 → 按操作内容原文处置（故障侧动作见原文），处置后回检 `[运维补充]`"
                       if is_loop else f"未消除 → 进入**{nxt}**")
        # 条件应答侧补位 (2026-08-28 FW 批次08): 原文「是：…/否：…」「有X：…/无X…」仅一侧带 ➔ 箭头时,
        # 另一侧(通常含处置动作)无选项承载 (MS_DEG 4-D 有新增误码侧曾丢失, 上游场景被迫错选)。
        # 按条件词补位到 nxt, 处置动作在操作内容可见; 不为无冒号的单独条件从句造出口。
        for mk in re.findall(r"(?:^|[\s。；;])((?:是|否|有|无)[^。；;:：\n]{1,14})[：:]", content)[:4]:
            mk = mk.strip()
            mk_side = "neg" if mk[0] in ("否", "无") else "pos"
            if mk_side in covered:
                continue
            line = f"{mk}（按操作内容原文处置）→ 进入**{nxt}**"
            if line not in seen and not any(mk[:3] in b for b in brs):
                seen.add(line)
                brs.append(line)
                covered.add(mk_side)
        if nxt_sid and nxt_sid not in {t for _, t, _ in gotos} and \
                re.search(r"按以下|以下步骤|如下步骤|按下列", content):
            # 仅当原文明示「按以下步骤操作」才补顺延出口, 不为原文没有的顺延造出口
            brs.append(f"其余情况（含原文「按以下步骤操作」顺延）→ 进入**{nxt}**")
        axis_alarm = re.search(r"(告警|本告警)[^。]{0,10}(消除|消失)", content)
        crit = ((("环回后本端告警是否消失" if axis_alarm else "环回/自环后按操作内容原文判定") +
                 "（是/否两向的后续处置见操作内容原文）") if is_loop
                else _judge_crit(content))
        return (crit, brs[:6])
    if is_loop:
        # 原文无可解析去向: 环回两向都降级为「按原文处置后回检」, 不再出现「已消除→处理结束」直达出口
        return ("环回后本端告警是否消失（后续处置见操作内容原文）",
                [_loop_clear_label(content),
                 "环回后告警仍存在 → 按操作内容原文处置（故障侧动作见原文），处置后回检 `[运维补充]`"])
    if has_recheck(content):
        # 2026-09-13 审计裁决 (语义审计 FW「动作吞没」12 处): 手册原文步骤尾
        # 「…，若告警仍存在，更换告警机盘。」型两级递进 (主动作→仍存在→处置动作),
        # 处置动作曾被吞进操作文本、负向直连下一步 (常为升级), 向导中无执行点。
        # 改产出动作回检分支 (引擎渲染 ask: 执行动作后回检, 仍存在回落原续走)。
        m_act = re.search(r"(?:若|如果)?(?:告警|本告警)?(?:仍存在|未消除|未消失)[，,]\s*"
                          r"((?:更换|重新拔插|复位|清洁)[^。；，,]{2,24})", content)
        if m_act and m_act.group(1):
            return ("该步执行后回检告警是否消除",
                    ["已消除 → 处理结束",
                     f"未消除 → 执行【{m_act.group(1)}】后回检（仍存在 → 进入**{nxt}**）"])
        return ("该步执行后回检告警是否消除",
                [f"已消除 → 处理结束；未消除 → 进入**{nxt}**"])
    # 无回检句也补显式出口: 末步「完成，继续下一步」会落入升级兜底, 语义反转 (审计高#54 同型)
    return ("执行该步操作后回检告警是否消除 `[运维补充]`",
            [f"已消除 → 处理结束；未消除 → 进入**{nxt}**"])


def has_recheck(content):
    return bool(re.search(
        r"(查看|查询).{0,12}(告警|本告警).{0,6}是否(消除|消失|仍存在)|告警(未|仍未)消除|(仍存在|未消失|未消除)", content))


def _judge_crit(content):
    """判断步(「检查…是否X。是：… 否：…」) → 判断标准=判断问句;
    菜单路径/长句头不作判断标准 (IOP_HIGH「进入网元管理器…门限值设置是否合理」型),
    回退原文条件判断。"""
    # {1,40}: 谓词含引号值时旧 14 字窗在闭引号前截断 (HP_UNEQ「是否设置为“通道未装载（0x0”),
    # 交由 _crit_trim 边界感知裁切
    m = re.search(r"是否([^。；，]{1,40})", content)
    if not m:
        return "该步执行后按操作内容原文条件判断"
    head = content[:m.start()].strip()
    if "＞" in head or "→" in head or len(head) > 18:
        return "该步执行后按操作内容原文条件判断"
    head = re.sub(r"^(检查|确认|查看|判断|进入网管|在网管|下站|去|到|前往)?", "", head)
    head = re.sub(r"[。；，]?$", "", head)
    q = (head + "是否" + m.group(1)).strip() if head else "是否" + m.group(1)
    return _crit_trim(q)


def _crit_trim(q, limit=30):
    """判词边界感知截断 (2026-08-29 J1 残余: HP_UNEQ「…是否设置为“通道未装载（0x0”
    在 30 字处切进引号/括号)。引号/括号跨截点时延伸到闭合符 (≤+12), 不可达则回退到
    开启符前; 否则按句读切。"""
    if len(q) <= limit:
        return q
    win = q[:limit]
    for opener, closer in ("“", "”"), ("（", ")"):
        if opener in win and closer not in win:
            end = q.find(closer, limit)
            if end != -1 and end + 1 <= limit + 12:
                return q[:end + 1]
            return q[:win.index(opener)].rstrip(" ，,：：")
    cut = limit
    for m in re.finditer(r"[。，；、]", win):
        if m.end() >= limit - 10:
            cut = m.end()
            break
    return win[:cut]


def is_escalate_step(content):
    """纯升级步才折叠进 7.1。含处置动作的步骤 (GFP_CSF 手册步骤5「更换宿端站点
    支路盘，若仍未消除→联系售后」曾整段被吞进 7.1, 换盘动作在向导中不可执行)
    保留为主流程步, 其「未消除」分支自然落第 7 节兜底 (2026-08-28 FW 复核)。
    2026-08-28 CT 复核补位: ①关键词须落在步骤句首区 (真升级步以「联系/汇总
    信息，联系…售后维护工程师」开头的终止句) —— SWR 步骤2 尾部提示块里的
    「软件升级」(倒换命令用途说明) 曾把含清除倒换操作的整步折叠进 7.1; ②软件
    升级是网管操作不是升级兜底 —— SOFTWARE_UPGRADE_UNCONFIRMED 唯一步骤
    「执行软件包升级确认操作」曾被折叠致 SOP/图页零步骤退化。"""
    if not _escalate_kw_hit(content):
        return False
    if not _escalate_kw_hit(content[:60]):
        return False
    bare = re.sub(r"(无需|无须|是否)[^，。；]{0,8}", "", content)
    return not _SCENE_SPLIT_MIN_ACT.search(bare)


def step_title(no, content):
    """标题=原文首句动作短语截断 (不新造)。
    2026-08-29 走查修复: 22 字硬截曾把告警码/参数名切半 (「Dow…」「MPLS_LDP_SESSION…
    「（光纤自环时」悬空括号, 三库 ~40 处) —— 上限放宽到 30 字, 尾部 ASCII 词被切半
    时延至词尾 (≤45), 括号配平后再补省略号。
    2026-08-29 FW/CT 第二章走查 W1 族再修 (三型):
      ① 子句切分括号感知 —— 逗号在未闭合括号内不作边界 (LP_ES_LIMIT「（光纤自环
    时，可根据需要…）」首子句曾取成「（光纤自环时」悬空);
      ② 首子句为悬空状语/光杆条件时不单独成题 —— 「在不影响业务的前提条件下」
    「在“网管”窗口中」「根据…的不同」类状语与下文动作子句拼接; 「若告警未消除，
    检查…」「若存在，优先清除…」类光杆条件 (丢「若」后成「告警未消除」「存在」,
    LCAS_CTRL_ERR/LCAS_FAIL 三步同名) 直接取动作子句;
      ③ 30 字截断的 CJK 边界回退 —— 「不匹…」「过大…」「测试需…」类尾部切半,
    回退到截点前最近的 、／空白 (≥18 字才回退), 再走 ASCII 词尾延伸+括号配平。"""
    sent = re.split(r"[。；;]", content)[0]
    # ① 括号感知子句切分
    depth, cut = 0, len(sent)
    for k, ch in enumerate(sent):
        if ch == "（":
            depth += 1
        elif ch == "）":
            depth = max(0, depth - 1)
        elif ch in "，," and depth == 0:
            cut = k
            break
    s, rest = sent[:cut].strip(), sent[cut:].strip("，, ")
    s = re.sub(r"^\d+[.、)]\s*", "", s)
    s = re.sub(r"^（可选）", "", s)
    s = re.sub(r"^(若|如果)", "", s)
    # ② 悬空状语拼接 / 光杆条件取动作子句 (条件子句丢弃, 标题=动作)
    if _BARE_COND_RE.fullmatch(s) and rest:
        s = re.split(r"[，,]", rest)[0]
    elif _DANGLING_ADV_RE.fullmatch(s) and rest:
        s = s + rest.split("，")[0][:24]
    s = re.sub(r"^(若|如果)", "", s)
    if len(s) <= 30:
        return s
    cut30 = s[:30]
    # ③ CJK 边界回退: 截点前 10 字内有 、/／空白 → 回退 (前缀 ≥18 字)
    back = max(cut30.rfind("、", 18), cut30.rfind(" ", 18), cut30.rfind("／", 18))
    if back >= 18:
        cut30 = s[:back]
    m = re.search(r"[A-Za-z0-9_]+$", cut30)
    if m and re.match(r"[A-Za-z0-9_]", s[len(cut30)] or " "):
        m2 = re.match(r"[A-Za-z0-9_]+", s[len(cut30):])
        ext = cut30 + (m2.group(0) if m2 else "")
        cut30 = ext if len(ext) <= 45 else cut30[:len(cut30) - len(m.group(0))]
    open_n, close_n = cut30.count("（"), cut30.count("）")
    if open_n > close_n:
        # 截断落在括号内部: 优先回退到开括号前 (≥14 字; LOF 4-D「在本站光盘端口或
        # ODF架做收发环回（注意配置适当的光衰减器，）」16 字主干优于残破括号),
        # 无处可退才补闭括号
        ob = cut30.rfind("（")
        if ob >= 14:
            cut30 = cut30[:ob].rstrip("、， ／")
        else:
            cut30 += "）" * (open_n - close_n)
    return cut30 + "…" if len(cut30) < len(s) else cut30


_BARE_COND_RE = re.compile(r"告警仍存在|告警未消除|告警未清除|告警仍存在|存在|有[^，。]{1,8}")
_DANGLING_ADV_RE = re.compile(
    r"在不?[^，。]{2,20}[下中时]|根据[^，。]{2,22}的(不同|区别|类型|情况)")


def gen_sop(e, all_names):
    code = e["name"]
    cn = _cjk_squeeze(e.get("中文全称") or "")
    subs = e["subsections"]
    steps = parse_steps_multiseg(subs.get("处理步骤", ""))
    if not steps:
        # 无编号单句兜底 (如 BKIP_ERR「参照组网规划文档修改IP地址…」): 不再落空图
        raw = " ".join(preprocess_steps_text(subs.get("处理步骤", "")).split())
        if raw:
            steps = [(1, raw, None)]
    # 跨行断词塌缩 (2026-08-29, 移植 r800): 所有来源路径的步骤内容在此统一收拢
    steps = [(n, _cjk_squeeze(c), lbl) for n, c, lbl in steps]
    esc_steps = [s for s in steps if is_escalate_step(s[1])]
    main_steps = [s for s in steps if not is_escalate_step(s[1])]
    main_steps, scene_groups = split_scene_steps(main_steps)
    esc_nos = {s[0] for s in esc_steps}
    sev = e.get("severity") or "未标"
    chapter = e.get("章节", "")
    src_manuals = ", ".join(sorted(set(e.get("来源手册") or [])))

    L = []
    L.append("---")
    L.append(f"告警代码: {code}")
    L.append(f"告警名称: {cn or '手册未给中文全称'}")   # 2026-09-03 P4⑨: 占位不加括号 (报告模板外层再包会成双括号)
    L.append(f"源文档章节: {chapter}(源 PDF p{e['page']})")
    L.append(f"告警级别: {sev}")
    L.append("适用产品: 烽火 FonsWeaver 780 系列（CD/CDE/B）")
    L.append("SOP版本: v1.0（自动转换）")
    L.append(f"tags: [SOP, 告警处理, {code}]")
    L.append("---\n")
    L.append(f"# {code}（{cn or '告警'}）处理 SOP\n")
    L.append(f"> 本 SOP 由《FonsWeaver 780 系列 告警与性能参考》忠实转换（来源手册：{src_manuals}）；"
             "处理步骤全部照抄手册原文，运维推断以「运维补充」标注，不编造。流程图页面见 8.2 节引用文档。\n")
    L.append("\n---\n")
    L.append("## 0. 文档使用说明\n")
    L.append("- **操作位置标签**：每步标注【网管】（远程网管操作）或【下站】（现场操作）。")
    L.append("- **可追溯标记**：`[手册 步骤N]` 对应手册处理步骤编号；`[运维补充]` 为运维经验。")
    L.append("- **高危操作**：更换机盘/环回/拔插等中断业务操作标注「高危」。")
    L.append("- **780B 条件句**：手册「存在：…➔步骤N」类条件句原样保留在操作内容中。\n")
    # 1 概述
    L.append("---\n\n## 1. 告警概述\n")
    L.append("### 1.1 含义与触发机制\n")
    L.append(_cjk_squeeze(_strip_headers(clean_code_dots(subs.get("含义", "（手册未提供）").strip()))) + "\n")
    L.append(f"\n> 源：手册 {chapter} 含义\n")
    L.append("### 1.2 对系统的影响\n")
    L.append(_cjk_squeeze(_strip_headers(clean_code_dots(subs.get("对系统的影响", "手册未描述。").strip()))) + "\n")
    L.append(f"\n> 源：手册 {chapter} 对系统的影响\n")
    L.append(f"### 1.3 告警级别\n\n{sev if e.get('severity') else '手册未标注告警级别。'}\n")
    L.append("### 1.4 可能原因\n")
    reasons = [r.strip().lstrip("u-").strip() for r in re.split(r"\n", subs.get("可能原因", "")) if r.strip()]
    reasons = [re.sub(r"^u\s*", "", r) for r in reasons]
    reasons = [_cjk_squeeze(clean_code_dots(r)) for r in reasons if r and r != "u"]
    reasons = [r for r in reasons if r and not _HEADER_RE.search(r)]   # 页眉残留行剔除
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
    first_loc = next((s[1] for s in steps if re.search(r"确认.{0,10}(网元|单盘|机盘|定位|线路号)", s[1])), None)
    L.append("### 3.1 确认并定位告警\n")
    if first_loc:
        L.append(f"1. 【网管】{first_loc} `[手册 步骤定位]`\n")
    else:
        L.append(f"1. 【网管】进入网管查看 {code} 告警，确定产生该告警的网元、单盘和定位信息。 `[运维补充]`\n")
    L.append("### 3.2 排查链路图 `[运维补充]`\n")
    chain = " → ".join(f"4-{chr(65+i)}" for i in range(len(main_steps))) if main_steps else "（手册无处理步骤）"
    L.append("```\n" + chain + (" → 消除即结束（任一步消除即结束）" if main_steps else "") + "\n```\n")
    L.append("### 3.3 记录上报位置\n")
    L.append("【网管】记录：告警网元/单盘/线路号、相关告警、本告警上报时间。 `[运维补充]`\n")
    # 4 核心流程
    L.append("---\n\n## 4. 核心排查流程\n")
    if not main_steps:
        L.append("手册未给出处理步骤，参考可能原因人工排查；仍未消除进入第 7 节升级兜底。\n")
    # 分流首步分支 (多段处理步骤): 段标签 → 段首 sid (按过滤升级步后的实际位次)
    seg_first = {}
    for i, st_ in enumerate(main_steps):
        lbl = st_[2] if len(st_) > 2 else None
        if lbl and lbl not in seg_first:
            seg_first[lbl] = f"4-{chr(65 + i)}"
    # 拆分组: 组内非末位的「非场景」出口指向下一场景子步; 组内「未消除」统一指
    # 原步骤(组末位)的去向, 不串进兄弟场景 (FCS 族双场景互斥, 原文汇于下一步)
    scene_of = {}
    for idxs in scene_groups:
        for k, j in enumerate(idxs):
            scene_of[j] = (idxs, k)
    for i, st_ in enumerate(main_steps):
        no, content = st_[0], st_[1]
        sid = f"4-{chr(65 + i)}"
        nxt = f"步骤 4-{chr(65 + i + 1)}" if i + 1 < len(main_steps) else "第 7 节 升级兜底"
        pos = "下站" if is_site(content) else "网管"
        risk = _risk_hit(content)
        title = step_title(no, content)
        tag = f"`[手册 步骤{no}]`" if no else "`[手册 步骤导语]`"
        hdr = f"### 步骤 {sid}：{title}【{pos}{'·高危' if risk else ''}】 {tag}"
        L.append(hdr + "\n")
        L.append(f"- **操作位置**：【{pos}】{'（高危）' if risk else ''}")
        L.append("- **操作内容**：")
        L.append(f"  1. {content}")
        if content == _DISPATCH_TITLE:
            crit = "告警现象属于哪个【处理步骤】小节场景"
            brs = [f"{lbl} → 进入**步骤 {fsid}**" for lbl, fsid in seg_first.items()]
        else:
            eff_nxt = nxt
            grp = scene_of.get(i)
            if grp:
                idxs, k = grp
                eff_nxt = (f"步骤 4-{chr(65 + idxs[-1] + 1)}" if idxs[-1] + 1 < len(main_steps)
                           else "第 7 节 升级兜底")
            crit, brs = step_branches_xref(content, i, main_steps, esc_nos, eff_nxt,
                                           self_code=code)
            if grp and k < len(idxs) - 1:
                sib = f"步骤 4-{chr(65 + idxs[k + 1])}"
                if brs and "场景 →" in brs[0]:
                    brs[0] = re.sub(r"→ 进入\*\*[^*]+\*\*", f"→ 进入**{sib}**", brs[0])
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
        cond = " ".join(s[1] for s in esc_steps)
        L.append(f"上述步骤排查完毕后告警**仍存在** → {cond} `[手册原文]`\n")
    else:
        L.append("上述步骤排查完毕后告警**仍存在** → 联系**烽火通信售后维护工程师**。 `[运维补充]`\n")
    L.append("### 7.2 交付售后信息清单 `[运维补充]`\n")
    L.append(f"- 网元名/ID、单盘/槽位、线路号、{code} 告警上报与处理时间线、已执行步骤及结果\n")
    L.append("---\n\n## 8. 附录\n")
    L.append("### 8.1 相关告警速查表\n")
    rel = subs.get("相关告警", "").strip()
    if rel:
        L.append(f"| 告警 | 关系 |\n|------|------|\n| {rel[:80]} | 手册原文 |\n")
    else:
        L.append("| — | 手册未列伴随告警 | — |\n")
    L.append("### 8.2 引用文档\n")
    L.append(f"- **知识库笔记**：[[{code}]]（{chapter} / p{e['page']}，{src_manuals}）")
    # 多码合并 SOP 取首码页 (与 fw_flow_gen page_key(meta.alarms[0]) 对齐;
    # SCK_LOS/SCLK_LOS 等斜杠名曾写出不存在的页名致 flow_pages 落空, 2026-08-28 批次3)
    page_code = code.split("/")[0].strip()
    L.append(f"- **流程图页面**：`FW-{page_code}-主流程`（FonsWeaver告警性能知识库/05-流程图/FonsWeaver告警处理流程图集.drawio）\n")
    risks = [(f"4-{chr(65+i)}", s_[1]) for i, s_ in enumerate(main_steps) if _risk_hit(s_[1])]
    L.append("### 8.3 高危操作清单\n")
    if risks:
        for sid, c in risks:
            L.append(f"- {re.split(r'[。；]', c)[0][:40]}…（步骤 {sid}）")
    else:
        L.append("- 本告警处理无高危操作（手册原文未涉及更换/环回/拔插）。")
    L.append("")
    return "\n".join(L)


def safe_name(code, cn):
    n = re.sub(r"[\\/:*?\"<>|]", "_", f"SOP-{code}-{cn}" if cn else f"SOP-{code}")
    n = n[:80]
    # 双库同名遮蔽防护: 与 OTN SOP 同名时加 -FW, 否则 load_sop 永远先命中 OTN 版,
    # FW 版图 (内容不同) 在 Web 链路不可达 (2026-08-16 审计: LASER_TF / MS_AIS)
    otn_md = _ROOT / "OTN告警性能知识库/06-告警处理流程SOP" / (n + ".md")
    if otn_md.exists():
        n += "-FW"
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default=None, help="只生成指定代码 (逗号分隔, 调试)")
    args = ap.parse_args()

    data = json.loads((_ROOT / "_kb_data_fw.json").read_text(encoding="utf-8"))
    set_xref_enum_names({e["name"] for e in data["alarm_entries"]})   # 阶段F引用目标=FW本库告警名
    alarms = [e for e in data["alarm_entries"]
              if len(e["subsections"].get("处理步骤", "")) > 10]   # 有处理步骤才可 SOP 化
    if args.only:
        want = set(args.only.split(","))
        alarms = [e for e in alarms if e["name"] in want]
    if args.limit:
        alarms = alarms[:args.limit]

    _SOP_DIR.mkdir(parents=True, exist_ok=True)
    for old in _SOP_DIR.glob("SOP-*.md"):   # 生成物目录, 重建前清理 (防变体文件名残留)
        old.unlink()
    n = 0
    for e in alarms:
        md = gen_sop(e, data["all_names"])
        out = _SOP_DIR / (safe_name(e["name"], e.get("中文全称") or "") + ".md")
        out.write_text(norm_netop(md) + "\n", encoding="utf-8")
        n += 1
    skipped = len(data["alarm_entries"]) - len([e for e in data["alarm_entries"]
                                                if len(e["subsections"].get("处理步骤", "")) > 10])
    print(f"生成 SOP: {n} 份 → {_SOP_DIR}")
    print(f"跳过 (手册无处理步骤): {skipped} 个")


if __name__ == "__main__":
    main()
