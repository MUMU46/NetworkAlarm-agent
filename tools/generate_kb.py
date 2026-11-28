#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_kb.py — 从 _kb_data.json 生成完整的 Obsidian 知识库。

读取 build_kb.py 产出的中间数据，生成：
  OTN告警性能知识库/
    ├── README.md
    ├── MOC-首页索引.md
    ├── 00-概述/        (第1,2,3,5章)
    ├── 01-告警信号流/  (第4章)
    ├── 02-告警处理/    (告警笔记, 数量随 PDF 版本)
    ├── 03-性能处理/    (性能笔记, 数量随 PDF 版本)
    ├── 04-附录/        (附录 A-F)
    └── .obsidian/      (vault 配置)

用法: python3 generate_kb.py
"""

import json
import re
import shutil
from pathlib import Path

# 项目根目录 (tools/ 下运行也能定位资料/输出)
_PROJ_ROOT = Path(__file__).resolve().parent.parent
from collections import defaultdict
import fitz

from build_kb import MANUALS  # 手册配置共享 (build_kb.py)

PDF_PATH = str(_PROJ_ROOT / MANUALS["B08"]["pdf"])
DATA_JSON = str(_PROJ_ROOT / "_kb_data.json")
VAULT = _PROJ_ROOT / "OTN告警性能知识库"
SOURCE = MANUALS["B08"]["doc_name"]
CFG = MANUALS["B08"]
MANUAL_KEY = "B08"          # 手册注册键 (MOC/README 页脚文案用; main 按运行手册覆写)

# PDF 批注噪音（B08 批阅戳记混入文本层）：作者+日期戳 / 内嵌版本戳
ANNOT_STAMP_RE = re.compile(r'^[\w.\-]+ \d{4}-\d{2}-\d{2}$')   # 如 "zhangxiaohui 2026-08-13"
VERSION_STAMP_RE = re.compile(r'^手册版本：[A-Z]/\d+$')         # 如 "手册版本：B/08"

# ============================================================
# 加载数据
# ============================================================
def load_data():
    with open(DATA_JSON, encoding="utf-8") as f:
        return json.load(f)

# ============================================================
# 文本处理
# ============================================================
def safe_filename(name):
    return re.sub(r'[\\/:*?"<>|]', '_', name).strip()

def clean_body(text):
    """清理正文：去多余空行、整理列表标记、整理 PDF 提取的编号"""
    if not text:
        return ""
    lines = text.split('\n')
    out = []
    prev_empty = False
    # 合并 PDF 提取中 "1." 独占一行、下一行是内容的情况 -> "1. 内容"
    merged = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        # 匹配 "数字." 独占一行，下一行非空且不是另一个编号
        if re.match(r'^\d+\.$', s) and i + 1 < len(lines) and lines[i+1].strip():
            merged.append(f"{s} {lines[i+1].strip()}")
            i += 2
            continue
        merged.append(ln)
        i += 1
    lines = merged

    for ln in lines:
        s = ln.strip()
        if not s:
            if not prev_empty:
                out.append("")
            prev_empty = True
        else:
            # 整理 "u" 列表标记（PDF 项目符号）为 "-"
            if s == 'u':
                out.append("-")
            elif s.startswith('u '):
                out.append("- " + s[2:])
            # 整理 "4 " 列表标记（PDF 子项目符号）为 "  - "
            elif re.match(r'^4\s+\S', s):
                out.append("  - " + s[2:])
            else:
                out.append(ln.rstrip())
            prev_empty = False
    return '\n'.join(out).strip()

def linkify(text, all_names, self_name=None):
    """将正文中的告警/性能名转为 [[]] 链接（保守策略，避免过度链接）。
    self_name: 当前笔记名，出现时跳过（避免链接自身）。
    """
    if not text:
        return text
    # 先保护已有链接和代码块
    placeholders = {}
    def stash(m):
        key = f"__PROTECT_{len(placeholders)}__"
        placeholders[key] = m.group(0)
        return key
    text = re.sub(r'\[\[[^\]]+\]\]', stash, text)
    text = re.sub(r'`[^`]+`', stash, text)

    # 按长度降序，只链接长度>=4 且大写开头的名称；跳过自身
    candidates = sorted([n for n in all_names
                         if len(n) >= 4 and re.match(r'^[A-Z0-9]', n) and n != self_name],
                        key=len, reverse=True)
    for name in candidates:
        # 词边界匹配，避免部分匹配
        pattern = r'(?<![A-Za-z0-9_])' + re.escape(name) + r'(?![A-Za-z0-9_])'
        text = re.sub(pattern, f'[[{name}]]', text)

    # 还原保护内容
    for key, val in placeholders.items():
        text = text.replace(key, val)
    return text

def extract_acronym_links(text, acronyms):
    """为正文中的缩略语加 [[F-缩略语#ABBR]] 链接（轻量，只标记明确的）"""
    if not text or not acronyms:
        return text
    # 缩略语链接容易过度，暂不启用正文链接，缩略语表本身已足够
    return text

# ============================================================
# 概念章节生成（第1-5章、附录）
# ============================================================
def _find_chapter(sections, title_keyword):
    """按标题关键词定位 L1 章节，返回 (start, end) 页码（1-indexed, end exclusive）。"""
    for s in sections:
        if s['level'] == 1 and title_keyword in s['title']:
            return s['start'], s['end']
    raise ValueError(f"未在 TOC 中找到 L1 章节: {title_keyword}")

def get_chapter_text(doc, sections, title_keyword, chapter_num=None):
    """按章节关键词提取整章文本"""
    target = None
    for s in sections:
        if s['level'] == 1 and title_keyword in s['title']:
            if chapter_num is None or s['title'].startswith(chapter_num):
                target = s
                break
    if not target:
        return "", None
    # 整章 = 该 L1 起点到下一个 L1 之前
    start = target['start']
    end = target['end']
    texts = []
    for p in range(start - 1, min(end - 1, doc.page_count)):
        texts.append(doc[p].get_text())
    raw = '\n'.join(texts)
    return raw, target

def clean_concept_text(text, chapter_title):
    """清理概念章节文本：去页眉页脚、章节大标题"""
    lines = text.split('\n')
    out = []
    noise = [
        "OTN/POTN 系列产品告警与性能参考",
    ] + CFG["header_noise"]
    chap_header = re.compile(r'^[1-8]\s+(概述|告警抑制关系|告警/性能线路号|告警信号流|监控告警和性能|告警处理|性能处理|SDH|保护倒换触发条件/告警)\s*$')
    for ln in lines:
        s = ln.strip()
        if s in noise:
            continue
        if chap_header.match(s):
            continue
        if re.match(r'^\d{1,4}$', s):
            continue
        # 跳过 PDF 批注戳记（作者+日期）与内嵌版本戳
        if ANNOT_STAMP_RE.match(s) or VERSION_STAMP_RE.match(s):
            continue
        out.append(ln)
    text = '\n'.join(out)
    # 合并连续空行
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()

def generate_concept_chapters(doc, sections, acronyms, vault):
    """生成 00-概述、01-告警信号流、04-附录"""
    count = 0

    # --- 00-概述 ---
    overview_dir = vault / "00-概述"
    overview_dir.mkdir(parents=True, exist_ok=True)

    is_ct = CFG.get("vault_layout") == "ct600"
    if is_ct:
        # CiTRANS 600: 手册级概念章配置 (章号前缀定位)
        plan = [(num, fname, title) for num, fname, title in CFG["concept_chapters"]]
        gen_items = []
        for num, fname, title in plan:
            target = next((s for s in sections
                           if s['level'] == 1 and s['title'].startswith(f"{num} ")), None)
            if not target:
                continue
            texts = [doc[p].get_text() for p in range(target['start'] - 1,
                                                      min(target['end'] - 1, doc.page_count))]
            raw = '\n'.join(texts)
            gen_items.append((raw, target, fname, title))
        for raw, target, fname, title in gen_items:
            cleaned = clean_concept_text(raw, title)
            page = target['start']
            md = f"""---
章节: {title}
类型: 概念
源页码: {page}
tags: [#概念, #{title.split()[0]}]
---

# {title}

> 本页由原 PDF 第 {page} 页起整章整理。

{cleaned}

---
> 源文档：{SOURCE} 第 {page} 页起
"""
            (overview_dir / fname).write_text(md, encoding="utf-8")
            count += 1
            print(f"  ✓ 00-概述/{fname}")
    else:
        chapter_map = [
            ("1概述", "告警基础概念.md", "第1章 概述"),
            ("2告警抑制", "告警抑制关系.md", "第2章 告警抑制关系"),
            ("3告警/性能线路号", "告警性能线路号.md", "第3章 告警/性能线路号"),
            ("5监控告警", "监控告警和性能.md", "第5章 监控告警和性能"),
        ]
        for keyword, fname, title in chapter_map:
            raw, target = get_chapter_text(doc, sections, keyword.replace("告警抑制","").replace("告警/性能","").replace("监控","")[:2], keyword[0])
            if not raw:
                # 回退：用关键词首字
                for s in sections:
                    if s['level']==1 and s['title'].startswith(keyword[0]) and keyword[1:3] in s['title']:
                        target = s
                        break
                if target:
                    texts = [doc[p].get_text() for p in range(target['start']-1, min(target['end']-1, doc.page_count))]
                    raw = '\n'.join(texts)
            if not raw:
                continue
            cleaned = clean_concept_text(raw, title)
            page = target['start'] if target else "?"
            md = f"""---
章节: {title}
类型: 概念
源页码: {page}
tags: [#概念, #{title.split()[0]}]
---

# {title}

> 本页由原 PDF 第 {page} 页起整章整理。

{cleaned}

---
> 源文档：{SOURCE} 第 {page} 页起
"""
            (overview_dir / fname).write_text(md, encoding="utf-8")
            count += 1
            print(f"  ✓ 00-概述/{fname}")

    # --- 01-告警信号流 (按章号动态定位: B08/D05=第4章, R800=第2章) ---
    sig_dir = vault / "01-告警信号流"
    sig_dir.mkdir(parents=True, exist_ok=True)
    # 信号流章按 L2 子节拆分（边界动态定位，避免换 PDF 版本时硬编码页码）
    ch4_start, ch4_end = _find_chapter(sections, "告警信号流")
    sig_num = next((s['title'].strip().split()[0] for s in sections
                    if s['level'] == 1 and '告警信号流' in s['title']), "4")
    ch4_l2 = [s for s in sections if s['level']==2 and ch4_start <= s['start'] < ch4_end]
    for s in ch4_l2:
        title = s['title'].strip()
        # 去掉编号前缀 "4.1"/"2.1" 等
        name = re.sub(rf'^{sig_num}\.\d+\s*', '', title)
        fname = safe_filename(name) + ".md"
        texts = [doc[p].get_text() for p in range(s['start']-1, min(s['end']-1, doc.page_count))]
        cleaned = clean_concept_text('\n'.join(texts), name)
        md = f"""---
章节: {sig_num} - 告警信号流
小节: {title.strip()}
源页码: {s['start']}
tags: [#概念, #信号流]
---

# {name}

> 信号流图见原 PDF 第 {s['start']}-{s['end']-1} 页（位图，未转文字）。

{cleaned}

---
> 源文档：{SOURCE} 第 {s['start']}-{s['end']-1} 页
"""
        (sig_dir / fname).write_text(md, encoding="utf-8")
        count += 1
    print(f"  ✓ 01-告警信号流/ ({len(ch4_l2)} 个文件)")

    # --- 04-附录 ---
    appx_dir = vault / "04-附录"
    appx_dir.mkdir(parents=True, exist_ok=True)
    appendices = [s for s in sections if s['level']==1 and '附' in s['title']]
    appx_name_map = {
        'A': 'A-ALS触发告警.md',
        'B': 'B-保护倒换触发条件.md',
        'C': 'C-以太网双向断业务.md',
        'D': 'D-线路故障排查.md',
        'E': 'E-OTN开销简介.md',
        'F': 'F-缩略语.md',
    }
    # 手册级附录名覆盖 (CT600 D05: A=缩略语, B=MTN开销简介)
    if is_ct:
        appx_name_map.update(CFG.get("appx_names", {}))
    # 表格化缩略语的判定字母: 老手册维持历史行为(仅F), CT600 用 acronym_appendix
    acronym_letter = str(CFG.get("acronym_appendix") or "F") if is_ct else "F"
    for s in appendices:
        title = s['title'].strip()
        # 提取附录字母
        m = re.search(r'附\s*录\s*([A-F])', title)
        if not m:
            continue
        letter = m.group(1)
        fname = appx_name_map.get(letter, f"{letter}-{safe_filename(title)}.md")
        texts = [doc[p].get_text() for p in range(s['start']-1, min(s['end']-1, doc.page_count))]
        cleaned = clean_concept_text('\n'.join(texts), title)

        if letter == acronym_letter:
            # 缩略语附录：生成表格形式
            md = generate_acronym_md(acronyms, s['start'])
        else:
            appx_title = re.sub(r'^附\s*录\s*[A-F]\s*', '', title)
            md = f"""---
章节: 附录 {letter}
标题: {appx_title}
源页码: {s['start']}
tags: [#附录, #{letter}]
---

# 附录{letter} {appx_title}

{cleaned}

---
> 源文档：{SOURCE} 第 {s['start']}-{s['end']-1} 页
"""
        (appx_dir / fname).write_text(md, encoding="utf-8")
        count += 1
        print(f"  ✓ 04-附录/{fname}")

    return count

def generate_acronym_md(acronyms, page):
    appendix_letter = CFG.get("acronym_appendix", "F")
    """生成缩略语笔记（表格形式）"""
    md = f"""---
章节: 附录 {appendix_letter}
标题: 缩略语
源页码: {page}
tags: [#附录, #缩略语, #参考]
---

# 附录{appendix_letter} 缩略语

> 共收录 {len(acronyms)} 条缩略语。其他笔记中的缩写可在此查询。

| 缩写 | 英文全称 | 中文释义 |
|------|----------|----------|
"""
    for abbr in sorted(acronyms.keys()):
        full = acronyms[abbr]
        # 拆分 "English（中文）"
        m = re.match(r'^(.+?)（(.+?)）$', full)
        if m:
            eng, chn = m.group(1), m.group(2)
        else:
            eng, chn = full, ""
        # 转义表格中的 |
        eng = eng.replace('|', '\\|')
        chn = chn.replace('|', '\\|')
        md += f"| **{abbr}** | {eng} | {chn} |\n"
    md += f"\n---\n> 源文档：{SOURCE} 第 {page} 页起\n"
    return md

# ============================================================
# 告警/性能笔记生成
# ============================================================
def generate_entry_note(entry, all_names, acronyms):
    """生成单个告警/性能笔记"""
    name = entry['name']
    subs = entry['subsections']
    etype = entry['type']

    # frontmatter
    _CH_KEY = {"告警": "alarm_ch", "事件": "event_ch", "性能": "perf_ch"}
    ch_key = _CH_KEY.get(etype, "perf_ch")
    chapter = entry.get("章节") or f"{CFG.get(ch_key) or CFG['perf_ch']}.{entry['number']}"
    fm = f"""---
名称: {name}
类型: {etype}
章节: {chapter}
业务类型: {entry['business_type']}
"""
    if entry.get("中文全称"):
        fm += f"中文名: {entry['中文全称']}\n"
    if entry.get("来源手册"):
        fm += f"来源手册: {', '.join(sorted(set(entry['来源手册'])))}\n"
    if entry['severity']:
        fm += f"告警级别: {entry['severity']}\n"
    fm += f"源页码: {entry['page']}\n"
    tags = [etype, entry['business_type']]
    if entry['severity']:
        tags.append(entry['severity'])
    fm += f"tags: [{', '.join('#'+t for t in tags)}]\n"
    fm += "---\n\n"

    body = f"# {name}\n\n"
    # 元信息行
    meta_parts = [f"`{etype}`", f"`{entry['business_type']}`"]
    if entry['severity']:
        meta_parts.append(f"`{entry['severity']}`")
    body += f"> {' / '.join(meta_parts)} ｜ 章节 {chapter} ｜ [源 PDF p{entry['page']}]({SOURCE})\n\n"
    if entry.get("中文全称") or entry.get("相关机盘") or entry.get("来源手册"):
        info_bits = []
        if entry.get("中文全称"):
            info_bits.append(f"**中文名**：{entry['中文全称']}")
        if entry.get("相关机盘"):
            info_bits.append(f"**相关机盘**：{entry['相关机盘']}")
        if entry.get("来源手册"):
            info_bits.append(f"**来源手册**：{', '.join(sorted(set(entry['来源手册'])))}")
        body += "> " + " ｜ ".join(info_bits) + "\n\n"

    section_titles = {
        "含义": "含义",
        "告警级别": "告警级别",
        "对系统的影响": "对系统的影响",
        "可能原因": "可能原因",
        "相关告警": "相关告警",
        "处理步骤": "处理步骤",
    }
    if CFG.get("vault_layout") == "ct600":
        # CiTRANS 600: D05 解析时表头行「告警级别」「告警类型」各自成节,
        # 属性值(级别/类型值列)落在其后的「告警类型」节体中 —— 将该节以
        # 「告警属性」标题渲染 (家族条目的逐代码表整段在此); 其余空表头节跳过
        section_order = ["含义", "背景信息", "告警类型", "对系统的影响",
                         "可能原因", "相关告警", "处理步骤"]
        section_titles.update({"背景信息": "背景信息", "告警类型": "告警属性"})
    else:
        section_order = ["含义", "告警级别", "对系统的影响", "可能原因", "相关告警", "处理步骤"]
    for key in section_order:
        content = subs.get(key, "").strip()
        if not content:
            continue
        # 链接化：跳过自身名称，避免链接自己
        if key in ("含义", "可能原因", "处理步骤", "对系统的影响", "相关告警"):
            content = linkify(content, all_names, self_name=name)
        content = clean_body(content)
        body += f"## {section_titles[key]}\n\n{content}\n\n"

    body += f"---\n> 源文档：{SOURCE} 第 {entry['page']} 页\n"
    return fm + body

def generate_all_entries(data, vault):
    """生成全部告警 + 性能笔记。
    处理原文档中重名的告警（如 LASER_SD 出现两次）：文件名追加编号后缀。
    """
    all_names = set(data['all_names'])
    acronyms = data['acronyms']
    count = 0

    def write_entries(entries, out_dir, label):
        out_dir.mkdir(parents=True, exist_ok=True)
        seen = {}  # name -> 出现次数
        n = 0
        for e in entries:
            md = generate_entry_note(e, all_names, acronyms)
            base = safe_filename(e['name'])
            seen[base] = seen.get(base, 0) + 1
            if seen[base] > 1:
                # 重名：追加编号后缀，并在标题注明
                fname = f"{base}_{e['number']}.md"
                # 在笔记顶部加重名提示
                md = md.replace(
                    f"# {e['name']}\n",
                    f"# {e['name']}（第 {e['number']} 条，同名告警）\n\n"
                    f"> ⚠️ 原文档中存在多个同名告警，本条为第 {e['number']} 条（p{e['page']}）。\n",
                    1,
                )
            else:
                fname = base + ".md"
            (out_dir / fname).write_text(md, encoding="utf-8")
            n += 1
        return n

    print(f"生成告警笔记: {len(data['alarm_entries'])} 个...")
    count = write_entries(data['alarm_entries'], vault / "02-告警处理", "告警")
    print(f"  ✓ 02-告警处理/ ({count} 个)")

    print(f"生成性能笔记: {len(data['perf_entries'])} 个...")
    pcount = write_entries(data['perf_entries'], vault / "03-性能处理", "性能")
    print(f"  ✓ 03-性能处理/ ({pcount} 个)")

    if data.get('event_entries'):
        print(f"生成事件笔记: {len(data['event_entries'])} 个...")
        ecount = write_entries(data['event_entries'], vault / "07-事件处理", "事件")
        print(f"  ✓ 07-事件处理/ ({ecount} 个)")
        count += ecount

    return count + pcount

# ============================================================
# MOC 首页索引
# ============================================================
def generate_moc(data, vault):
    """生成 MOC-首页索引.md"""
    alarms = data['alarm_entries']
    perfs = data['perf_entries']

    # 按业务类型分组
    by_biz = defaultdict(list)
    for e in alarms + perfs:
        by_biz[e['business_type']].append(e)

    # 按首字母分组（仅告警名）
    by_alpha = defaultdict(list)
    for e in alarms:
        alpha = e['name'][0].upper() if e['name'] else '#'
        if not alpha.isalnum():
            alpha = '#'
        by_alpha[alpha].append(e)

    # 按级别分组
    by_sev = defaultdict(list)
    for e in alarms:
        sev = e['severity'] or '未标注'
        by_sev[sev].append(e)

    md = f"""---
类型: 索引
标题: MOC 首页
tags: [#MOC, #索引]
---

# 📊 OTN/POTN 告警与性能知识库

> Map of Content — 本知识库的导航中枢。
> 源文档：{SOURCE}（{data['page_count']} 页，{len(alarms)} 个告警 + {len(perfs)} 个性能 + 6 个附录）

## 🔍 快速入口

- **[[README|📖 知识库说明]]** — 如何使用本知识库
- **按业务类型**：{' · '.join(f'[[#{b}|{b}]]' for b in sorted(by_biz.keys()))}
- **按告警级别**：{' · '.join(f'[[#{s}告警|{s}]]' for s in ['紧急','主要','次要','提示','警告'] if by_sev.get(s))}
- **按首字母**：{' · '.join(f'[[#{a}|{a}]]' for a in sorted(by_alpha.keys()))}
- **[[告警基础概念]]** · [[告警抑制关系]] · [[告警性能线路号]] · [[监控告警和性能]]
- **[[F-缩略语]]** — 缩略语速查表

---

## 📁 知识库结构

| 目录 | 内容 | 数量 |
|------|------|------|
| `00-概述` | 第1-5章基础概念 | 4 篇 |
| `01-告警信号流` | 第4章各业务信号流 | 7 篇 |
| `02-告警处理` | 第6章全部告警 | {len(alarms)} 篇 |
| `03-性能处理` | 第7章全部性能 | {len(perfs)} 篇 |
| `04-附录` | 附录 A-F | 6 篇 |

---

## 🏷️ 按业务类型

"""
    for biz in sorted(by_biz.keys()):
        entries = sorted(by_biz[biz], key=lambda x: x['name'])
        alarm_n = sum(1 for e in entries if e['type']=='告警')
        perf_n = sum(1 for e in entries if e['type']=='性能')
        md += f"### {biz}（{alarm_n} 告警 / {perf_n} 性能）\n\n"
        # 告警
        alarm_entries = [e for e in entries if e['type']=='告警']
        if alarm_entries:
            md += "**告警：** " + ' · '.join(f'[[{e["name"]}]]' for e in alarm_entries) + "\n\n"
        perf_entries = [e for e in entries if e['type']=='性能']
        if perf_entries:
            md += "**性能：** " + ' · '.join(f'[[{e["name"]}]]' for e in perf_entries) + "\n\n"

    md += """---

## ⚠️ 按告警级别

> 建议优先处理高级别告警。

"""
    sev_order = ['紧急', '主要', '次要', '提示', '警告', '未标注']
    sev_icon = {'紧急':'🔴', '主要':'🟠', '次要':'🟡', '提示':'🔵', '警告':'🟣', '未标注':'⚪'}
    for sev in sev_order:
        if not by_sev.get(sev):
            continue
        entries = sorted(by_sev[sev], key=lambda x: x['name'])
        md += f"### {sev_icon.get(sev,'')} {sev}告警（{len(entries)}）\n\n"
        # 每行多个，避免太长
        for i in range(0, len(entries), 6):
            chunk = entries[i:i+6]
            md += ' · '.join(f'[[{e["name"]}]]' for e in chunk) + "\n\n"

    md += """---

## 🔤 按首字母（告警）

"""
    for alpha in sorted(by_alpha.keys()):
        entries = sorted(by_alpha[alpha], key=lambda x: x['name'])
        md += f"### {alpha}（{len(entries)}）\n\n"
        for i in range(0, len(entries), 6):
            chunk = entries[i:i+6]
            md += ' · '.join(f'[[{e["name"]}]]' for e in chunk) + "\n\n"

    md += f"""---

## 📈 统计概览

- 告警条目：**{len(alarms)}**
- 性能条目：**{len(perfs)}**
- 缩略语：**{len(data['acronyms'])}**
- 有"告警级别"标注的告警：**{sum(1 for e in alarms if e['severity'])}** / {len(alarms)}

---
> 最后更新：由 `build_kb.py` + `generate_kb.py` 自动生成。
"""
    (vault / "MOC-首页索引.md").write_text(md, encoding="utf-8")
    print("  ✓ MOC-首页索引.md")

# ============================================================
# README
# ============================================================
def generate_readme(data, vault):
    alarms = data['alarm_entries']
    perfs = data['perf_entries']
    md = f"""---
类型: 说明
tags: [#说明]
---

# 📖 OTN/POTN 告警与性能知识库

本知识库由 **{SOURCE}**（{data['page_count']} 页）自动拆解而成，用于快速查询烽火通信 OTN/POTN 系列设备的告警与性能信息。

## 📊 内容规模

| 类型 | 数量 |
|------|------|
| 告警条目（第6章） | {len(alarms)} |
| 性能条目（第7章） | {len(perfs)} |
| 缩略语（附录F） | {len(data['acronyms'])} |
| 概念章节（1-5章） | 4 篇 + 7 篇信号流 |
| 附录（A-E） | 5 篇 |

## 🗂️ 目录说明

```
OTN告警性能知识库/
├── MOC-首页索引.md      ← 🏠 从这里开始（总导航）
├── README.md            ← 本文件
├── 00-概述/             ← 基础概念（告警定义/级别/抑制关系/线路号/监控操作）
├── 01-告警信号流/       ← 各业务告警信号流（SDH/OTN/GE/10GE/MPLS-TP）
├── 02-告警处理/         ← 全部 {len(alarms)} 个告警，每个一文件
├── 03-性能处理/         ← 全部 {len(perfs)} 个性能，每个一文件
└── 04-附录/             ← ALS/保护倒换/以太网断业务/线路排查/OTN开销/缩略语
```

## 🔍 如何使用

### 1. 查某个告警怎么处理
直接在 Obsidian 左侧文件树 `02-告警处理/` 找到告警名（如 `AU_AIS.md`），或在顶部搜索框输入告警名。

每个告警笔记包含：
- **含义** — 告警定义
- **告警级别** — 紧急/主要/次要/提示
- **对系统的影响** — 业务影响
- **可能原因** — 故障定位方向
- **处理步骤** — 详细的排查步骤
- **相关告警** — 关联告警（可点击跳转）

### 2. 按业务类型筛选
打开 [[MOC-首页索引]]，按 SDH/OTN/以太网/光层/时钟/电源 等分类查找。

### 3. 按告警级别排障
MOC 中「按告警级别」分区，优先处理 🔴 紧急告警。

### 4. 用标签筛选
左侧栏「标签」面板可按 `#告警` `#SDH/VC` `#紧急` 等维度筛选。

### 5. 用关系图看关联
点击任一告警，右侧打开「关系图」可看到它与其他告警的双向链接网络。

## 🔗 双向链接说明

- 告警 → 告警：正文出现的其他告警名自动转为 `[[链接]]`
- 告警 → 抑制关系：见 [[告警抑制关系]]
- 告警 → 信号流：见 `01-告警信号流/`
- 缩略语：见 [[F-缩略语]]

## ⚠️ 注意事项

1. **信号流图是位图**：第4章的信号流图无法转为文字，已在对应笔记标注「见原 PDF 第 X 页图」。
2. **告警级别**：约 {sum(1 for e in alarms if e['severity'])}/{len(alarms)} 的告警标注了级别，其余原文未统一标注。
3. **页码引用**：每个笔记末尾标注源 PDF 页码，便于回溯原文。
4. **内容忠实于原文**：本知识库为结构化拆解，未做内容改写或补充。

---
> 生成工具：`build_kb.py`（解析）+ `generate_kb.py`（生成）
> 源文档：{SOURCE}
"""
    (vault / "README.md").write_text(md, encoding="utf-8")
    print("  ✓ README.md")

# ============================================================
# CiTRANS 600 布局: MOC / README (含事件处理目录, 三类条目统计)
# ============================================================
def generate_moc_ct(data, vault):
    """ct600 布局 MOC-首页索引.md (CT600/R800 共用, 文案经 CFG 参数化; CT 产物与参数化前逐字节一致)"""
    alarms = data['alarm_entries']
    events = data.get('event_entries', [])
    perfs = data['perf_entries']
    sections = data.get('sections', [])
    sig_num = next((s['title'].strip().split()[0] for s in sections
                    if s['level'] == 1 and '告警信号流' in s['title']), "4")
    concept_nums = "/".join(num for num, _f, _t in CFG["concept_chapters"])
    c_stems = [f[:-3] for _n, f, _t in CFG["concept_chapters"]]
    concept_links = f"- **[[{c_stems[0]}]]**" + "".join(f" · [[{s}]]" for s in c_stems[1:])
    appx = CFG.get("appx_names", {})
    appx_letters = "/".join(sorted(appx))
    acronym_link = appx.get(str(CFG.get("acronym_appendix") or "A"), "A-缩略语.md")[:-3]
    count_line = (f"{len(alarms)} 个告警 + "
                  + (f"{len(events)} 个事件 + " if events else "")
                  + f"{len(perfs)} 个性能")
    event_row = (f"| `07-事件处理` | 第{CFG.get('event_ch', '7')}章全部事件 | {len(events)} 篇 |\n"
                 if events else "")

    by_biz = defaultdict(list)
    for e in alarms + events + perfs:
        by_biz[e['business_type']].append(e)

    by_alpha = defaultdict(list)
    for e in alarms + events:
        alpha = e['name'][0].upper() if e['name'] else '#'
        if not alpha.isalnum() and not re.match(r'[\u4e00-\u9fff]', alpha):
            alpha = '#'
        by_alpha[alpha].append(e)

    by_sev = defaultdict(list)
    for e in alarms + events:
        sev = e['severity'] or '未标注'
        by_sev[sev].append(e)

    md = f"""---
类型: 索引
标题: MOC 首页
tags: [#MOC, #索引]
---

# 📊 {CFG["display_name"]}

> Map of Content — 本知识库的导航中枢。
> 源文档：{SOURCE}（{data['page_count']} 页，{count_line}）

## 🔍 快速入口

- **[[README|📖 知识库说明]]** — 如何使用本知识库
- **按业务类型**：{' · '.join(f'[[#{b}|{b}]]' for b in sorted(by_biz.keys()))}
- **按告警级别**：{' · '.join(f'[[#{s}告警|{s}]]' for s in ['紧急','主要','次要','提示','警告','通信中断'] if by_sev.get(s))}
- **按首字母**：{' · '.join(f'[[#{a}|{a}]]' for a in sorted(by_alpha.keys()))}
{concept_links}
- **[[{acronym_link}]]** — 缩略语速查表

---

## 📁 知识库结构

| 目录 | 内容 | 数量 |
|------|------|------|
| `00-概述` | 第{concept_nums}章基础概念 | {len(list((vault / '00-概述').glob('*.md'))) if (vault / '00-概述').exists() else 4} 篇 |
| `01-告警信号流` | 第{sig_num}章各业务信号流 | {len(list((vault / '01-告警信号流').glob('*.md'))) if (vault / '01-告警信号流').exists() else 4} 篇 |
| `02-告警处理` | 第{CFG['alarm_ch']}章全部告警 | {len(alarms)} 篇 |
| `03-性能处理` | 第{CFG['perf_ch']}章全部性能 | {len(perfs)} 篇 |
{event_row}| `04-附录` | 附录 {appx_letters} | {len(appx)} 篇 |

---

## 🏷️ 按业务类型

"""
    for biz in sorted(by_biz.keys()):
        entries = sorted(by_biz[biz], key=lambda x: x['name'])
        n_alarm = sum(1 for e in entries if e['type'] == '告警')
        n_event = sum(1 for e in entries if e['type'] == '事件')
        n_perf = sum(1 for e in entries if e['type'] == '性能')
        parts = []
        if n_alarm:
            parts.append(f"{n_alarm} 告警")
        if n_event:
            parts.append(f"{n_event} 事件")
        if n_perf:
            parts.append(f"{n_perf} 性能")
        md += f"### {biz}（{' / '.join(parts)}）\n\n"
        for label, etypes in (("告警", ('告警',)), ("事件", ('事件',)), ("性能", ('性能',))):
            sel = [e for e in entries if e['type'] in etypes]
            if sel:
                md += f"**{label}：** " + ' · '.join(f'[[{e["name"]}]]' for e in sel) + "\n\n"

    md += """---

## ⚠️ 按告警级别

> 建议优先处理高级别告警。

"""
    sev_order = ['紧急', '主要', '次要', '提示', '警告', '通信中断', '未标注']
    sev_icon = {'紧急': '🔴', '主要': '🟠', '次要': '🟡', '提示': '🔵',
                '警告': '🟣', '通信中断': '⚪', '未标注': '⚪'}
    for sev in sev_order:
        if not by_sev.get(sev):
            continue
        entries = sorted(by_sev[sev], key=lambda x: x['name'])
        md += f"### {sev_icon.get(sev, '')} {sev}（{len(entries)}）\n\n"
        for i in range(0, len(entries), 6):
            chunk = entries[i:i+6]
            md += ' · '.join(f'[[{e["name"]}]]' for e in chunk) + "\n\n"

    md += """---

## 🔤 按首字母（告警/事件）

"""
    for alpha in sorted(by_alpha.keys()):
        entries = sorted(by_alpha[alpha], key=lambda x: x['name'])
        md += f"### {alpha}（{len(entries)}）\n\n"
        for i in range(0, len(entries), 6):
            chunk = entries[i:i+6]
            md += ' · '.join(f'[[{e["name"]}]]' for e in chunk) + "\n\n"

    md += f"""---

## 📈 统计概览

- 告警条目：**{len(alarms)}**
- 事件条目：**{len(events)}**
- 性能条目：**{len(perfs)}**
- 缩略语：**{len(data['acronyms'])}**
- 有"告警级别"标注的告警：**{sum(1 for e in alarms if e['severity'])}** / {len(alarms)}

---
> 最后更新：由 `build_kb.py --manual {MANUAL_KEY}` + `generate_kb.py` 自动生成。
"""
    (vault / "MOC-首页索引.md").write_text(md, encoding="utf-8")
    print("  ✓ MOC-首页索引.md")


def generate_readme_ct(data, vault):
    """ct600 布局 README.md (CT600/R800 共用, 文案经 CFG 参数化; CT 产物与参数化前逐字节一致)"""
    alarms = data['alarm_entries']
    events = data.get('event_entries', [])
    perfs = data['perf_entries']
    appx = CFG.get("appx_names", {})
    appx_blurb = " / ".join(re.sub(r'^[A-F]-', '', f[:-3]) for f in appx.values())
    scale_rows = (f"| 告警条目（第{CFG['alarm_ch']}章） | {len(alarms)} |\n"
                  f"| 性能条目（第{CFG['perf_ch']}章） | {len(perfs)} |\n")
    if events:
        scale_rows = (f"| 告警条目（第{CFG['alarm_ch']}章） | {len(alarms)} |\n"
                      f"| 事件条目（第{CFG['event_ch']}章） | {len(events)} |\n"
                      f"| 性能条目（第{CFG['perf_ch']}章） | {len(perfs)} |\n")
    event_tree = (f"├── 07-事件处理/         ← 第{CFG.get('event_ch', '7')}章 {len(events)} 个事件\n"
                  if events else "")
    n_concept = len(list((vault / "00-概述").glob("*.md"))) if (vault / "00-概述").exists() else 4
    n_sig = len(list((vault / "01-告警信号流").glob("*.md"))) if (vault / "01-告警信号流").exists() else 4
    md = f"""---
类型: 说明
tags: [#说明]
---

# 📖 {CFG["display_name"]}

本知识库由 **{SOURCE}**（{data['page_count']} 页）自动拆解而成，{CFG["product_line"]}

## 📊 内容规模

| 类型 | 数量 |
|------|------|
{scale_rows}| 缩略语（附录A） | {len(data['acronyms'])} |
| 概念章节 | {n_concept} 篇 + {n_sig} 篇信号流 |

## 🗂️ 目录说明

```
{vault.name}/
├── MOC-首页索引.md      ← 🏠 从这里开始（总导航）
├── README.md            ← 本文件
├── 00-概述/             ← {CFG["concept_blurb"]}
├── 01-告警信号流/       ← SDH/CES/MPLS-TP 告警信号流
├── 02-告警处理/         ← 全部 {len(alarms)} 个告警，每个一文件
├── 03-性能处理/         ← 全部 {len(perfs)} 个性能，每个一文件
{event_tree}└── 04-附录/             ← {appx_blurb}
```

## 🔍 如何使用

### 1. 查某个告警怎么处理
直接在 Obsidian 左侧文件树 `02-告警处理/` 找到告警代码（如 `AU_AIS.md`），或在顶部搜索框输入代码。

每个告警笔记包含：
- **含义** — 告警定义（部分含原文「背景信息」）
- **告警属性** — 告警级别 / 告警类型（家族条目为逐代码表）
- **对系统的影响** — 业务影响
- **可能原因** — 故障定位方向
- **处理步骤** — 详细排查步骤（多机盘身份的按【处理步骤-X】分段）

{CFG["collision_note"]}

### 3. 级别特殊值
个别条目的级别格原文印作「通信中断」（如 CARD_ABSENT），属源手册排版事实，已如实收录不做归级改写。

---
> 生成工具：`build_kb.py --manual {MANUAL_KEY}`（解析）+ `generate_kb.py`（生成）
> 源文档：{SOURCE}
"""
    (vault / "README.md").write_text(md, encoding="utf-8")
    print("  ✓ README.md")


# ============================================================
# Obsidian 配置
# ============================================================
def init_obsidian_config(vault):
    """写入最小 .obsidian 配置，使目录被识别为 vault"""
    obs_dir = vault / ".obsidian"
    obs_dir.mkdir(exist_ok=True)

    # app.json - 基础设置
    (obs_dir / "app.json").write_text(json.dumps({
        "promptDelete": False,
        "alwaysUpdateLinks": True,
        "newFileLocation": "current",
        "useMarkdownLinks": False,
    }, indent=2), encoding="utf-8")

    # appearance.json - 外观
    (obs_dir / "appearance.json").write_text(json.dumps({
        "baseFontSize": 16,
        "theme": "obsidian",
    }, indent=2), encoding="utf-8")

    # core-plugins.json - 启用核心插件
    core_plugins = [
        "file-explorer", "global-search", "switcher", "graph",
        "backlink", "tag-pane", "markdown-preprocessor",
        "command-palette", "outline", "bookmarks",
    ]
    (obs_dir / "core-plugins.json").write_text(json.dumps(core_plugins, indent=2), encoding="utf-8")

    # core-plugins-migration.json
    (obs_dir / "core-plugins-migration.json").write_text(json.dumps({
        "file-explorer": True, "global-search": True, "switcher": True,
        "graph": True, "backlink": True, "tag-pane": True,
        "command-palette": True, "outline": True, "bookmarks": True,
    }, indent=2), encoding="utf-8")

    # graph.json - 关系图设置（按业务类型着色）
    (obs_dir / "graph.json").write_text(json.dumps({
        "colorGroups": [
            {"query": "path:02-告警处理/", "color": {"a": 1, "rgb": 16667811}},
            {"query": "path:03-性能处理/", "color": {"a": 1, "rgb": 14725458}},
            {"query": "path:00-概述/", "color": {"a": 1, "rgb": 8997898}},
            {"query": "path:04-附录/", "color": {"a": 1, "rgb": 12503269}},
        ],
        "showAttachments": False,
        "showOrphans": True,
    }, indent=2), encoding="utf-8")

    print("  ✓ .obsidian/ 配置已初始化")

# ============================================================
# 主流程
# ============================================================
def main():
    import argparse
    ap = argparse.ArgumentParser(description="知识库中间数据 → Obsidian 知识库")
    ap.add_argument("--manual", default="B08", choices=list(MANUALS),
                    help="手册 (默认 B08; FonsWeaver: 780CD-A02/780CDE-A02/780B-C)")
    ap.add_argument("--data", default=None, help="_kb_data.json 路径 (默认 <manual> 对应输出)")
    args = ap.parse_args()
    global PDF_PATH, DATA_JSON, VAULT, SOURCE, CFG, MANUAL_KEY
    cfg = MANUALS[args.manual]
    PDF_PATH = str(_PROJ_ROOT / cfg["pdf"])
    SOURCE = cfg["doc_name"]
    CFG = cfg
    MANUAL_KEY = args.manual
    DATA_JSON = args.data or str(_PROJ_ROOT / f"_kb_data_{args.manual.replace('-', '')}.json")
    # 输出库目录: 手册配置 vault 键注册表 (B08→OTN / FW系→FonsWeaver / CT600-D05→CiTRANS600)
    VAULT = _PROJ_ROOT / cfg["vault"]

    print("=" * 60)
    print(f"知识库生成 (手册: {args.manual})")
    print("=" * 60)

    data = load_data()
    n_ev = f", {len(data.get('event_entries', []))} 事件" if data.get('event_entries') else ""
    print(f"已加载: {len(data['alarm_entries'])} 告警{n_ev}, {len(data['perf_entries'])} 性能, {len(data['acronyms'])} 缩略语")

    # 仅清理「生成型」子目录与文件，保留 vault 内的手工内容
    # （05-流程图/、业务中断告警排查优先级.md 等非 generate_kb 产出的文件，
    #  全量 rmtree 会误删这些——2026-08-13 重建 B08 时曾因此丢失未跟踪内容）
    GEN_SUBDIRS = ["00-概述", "01-告警信号流", "02-告警处理", "03-性能处理",
                   "07-事件处理", "04-附录"]
    GEN_FILES = ["MOC-首页索引.md", "README.md"]
    print("\n清理生成型内容（保留手工内容如 05-流程图/）...")
    for sub in GEN_SUBDIRS:
        d = VAULT / sub
        if d.exists():
            shutil.rmtree(d)
    for fn in GEN_FILES:
        f = VAULT / fn
        if f.exists():
            f.unlink()
    VAULT.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(PDF_PATH)
    data['page_count'] = doc.page_count   # 供 MOC/README 引用总页数（动态）
    sections = data['sections']

    print("\n[1/5] 生成概念章节 + 附录...")
    generate_concept_chapters(doc, sections, data['acronyms'], VAULT)

    print("\n[2/5] 生成告警/性能笔记...")
    generate_all_entries(data, VAULT)

    print("\n[3/5] 生成 MOC 首页索引...")
    if CFG.get("vault_layout") == "ct600":
        generate_moc_ct(data, VAULT)
    else:
        generate_moc(data, VAULT)

    print("\n[4/5] 生成 README...")
    if CFG.get("vault_layout") == "ct600":
        generate_readme_ct(data, VAULT)
    else:
        generate_readme(data, VAULT)

    print("\n[5/5] 初始化 Obsidian 配置...")
    init_obsidian_config(VAULT)

    # 统计
    total_files = sum(1 for _ in VAULT.rglob("*.md"))
    print("\n" + "=" * 60)
    print(f"✅ 完成！共生成 {total_files} 个 Markdown 文件")
    print(f"📍 位置: {VAULT.resolve()}")
    print("🏠 入口: 用 Obsidian 打开此目录作为 vault，从 MOC-首页索引.md 开始")
    print("=" * 60)

if __name__ == '__main__':
    main()
