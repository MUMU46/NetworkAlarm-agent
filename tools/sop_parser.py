#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_parser.py — 将模板化的告警 SOP (markdown) 解析为步骤图 JSON。

目的: 方案 B「网管告警智能向导」可行性验证——SOP 高度模板化(0~8 节 + 步骤 4-X +
子流程表格), 本解析器把「步骤 + 判断标准分支」抽取为可路由的步骤图。

输出 schema (每份 SOP 一个 JSON):
{
  "meta":    {sop_id, alarms[], title, severity, source, flow_pages[]}
  "entry":   {confirm, routing[], record[]}        # 第 3 节: 定位与第一分叉
  "steps":   [{id, title, position[], risk, source, escalate,
               actions[], criteria, branches[{if, to[]}], tables[][]}]
  "subflows":{id: {title, position[], risk, source, rows[{no, position[], action, branch}]}}
  "escalate":{condition, handoff[]}                # 第 7 节
  "verification": []                               # 第 6 节
}
分支去向归一化: 步骤 4-X / 子流程 4-X-N → id; 结束→END_OK; 无需处理→END_NOP;
下一步→NEXT; 联系售后/升级兜底→END_ESCALATE; 无法归一 → "?"(计入人工修整清单)。

用法: python3 sop_parser.py <SOP文件...> [-o 输出目录]
"""

import argparse
import json
import re
from pathlib import Path

ARROW = "→"
# 步骤/子流程头: #3~#5 级, 「步骤/子流程」关键字可选(如「#### 4-A-1」),
# 冒号可选(组标题如「### 4-B 对端定位」); id 允许小写字母/CJK 后缀
STEP_RE = re.compile(r"^#{3,5}\s*(变体)?(步骤|子流程)?\s*([0-9]+[-'][A-Z0-9'a-z\u4e00-\u9fff-]+)\s*[:：]?\s*(.*)$")
SUBHDR_RE = re.compile(r"^###\s+(\d+\.\d+)\s+(.*)$")
SEC_RE = re.compile(r"^##\s+(\d+)\.\s*(.*)$")
POS_RE = re.compile(r"【([^】]+)】")
BACKTICK_RE = re.compile(r"`([^`\n]{1,80})`")
BRACKET_RE = re.compile(r"「([^」]+)」")
# 步骤引用: 「步骤 4-X」「子流程 4-X」「4-X」「**4-X**」; 组1=关键字(可选), 组2=id
REF_RE = re.compile(r"(?:(步骤|子流程)\s*)?\*{0,2}([0-9]+[-'][A-Z0-9'a-z\u4e00-\u9fff-]+)\*{0,2}")
RANGE_RE = re.compile(r"(?:(步骤|子流程)\s*)?\*{0,2}([0-9]+-[A-Z0-9'a-z\u4e00-\u9fff]+)\*{0,2}\s*~\s*\*{0,2}([0-9]+-[A-Z0-9'a-z\u4e00-\u9fff]+)\*{0,2}")
# 裸引用(无「步骤/子流程」关键字)的前置禁止上下文: 表/图/章/原文 (如「表 6-15」「原文 5-6」)
BAD_PREFIX_RE = re.compile(r"(?:[表图章]|原文)\s*$")
# 判断标准/分支等标签行: 兼容 `- 标签：` 与 `- **标签**：` 两种写法
# 2026-08-27: 标签词与冒号间允许一个括注 (「操作内容（原文分两级…）：」「分支（严格按原文措辞）：」),
# 此前整组标签行连同其缩进子项被当孤儿正文丢弃 → 引擎零操作卡 (OTN 9 份 SOP 10 行)
BULLET_RE = re.compile(r"^-\s*\*{0,2}(操作位置|操作内容|判断标准|分支|流程图对应)\*{0,2}(?:（[^）]*）)?\s*[:：]\s*(.*)$")


def find_refs(text):
    """提取文本中的步骤/子流程引用 id (带范围展开); 过滤「表 6-15」「原文 5-6」类误报。"""
    ranges, ids = [], []
    for m in RANGE_RE.finditer(text):
        pre = text[max(0, m.start() - 4):m.start()]
        if not m.group(1) and BAD_PREFIX_RE.search(pre):
            continue
        ranges.append(m)
        ids += expand_range(m.group(2), m.group(3))
    for m in REF_RE.finditer(text):
        if any(r.start() <= m.start() < r.end() for r in ranges):
            continue
        pre = text[max(0, m.start() - 4):m.start()]
        if not m.group(1) and BAD_PREFIX_RE.search(pre):
            continue
        ids.append(m.group(2))
    seen, out = set(), []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out

TERMINALS = {"END_OK", "END_NOP", "END_ESCALATE", "NEXT", "VERIFY", "SECTION5", "?"}
ESC_WORDS = ("售后", "升级兜底", "烽火通信", "线路工程人员")
WIKI_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")

# 告警级别受控词表 (P1 数据治理: severity 必须可枚举, 供按级别过滤/排序)
SEVERITY_ORDER = ("紧急", "主要", "次要", "提示")
SEVERITY_ALIASES = {"重要": "主要"}   # 电信惯例: 重要告警(major) ≡ 主要告警
# CiTRANS600 D05 特有级别值 (属性表原印, CARD_ABSENT 等 4 条; 2026-08-27 收编进受控词表)
SEVERITY_ORDER += ("通信中断",)
SEVERITY_UNKNOWN = "未标注"


def _fork_cond_trim(cond, limit=80):
    """3.2 分叉判词边界感知截断 (OTN 走查 M3: GFP_CSF/OPU_CSF/FDI 在 80 字硬截
    切进 [[link]] 中段)。[[ ]] 跨截点时延至闭合; 引号/括号同理; 句读回退。"""
    if len(cond) <= limit:
        return cond
    win = cond[:limit]
    m = re.search(r"\[\[[^\]]*$", win)
    if m:
        end = cond.find("]]", limit)
        if end != -1 and end + 2 <= limit + 40:
            return cond[:end + 2]
        return win[: m.start()].rstrip(" /，,")
    for opener, closer in ("“", "”"), ("（", "）"):
        if opener in win and closer not in win:
            end = cond.find(closer, limit)
            if end != -1 and end + 1 <= limit + 20:
                return cond[:end + 1]
            return cond[:win.index(opener)].rstrip(" ，,")
    cut = limit
    for mm in re.finditer(r"[。，；、/]", win):
        if mm.end() >= limit - 16:
            cut = mm.end()
            break
    return win[:cut]


def normalize_severity(raw):
    """自由文本告警级别 → 受控词表 (词表命中优先, 再别名映射; 无则 未标注)。"""
    if not raw:
        return SEVERITY_UNKNOWN
    for lv in SEVERITY_ORDER:
        if lv in raw:
            return lv
    for alias, lv in SEVERITY_ALIASES.items():
        if alias in raw:
            return lv
    return SEVERITY_UNKNOWN


def filter_flow_pages(tokens, known_pages):
    """流程图页 token 白名单过滤 (P1): 无白名单时原样返回 (向后兼容);
    有白名单时只保留与已知页名完全一致的 token, 剔除节点文字/描述性短语。"""
    if known_pages is None:
        return tokens
    return [t for t in tokens if t in known_pages]


def expand_range(lo, hi):
    """4-A~4-C -> [4-A,4-B,4-C]; 4-1~4-3 -> [4-1,4-2,4-3]."""
    pl, sl = lo.rsplit("-", 1)
    ph, sh = hi.rsplit("-", 1)
    if pl != ph:
        return []
    if sl.isdigit() and sh.isdigit():
        return [f"{pl}-{n}" for n in range(int(sl), int(sh) + 1)]
    if sl.isalpha() and sh.isalpha() and len(sl) == len(sh) == 1:
        return [f"{pl}-{chr(c)}" for c in range(ord(sl), ord(sh) + 1)]
    return []


def normalize_targets(text):
    """从一段去向文本中提取归一化 id 列表; 无法解析返回 None。
    步骤引用在全文(含括号)上扫描; 终态词只在去括号后的主句上判断。"""
    main = re.sub(r"[（(][^)）]*[)）]", " ", text).strip().rstrip("。")
    if not text.strip():
        return None
    if "结束" in main and not find_refs(main) and "未" not in main:
        return ["END_OK"]
    if "无需处理" in main and not find_refs(main):
        return ["END_NOP"]
    if main == "下一步":
        return ["NEXT"]
    if any(w in main for w in ESC_WORDS) and not find_refs(main):
        return ["END_ESCALATE"]
    if ("第 6 节" in main or "第6节" in main) and not find_refs(main):
        return ["VERIFY"]
    if ("第 5 节" in main or "第5节" in main) and not find_refs(main):
        return ["SECTION5"]
    if ("第 7 节" in main or "第7节" in main) and not find_refs(main):
        return ["END_ESCALATE"]
    return find_refs(text) or None


def split_clauses(text):
    """括号感知分句: 按 ；/;/换行 拆条 (括号内的分隔符不拆)。"""
    out, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch in "（(":
            depth += 1
        elif ch in "）)":
            depth = max(0, depth - 1)
        elif depth == 0 and (ch in ";；" or ch == "\n"):
            c = text[start:i].strip().rstrip("。").strip().lstrip("-* 0123456789.、 ").strip()
            if c:
                out.append(c)
            start = i + 1
    c = text[start:].strip().rstrip("。").strip().lstrip("-* 0123456789.、 ").strip()
    if c:
        out.append(c)
    return out


def _extract_fallback(tgt):
    """动作型分支里的回检去向:「…更换…执行后回检 OTU_LOF 是否消除（仍存在 → 第 7 节 升级兜底）」
    → ['END_ESCALATE']。动作分支回检「否」的去向由原文指定, 不得丢失成 next_of 顺序推进
    (2026-08-21: OTU_LOF 4-D 换盘后仍存在被误路由到多波 4-E 的根因)。"""
    for m in re.finditer(r"（\s*仍存在\s*(?:→|➔|：|:)\s*([^）]+?)）|仍存在\s*(?:→|➔)\s*([^。；;！]+)", tgt):
        g = (m.group(1) or m.group(2) or "").strip().rstrip("。")
        if not g:
            continue
        to = normalize_targets(g)
        if to:
            return to
        m2 = re.search(r"第\s*(\d+)\s*节", g)
        if m2:
            sec = {"5": ["SECTION5"], "6": ["VERIFY"], "7": ["END_ESCALATE"]}.get(m2.group(1))
            if sec:
                return sec
        if re.search(r"结束|消除", g):
            return ["END_OK"]
        if re.search(r"售后|升级", g):
            return ["END_ESCALATE"]
        if re.search(r"无需处理", g):
            return ["END_NOP"]
    return None


def parse_branches(text):
    """解析「分支」标签文本(路由语义, 严格): 每句 if → to[] / to_sop[] / action。
    「条件→动作→去向」多段箭头链: 动作段(无步骤引用)折入条件标签, 末段为去向——
    动作保持对操作者可见, 不再被裸跳转吞掉 (2026-08-17 复审修复)。"""
    branches, unresolved = [], []
    ACT_FOLD = re.compile(r"更换|排除|清洁|调整|修改|拔插|插拔|撤销|取消|解除|重接|复位|切换|核对|清理|设置")
    for clause in split_clauses(text):
        cond, _, tgt = clause.partition(ARROW) if ARROW in clause else (clause, "", "")
        if ARROW in tgt:
            parts = tgt.split(ARROW)
            for k in range(len(parts) - 1, 0, -1):
                tail = ARROW.join(parts[k:])
                mid = ARROW.join(parts[:k])
                # 末段以闭括号收尾 = 括注内续写(如「…回检（仍存在 → 第 7 节）」), 属 action-ask 句, 不折叠
                if normalize_targets(tail) and not find_refs(mid) and ACT_FOLD.search(mid) \
                        and not re.search(r"）\s*。?\s*$", tail):
                    brief = re.sub(r"[*`]|（高危）", "", mid).strip(" ，；;：:。")[:44]
                    cond = f"{cond}（{brief}）" if cond else brief
                    tgt = tail
                    break
        cond = cond.replace("**", "").strip().lstrip("-* ").strip("* ").strip()
        to_sop = []
        for l in WIKI_RE.findall(tgt + " " + clause):
            if l not in to_sop:
                to_sop.append(l)
        to = normalize_targets(tgt) if tgt.strip() else None
        if to is None:
            # 去向在整条里找 (如「存在 → 优先处理（步骤 4-A/4-C/4-D）」)
            to = normalize_targets(clause)
        # 2026-08-21: 「动作 + 回检（仍存在 → X）」形态 → action 分支带 fallback, 不裸 goto 吞动作/回检
        # (OTU_LOF 4-C 换对端盘后回检仍存在 → 4-D; 裸 goto 会把「更换对端盘」动作丢掉)
        if to is not None and tgt.strip() and ACT_FOLD.search(tgt) \
                and re.search(r"（\s*仍存在\s*[→➔]|回检", tgt) \
                and not re.search(r"^\s*步骤\s*[\w-]+", tgt.strip()):
            fb = _extract_fallback(tgt)
            branches.append({"if": cond, "action": tgt.strip(), "to": [],
                             "to_sop": [], "fallback": fb})
            continue
        if to is not None:
            branches.append({"if": cond, "to": to, "to_sop": to_sop})
        elif to_sop:
            branches.append({"if": cond, "to": [], "to_sop": to_sop})
        elif tgt.strip():
            # 有箭头但去向是动作描述 (如「不一致 → 配置为一致」): 执行动作后回检
            fallback = _extract_fallback(tgt)
            if fallback is None and re.search(r"仍存在\s*(?:→|➔)\s*(?:第\s*\d+\s*节|步骤|结束|升级|售后)", tgt):
                # 回检去向句式存在但未解析出目标 → 构建期暴露 (防 next_of 顺序误路由)
                unresolved.append(f"action 回检去向未解析: {tgt.strip()[:44]}")
            branches.append({"if": cond, "action": tgt.strip(), "to": [],
                             "to_sop": [], "fallback": fallback})
        else:
            # 无箭头: 检查点/终态句 (如「进入第 7 节升级与兜底」「更换后回检 X」)
            to = normalize_targets(clause)
            if to is not None:
                branches.append({"if": cond or clause, "to": to, "to_sop": to_sop})
            else:
                branches.append({"if": cond or clause, "yn": True, "to": ["NEXT"], "to_sop": to_sop})
    # 2026-08-22 P2: 同 cond 同去向/同动作的全等分支去重——链式尾部(「先4-X → 回检 → 仍存在 → 4-Y」)
    # 写在多个现象分支后会展开出重复项(ODU_LOF/ODU_LOM 4-E-A), 双向环回各自带同尾分支
    # (OSC_BER 4-B-1) 同理; 引擎曾渲染成两个一模一样的选项(全分支审计「同step重复cond」类)。
    # 仅去全等项(含 fallback/action), 条件相同去向不同的一律保留(语义需人工甄别)。
    _seen, _uniq = set(), []
    for b in branches:
        key = (b.get("if"), tuple(b.get("to") or []), tuple(b.get("to_sop") or []),
               b.get("action"), tuple(b.get("fallback") or []), bool(b.get("yn")))
        if key in _seen:
            continue
        _seen.add(key)
        _uniq.append(b)
    return _uniq, unresolved


def parse_criteria(text):
    """解析「判断标准」标签文本(检查点语义): 疑问/观察句 → yn 检查点;
    若意外含箭头则退回严格分支解析。"""
    if ARROW in text:
        return parse_branches(text)[0]
    return [{"if": c, "yn": True, "to": ["NEXT"], "to_sop": []} for c in split_clauses(text)]


def parse_frontmatter(lines):
    """提取 告警代码 字段的全部代码: 主体按斜杠/空白拆词, 括号内变体独立提取
    (如「X（A/B 变体）」「X (Y)」); 「等/大类」示例型主体跳过。"""
    codes = []
    for ln in lines:
        if ":" in ln and ln.partition(":")[0].strip() == "告警代码":
            val = ln.partition(":")[2].strip()
            if "等" not in val and "大类" not in val:
                body = re.sub(r"[（(][^)）]*[）)]", " ", val)
                for tok in re.split(r"[/\s]+", body):
                    # 「X_W/E」方向变体简写 (2026-08-28 CT 复核): 斜杠后单字母
                    # E/W 不是独立告警码 —— 展开为前码方向尾缀 (RING_FORCE_SW_W/E
                    # → RING_FORCE_SW_W + RING_FORCE_SW_E), 否则索引混入垃圾码
                    # 「E」且东向告警在向导中无法路由
                    if re.fullmatch(r"[EWe w]", tok) and codes and "_" in codes[-1]:
                        stem, _, suf = codes[-1].rpartition("_")
                        cand = f"{stem}_{tok.upper()}"
                        if suf in ("W", "E") and cand not in codes:
                            codes.append(cand)
                        continue
                    # 允许全角 ～ 范围记号 (手册原码记法如 MON1~6);
                    # 2026-08-27 增补两种高特异形态: 连字符码 (CT MON1-n)、
                    # 「前缀_中文」家族名码 (CT M_系列主备不同步告警, 手册原文即中文名)
                    if (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_\-*～]*", tok)
                            or re.fullmatch(r"[A-Za-z][A-Za-z0-9]*_[\u4e00-\u9fff]+", tok)) \
                            and tok not in codes:
                        codes.append(tok)
            for m in re.finditer(r"[（(]([^)）]*)[）)]", val):
                if "模块" in m.group(1) or "流程图" in m.group(1):
                    continue
                for v in re.findall(r"[A-Za-z][A-Za-z0-9_*～]*", m.group(1)):
                    if v not in codes:
                        codes.append(v)
            break
    return codes


def parse_header(header):
    positions = POS_RE.findall(header)
    risk = any("高危" in p for p in positions)
    src_m = re.search(r"`(\[[^`]*\])`\s*$", header)
    source = src_m.group(1) if src_m else None
    title = POS_RE.sub("", header)
    title = re.sub(r"`\[[^`]*\]`\s*$", "", title)
    return title.strip().strip("：:").strip(), [p.replace("·高危", "") for p in positions], risk, source


def parse_blocks(body_lines):
    """按步骤/子流程头切块 (兼容 #3/#4 两级与「子流程」块内嵌「步骤」), 返回 flat 块列表。"""
    blocks, cur = [], None
    for ln in body_lines:
        m = STEP_RE.match(ln)
        if m:
            if cur:
                blocks.append(cur)
            cur = ("subflow" if m.group(2) == "子流程" else "step",
                   m.group(3), m.group(4), [])
        elif cur:
            cur[3].append(ln)
        elif ln.strip() and not ln.startswith("---"):
            pass  # 步骤区外正文(如引言)忽略
    if cur:
        blocks.append(cur)
    return blocks


def parse_step(step_id, header, lines, known_pages=None):
    title, positions, risk, source = parse_header(header)
    step = {"id": step_id, "title": title, "position": positions, "risk": risk,
            "source": source, "escalate": "升级兜底" in header or "升级兜底" in title,
            "actions": [], "criteria": [], "branches": [], "tables": []}
    unresolved = []
    # 收集「标签行 + 其缩进子项」分组
    groups, cur_head, cur_subs = [], None, []
    for ln in lines:
        if ln.startswith("---"):
            break
        if ln.startswith("|"):
            cells = [c.strip().replace("\x00", "|") for c in ln.strip().strip("|").replace("\\|", "\x00").split("|")]
            if cells and any(c and not re.fullmatch(r"[-: ]+", c) for c in cells):
                if cur_head:
                    cur_subs.append(ln)
                else:
                    step["tables"].append(cells)
            continue
        if BULLET_RE.match(ln) or ln.startswith("- **"):
            if cur_head:
                groups.append((cur_head, cur_subs))
            cur_head, cur_subs = ln, []
            continue
        if re.match(r"^(\s{2,}\S|\s+\*\*)", ln):
            cur_subs.append(ln.strip())
    if cur_head:
        groups.append((cur_head, cur_subs))

    flow_pages = []
    for head, subs in groups:
        m = BULLET_RE.match(head)
        full = "\n".join(subs)
        if not m:
            step["actions"].append(head)
            step["actions"] += subs
            continue
        label, val = m.group(1), m.group(2).strip()
        if label == "操作位置":
            if "高危" in val:  # 高危标注写在操作位置值行的 (电源族模板)
                step["risk"] = True
            continue
        elif label == "操作内容":
            if val:  # 标签词带括注无同行值 (「操作内容（按序执行）：」) 不产空动作条目
                step["actions"].append(val)
            step["actions"] += [s.replace("\\n", " ") for s in subs]
        elif label == "判断标准":
            text = val + ("\n" + full if full else "")
            step["criteria"].append(text)
            step["branches"] += parse_criteria(text)
        elif label == "分支":
            text = val + ("\n" + full if full else "")
            brs, unres = parse_branches(text)
            step["branches"] += brs
            unresolved += unres
        elif label == "流程图对应":
            flow_pages += filter_flow_pages(
                BACKTICK_RE.findall(val + " " + full) + BRACKET_RE.findall(val + " " + full),
                known_pages)
    # 容器/编排步兜底 (2026-08-27): 分层写法「### 步骤 4-A」本步只有引语 (子步 #### 4-A-1
    # 各带标签行), 或「单盘脱管排查」类编排步正文为自由要点 —— 无任何标签行时此前整段
    # 丢弃, 引擎渲染零上下文空卡 (RLOS 4-A 样板)。孤儿正文先即位为操作内容 (打 _prose
    # 标记), parse_sop 后处理再分型: 有子步=纯分组头 (回空, 引擎组直通+横幅), 无子步=保留。
    if not step["actions"] and not step["criteria"] and not step["branches"]:
        prose = []
        for ln in lines:
            s = ln.strip()
            if not s or s == "---" or ln.startswith("|"):
                continue
            if BULLET_RE.match(ln) or ln.startswith("- **"):
                continue
            prose.append(re.sub(r"^-\s+", "", s.lstrip("> ").strip()))
        prose = [p for p in prose if p]
        if prose:
            step["actions"] = prose
            step["_prose"] = True

    # 无判断标准/分支标签时, 从操作内容里找含步骤目标的箭头句 (如 OSNR 4-2)。
    # 孤儿正文 (自由要点/引语) 不参与: 散文里的箭头是叙述 (通用链/差异说明),
    # 按路由硬解必误派生 (实测「→售后」被归一 END_ESCALATE / [[CC]] 被当成跨SOP跳转)
    if not step["branches"] and not step.get("_prose"):
        for ln2 in step["actions"]:
            if ARROW in ln2 and normalize_targets(ln2):
                brs, _ = parse_branches(ln2)
                step["branches"] += brs
    return step, flow_pages, unresolved


def parse_subflow(sub_id, header, lines):
    title, positions, risk, source = parse_header(header)
    rows = []
    for ln in lines:
        if ln.startswith("|") and not re.match(r"^\|[\s\-:|]+$", ln):
            cells = [c.strip().replace("\x00", "|") for c in ln.strip().strip("|").replace("\\|", "\x00").split("|")]
            if len(cells) >= 3 and cells[0].isdigit():
                # 5+ 列表 (如伴随告警表「#|位置|伴随告警|判定|分支」): 中间列并入操作内容,
                # 末列为分支 —— 此前固定取 cells[3] 当分支, 真分支列被静默丢弃
                # (AU_LOP 伴随表 42 行路由全灭, 2026-08-30 LOC 走查 #12 同型暴露)
                action = "；".join(c for c in cells[2:-1] if c) if len(cells) > 4 else cells[2]
                rows.append({"no": cells[0], "position": POS_RE.findall(cells[1]),
                             "action": action, "branch": cells[-1] if len(cells) > 3 else ""})
        elif ln.startswith("> 来源"):
            m = re.search(r"来源[:：]\s*(.*)", ln)
            if m:
                source = m.group(1).strip()
    return {"id": sub_id, "title": title, "position": positions, "risk": risk,
            "source": source, "rows": rows}, []


ROUTING_TERMS = ("END_OK", "END_NOP", "END_ESCALATE", "VERIFY", "SECTION5")


def parse_routing_opts(entry, steps, subflows):
    """3.2 第一分叉表 → [{cond, to}] (去向可归一且目标存在才收; 表头行跳过)。
    「第 4 节」= 默认入口 (首个 4-* 步骤)。供引擎渲染首问分叉, 解析失败的行仅作展示。"""
    ids = {st["id"] for st in steps} | set(subflows)
    first_step = next((st["id"] for st in steps if st["id"].startswith("4")), None)
    opts, seen = [], set()
    for row in entry.get("routing", []):
        if isinstance(row, str):
            if ARROW not in row:
                continue
            head, _, tgt_text = row.partition(ARROW)
            cond_cells = [head]
        else:
            if len(row) < 2:
                continue
            if row[-1].strip(" *") == "去向" or (len(row) == 3 and row[0].strip(" *") == "现象" and row[1].strip(" *") == "判定"):
                continue  # 表头
            cond_cells, tgt_text = row[:-1], row[-1]
        cond = " / ".join(re.sub(r"\*\*", "", str(c)).strip() for c in cond_cells if str(c).strip(" -*"))
        cond = cond.strip(" /-")
        if not cond or len(cond) < 2:
            continue
        t = None
        to = normalize_targets(tgt_text) or []
        if to and (to[0] in ids or to[0] in ROUTING_TERMS):
            t = to[0]          # 显式步骤/终态引用优先 (如「第 4 节 步骤 4-B」)
        elif not to and re.search(r"第\s*4\s*节", tgt_text):
            t = first_step     # 仅「第 4 节」无显式目标 = 默认入口
        if t and (cond, t) not in seen:
            seen.add((cond, t))
            opts.append({"cond": _fork_cond_trim(cond), "to": t})
    return opts


def parse_sop(path, known_pages=None):
    """SOP markdown → 步骤图。known_pages: 合法流程图页名集合 (白名单过滤 flow_pages)。"""
    text = Path(path).read_text(encoding="utf-8")
    lines = text.split("\n")
    # frontmatter
    fm_lines = []
    if lines and lines[0].strip() == "---":
        for ln in lines[1:]:
            if ln.strip() == "---":
                break
            fm_lines.append(ln)
    alarms = parse_frontmatter(fm_lines)
    fm = {}
    for ln in fm_lines:
        if ":" in ln:
            k, _, v = ln.partition(":")
            fm[k.strip()] = v.strip()

    # 分节
    sections = {}
    cur = "head"
    for ln in lines:
        m = SEC_RE.match(ln)
        if m:
            cur = m.group(1)
            sections[cur] = []
        elif cur != "head":
            sections[cur].append(ln)

    # 第 3 节: 定位与第一分叉
    entry = {"confirm": "", "routing": [], "record": []}
    sub = None
    for ln in sections.get("3", []):
        m = SUBHDR_RE.match(ln)
        if m:
            # 编号入 sub: 「3.2」数字匹配此前从未生效 (group 只留标题), 全库靠
            # 「分叉」等关键词兜底; 无关键词标题 (如 GID_MISMATCH「瞬态告警排除」)
            # 的 3.2 分叉表会静默丢失。编号+标题同时保留, 两类匹配都可用。
            sub = m.group(1) + " " + m.group(2)
            continue
        s = ln.strip()
        if not s or s.startswith("---"):
            continue
        # 语义关键词优先, 3.2 编号仅对「分叉表格」兜底:
        # 修复前 SUBHDR_RE 只留标题, 「3.2」数字匹配从未生效, 全库靠「分叉」关键词;
        # 个别 SOP 编号与语义错位 (CRC_ERR「3.2 记录上报位置」/RLOS 3.3 是小节体),
        # 故关键词分支永远在前, 3.2 兜底放最后且只收表格行 —— 既让 GID_MISMATCH
        # 「瞬态告警排除」首问表不再静默丢失, 又不扰动编号错位的既有归属。
        if sub and ("确认" in sub or "定位" in sub):
            if s.startswith("-"):
                entry["confirm"] += s.lstrip("- ").rstrip() + "\n"
            elif not s.startswith("|"):
                entry["confirm"] += s + "\n"
        elif sub and "分叉" in sub:
            if s.startswith("|"):
                cells = [c.strip().replace("\x00", "|") for c in s.strip().strip("|").replace("\\|", "\x00").split("|")]
                if any(c and not re.fullmatch(r"[-: ]+", c) for c in cells):  # 跳过分隔行
                    entry["routing"].append(cells)
            elif s.startswith("-"):
                entry["routing"].append(s.lstrip("- ").rstrip())
        elif sub and "记录" in sub:
            if s.startswith("-"):
                entry["record"].append(re.sub(r"^- \[[ xX]\]\s*", "", s).rstrip())
        elif sub and "3.2" in sub:
            if s.startswith("|"):
                cells = [c.strip().replace("\x00", "|") for c in s.strip().strip("|").replace("\\|", "\x00").split("|")]
                if any(c and not re.fullmatch(r"[-: ]+", c) for c in cells):  # 跳过分隔行
                    entry["routing"].append(cells)
    entry["confirm"] = entry["confirm"].strip()

    # 第 4 节: 步骤 + 子流程
    steps, subflows, unresolved = [], {}, []
    flow_pages = set()
    for btype, bid, header, blines in parse_blocks(sections.get("4", [])):
        if btype == "step":
            st, fps, unres = parse_step(bid, header, blines, known_pages)
            steps.append(st)
            flow_pages |= set(fps)
            unresolved += unres
        else:
            sf, unres = parse_subflow(bid, header, blines)
            subflows[bid] = sf
            unresolved += unres

    # 孤儿正文分型 (2026-08-27, 配合 parse_step 的 _prose): 无标签行且有直接子步
    # (4-A → 4-A-1) 且未派生分支 → 纯分组头, 回空后引擎走组直通, 不再渲染零上下文
    # 空卡; 叶子编排步 (无子步) 与派生出分支的路由步保留正文 (回空带分支步=G1 空壳)。
    _ids = {st["id"] for st in steps}
    for st in steps:
        if st.pop("_prose", None) and not st["branches"] and any(
                i != st["id"] and i.startswith(st["id"] + "-")
                and "-" not in i[len(st["id"]) + 1:] for i in _ids):
            st["actions"] = []

    # 第 8 节「流程图页面」引用 (FW SOP 8.2 回填形式; OTN 同样兼容), 同走白名单过滤
    for ln in sections.get("8", []):
        if "流程图页面" in ln:
            flow_pages |= set(filter_flow_pages(BACKTICK_RE.findall(ln), known_pages))

    # 3.2 第一分叉 → 可路由选项 (引擎首问)
    entry["routing_opts"] = parse_routing_opts(entry, steps, subflows)

    # 第 5 节: 旁路排查文本 (SECTION5 终态的内容)
    side_paths = "".join(s for s in sections.get("5", []) if s.strip() and not s.startswith("---"))

    # 第 6 节: 验证清单; 第 7 节: 升级兜底
    verification = [s.lstrip("- [ ] ").rstrip() for s in sections.get("6", [])
                    if s.strip().startswith("- [ ]")]
    escalate = {"condition": "", "handoff": []}
    zone = None          # 7.1 升级条件 / 7.2 交付清单 小节归属 (None=无小节标题平铺)
    for ln in sections.get("7", []):
        s = ln.strip()
        if s.startswith("###"):
            # 2026-09-03 P4: 节标题行不进 condition —— 「7.1 升级条件」标题曾整行混入,
            # 报告升级条件栏显示无语义的节号+标题; 改为 7.1 之下的正文行整段收
            # 2026-09-13 审计裁决: 7.1 内的「- 」列表项是升级条件本体 (GFP_FDI 等
            # 13 份「满足任一即联系售后：」+条件列表), 曾被 elif 误收进 handoff,
            # 冒号后条件全部丢失 → 按 7.1/7.2 小节 zone 归属分流
            if s.startswith("### 7.1"):
                zone = "cond"
            elif s.startswith("### 7.2"):
                zone = "hand"
            continue
        if not s or s.startswith("---"):
            continue
        if zone == "cond":
            escalate["condition"] += (s[2:].rstrip() if s.startswith("- ") else s) + "\n"
        elif zone == "hand":
            if s.startswith("- "):
                escalate["handoff"].append(s[2:].rstrip())
        elif "仍存在" in s and "售后" in s:
            escalate["condition"] += s + "\n"
        elif s.startswith("- "):
            escalate["handoff"].append(s[2:].rstrip())
    escalate["condition"] = escalate["condition"].strip()
    if not escalate["condition"]:
        # 兜底: 无独立第 7 节的 SOP (升级兜底嵌在分支里), 回填 END_ESCALATE 分支条件
        esc_ifs = []
        for st in steps:
            for br in st["branches"]:
                if "END_ESCALATE" in br["to"] and br.get("if"):
                    esc_ifs.append(f"{st['id']} 分支: {br['if']}")
        if esc_ifs:
            escalate["condition"] = "；".join(esc_ifs) + " → 联系烽火通信售后维护工程师"

    # 第 8 节: 速查/高危清单不结构化, 保留行数
    appdx_lines = len([s for s in sections.get("8", []) if s.strip() and not s.startswith("---")])

    # 分支目标校验
    known = {st["id"] for st in steps} | set(subflows) | TERMINALS
    bad = []
    for st in steps:
        for br in st["branches"]:
            for t in br["to"]:
                if t not in known:
                    bad.append(f"{st['id']} → {t}")

    # 步骤 id 冲突: ①步骤间 id 重复 ②步骤∩子流程同名 (引擎 _goto 步骤优先遮蔽子流程/重复步骤,
    # 2026-08-21 根因改造; FEC_D_SD/LOS 曾出现两个「4-E」: 单波末步与多波入口撞 id)
    # 冲突清单写入 stats.same_id_conflicts, 由 sop_graph_build 计入硬性失败门禁
    step_ids = [st["id"] for st in steps]
    dup_steps = sorted({i for i in step_ids if step_ids.count(i) > 1})
    conflicts = sorted(dup_steps + [i for i in set(step_ids) & set(subflows)])

    # 步骤内同条件不同去向 → 歧义 (向导选项剥离步骤号后用户无法区分, 2026-08-21):
    # 写入 stats.ambiguous_branches, 由 sop_graph_build 计入硬性失败门禁
    amb = []
    for st in steps:
        seen = {}
        for b in st["branches"]:
            if b.get("yn") or not b.get("to"):
                continue
            cond = (b.get("if") or "").strip()
            if not cond:
                continue
            to = tuple(sorted(b["to"]))
            if cond in seen and seen[cond] != to:
                amb.append(f"{st['id']}: {cond[:30]}")
            seen[cond] = to
    return {
        "meta": {
            "sop_id": Path(path).stem,
            "alarms": alarms,
            "title": fm.get("告警名称", ""),
            "severity": normalize_severity(fm.get("告警级别", "")),
            "severity_raw": fm.get("告警级别", ""),
            "source": fm.get("源文档章节", ""),
            "flow_pages": sorted(flow_pages),
        },
        "entry": entry,
        "steps": steps,
        "subflows": subflows,
        "escalate": escalate,
        "verification": verification,
        "side_paths": side_paths,
        "stats": {
            "steps": len(steps), "subflows": len(subflows),
            "table_rows": sum(len(sf["rows"]) for sf in subflows.values()),
            "branches": sum(len(st["branches"]) for st in steps),
            "appendix_lines": appdx_lines,
            "unresolved_clauses": unresolved,
            "dangling_targets": bad,
            "same_id_conflicts": conflicts,
            "ambiguous_branches": amb,
        },
    }


def main():
    ap = argparse.ArgumentParser(description="SOP markdown → 步骤图 JSON (方案B可行性)")
    ap.add_argument("files", nargs="+", help="SOP markdown 文件")
    ap.add_argument("-o", "--outdir", default="/tmp/sop_graph", help="JSON 输出目录")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    total = {"files": 0, "steps": 0, "subflows": 0, "table_rows": 0,
             "branches": 0, "unresolved": 0, "dangling": 0, "escalate_ok": 0,
             "entry_routing_rows": 0}
    for f in args.files:
        g = parse_sop(f)
        st = g["stats"]
        out = outdir / (g["meta"]["sop_id"] + ".json")
        out.write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
        total["files"] += 1
        total["steps"] += st["steps"]
        total["subflows"] += st["subflows"]
        total["table_rows"] += st["table_rows"]
        total["branches"] += st["branches"]
        total["unresolved"] += len(st["unresolved_clauses"])
        total["dangling"] += len(st["dangling_targets"])
        total["escalate_ok"] += 1 if g["escalate"]["condition"] else 0
        total["entry_routing_rows"] += len(g["entry"]["routing"])
        print(f"◆ {g['meta']['sop_id']}")
        print(f"  告警 {len(g['meta']['alarms'])} 个 | 步骤 {st['steps']} | 子流程 {st['subflows']}"
              f"({st['table_rows']} 行) | 分支 {st['branches']} | 流程图页 {len(g['meta']['flow_pages'])}")
        if st["unresolved_clauses"]:
            print(f"  未解析分支句 {len(st['unresolved_clauses'])}: {st['unresolved_clauses'][:3]}")
        if st["dangling_targets"]:
            print(f"  悬空目标: {st['dangling_targets']}")
        print(f"  → {out.name}")
    print("\n[合计]", json.dumps(total, ensure_ascii=False))


if __name__ == "__main__":
    main()
