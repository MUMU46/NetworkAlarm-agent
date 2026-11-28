#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
nms_kb_check.py — 网管故障知识库合并自查工具 (只读, 不改任何文件)。

网管故障知识库的 drawio 即真相源 (不走 tools/flows py 体系), 合并同事发回的文件后
跑本工具一次, 完成《README 合并防线》全部检查:

  A. 备份文件残留   — .$*.bkp / *.bkp / 隐藏文件混入库
  B. 流程规范       — 每流程页: 开始节点唯一 / 「故障已解决+故障未解决」双结束出口 /
                      节点形状限于 5 类 (椭圆/菱形/矩形/预定义流程形/文字标注)
  C. 子流程引用     — 【子流程：X】引用的页面必须在本库任一文件中存在 (删页防静默断链)
  D. MOC 一致性     — MOC-首页索引.md 的页面清单 ↔ 实际 <diagram name> 双向对齐
  E. README 规模表  — 各文件页面数/节点数与实际一致

高危标注 (红粗边框) 与高危关键词 (复位/重启/下发…) 的匹配仅作 WARN 提示, 不算失败。

用法:
  python3 tools/nms_kb_check.py                    # 默认查 <repo>/网管故障知识库
  python3 tools/nms_kb_check.py --kb-dir <目录>
退出码: 存在 ERROR=1, 全过或仅 WARN=0
"""
import argparse
import base64
import re
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

PROJ_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_KB = PROJ_ROOT / "网管故障知识库"

HIGH_RISK_WORDS = ("复位", "重启", "下发", "关闭", "更换", "倒换", "升级", "清除配置")


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def decode_diagram_text(text: str) -> str:
    """drawio 压缩页 (base64+raw-deflate) 解码; 明文页原样返回。"""
    try:
        raw = zlib.decompress(base64.b64decode(text.strip()), -15)
        return raw.decode("utf-8", "replace")
    except Exception:
        return text


def load_pages(drawio: Path):
    """返回 [(页名, [节点 dict])]。节点: id/label/style/risk_level。

    高危/子流程节点常用 <UserObject label=... risk_level=... id=...> 包装,
    id/label/属性在包装层, 内层 mxCell 只有样式 — 必须合并两层。
    """
    root = ET.parse(drawio).getroot()
    pages = []
    for dia in root.iter("diagram"):
        name = dia.get("name", "")
        model = dia.find(".//mxGraphModel")
        if model is None and (dia.text or "").strip():
            try:
                model = ET.fromstring(decode_diagram_text(dia.text)).find(".//mxGraphModel")
            except Exception:
                model = None
        nodes = []
        if model is not None:
            for uo in model.iter("UserObject"):
                cell = uo.find("mxCell")
                if cell is not None and cell.get("vertex") == "1":
                    nodes.append({
                        "id": uo.get("id", ""),
                        "label": strip_html(uo.get("label", "")),
                        "style": cell.get("style", ""),
                        # 高危两种写法: risk_level="high" 属性 或 tags="risk_level:high"
                        "risk": uo.get("risk_level", "")
                                or ("high" if "risk_level:high" in (uo.get("tags") or "") else ""),
                        # 跨库引用声明: target_lib + target_page (+ link 相对路径)
                        "tlib": uo.get("target_lib", ""),
                        "tpage": uo.get("target_page", ""),
                    })
            for cell in model.iter("mxCell"):
                if cell.get("vertex") == "1" and cell.get("value") is not None:
                    nodes.append({
                        "id": cell.get("id", ""),
                        "label": strip_html(cell.get("value", "")),
                        "style": cell.get("style", ""),
                        "risk": "", "tlib": "", "tpage": "",
                    })
        pages.append((name, nodes))
    return pages


# 跨库引用目标 (子流程节点转 OTN/FW 告警库页面时校验页面真实存在)
LIB_DRAWIO = {
    "OTN": PROJ_ROOT / "OTN告警性能知识库/05-流程图/告警处理流程图集.drawio",
    "FW": PROJ_ROOT / "FonsWeaver告警性能知识库/05-流程图/FonsWeaver告警处理流程图集.drawio",
}
_lib_pages_cache = {}


def lib_page_names(lib: str):
    """目标库 drawio 的页名列表; 库未知/文件缺失/解析失败 → None。"""
    if lib not in _lib_pages_cache:
        p = LIB_DRAWIO.get(lib)
        try:
            _lib_pages_cache[lib] = [d.get("name", "") for d in ET.parse(p).getroot().iter("diagram")]
        except Exception:
            _lib_pages_cache[lib] = None
    return _lib_pages_cache[lib]


def shape_of(style: str) -> str:
    if style.startswith(("text", "edgeLabel")):
        return "text"
    if "rhombus" in style:
        return "rhombus"
    if "ellipse" in style:
        return "ellipse"
    if "shape=process" in style:
        return "process"
    if style.startswith(("rounded=", "whiteSpace", "html")) or "rounded" in style:
        return "rect"
    return "unknown"


def style_int(style: str, key: str, default=0):
    m = re.search(rf"(?:^|;){key}=([0-9.]+)", style or "")
    return int(float(m.group(1))) if m else default


READ_ONLY_PREFIX = ("查询", "查", "检查", "校验", "核对", "核查", "记录", "通知",
                    "备份", "验证", "Ping", "抓包", "通过", "观察", "确认", "采集")


class Report:
    def __init__(self):
        self.errors, self.warns = [], []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warns.append(msg)


def check_backup_files(kb_dir: Path, rep: Report):
    strays = [p for p in kb_dir.rglob("*")
              if p.is_file() and (p.name.endswith(".bkp") or p.name.startswith(".$") or p.name.startswith("._"))]
    for p in strays:
        rep.error(f"[A 备份残留] {p.relative_to(PROJ_ROOT)}")
    return strays


def check_root_scaffold(files_pages, rep: Report):
    """B0: 每页渲染必需结构 — ① mxCell id=0 / id=1(parent=0) 根容器;
    ② 所有单元 parent 链在页内可达 (悬空 parent drawio 直接不渲染 → 空白页)。
    2026-09-18 实战教训: 同事原始页用 -0/-1 自命名容器, 容器被删/未随迁时整页空白。"""
    for f, pages in files_pages:
        root_el = ET.parse(f).getroot()
        for dia in root_el.iter("diagram"):
            root = dia.find(".//mxGraphModel/root")
            ids = {el.get("id") for el in root} if root is not None else set()
            if "0" not in ids or "1" not in ids:
                rep.error(f"[B0 根容器] {f.name}「{dia.get('name')}」缺 mxCell id=0/1 根容器 (drawio 打开将显示空白页)")
                continue
            all_ids = {el.get("id") for el in root.iter()}
            orphans = [el.get("parent") for el in root.iter("mxCell")
                       if el.get("id") != "0"
                       and (el.get("parent") is None or el.get("parent") not in ("0", "1"))
                       and el.get("parent") not in all_ids]
            if orphans:
                rep.error(f"[B0 父链悬空] {f.name}「{dia.get('name')}」{len(orphans)} 个单元 parent 指向不存在 id"
                          f" (drawio 不渲染, 如 {orphans[0][:20]})")


def check_flow_spec(file_pages, rep: Report):
    """B: 流程页规范 + 高危一致性 WARN。图例/规范页豁免。

    开始唯一/双结束出口对主流程页是硬性要求 (ERROR); 子流程页存在两种合法风格
    (OTN 文件=自带完整开始/双结束, 其余文件=续接式片段回接主流程), 缺失降为 WARN。
    """
    for name, nodes in file_pages:
        if "图例" in name or "规范" in name:
            continue
        is_main = name.startswith("主流程")
        ellipses = [n for n in nodes if shape_of(n["style"]) == "ellipse"]
        starts = [n for n in ellipses if n["label"].startswith("开始")]
        ends = {k: any(k in n["label"] for n in ellipses) for k in ("故障已解决", "故障未解决")}
        n_start, miss_end = len(starts), [k for k, v in ends.items() if not v]
        if n_start != 1:
            msg = f"[B 开始节点] {name}: 开始节点 {n_start} 个 (规范要求唯一)"
            (rep.error if is_main else rep.warn)(msg + ("" if is_main else " — 续接式子流程, 确认出口回接主流程"))
        if miss_end:
            msg = f"[B 结束出口] {name}: 缺 {'/'.join(miss_end)} (强制双结束出口)"
            (rep.error if is_main else rep.warn)(msg + ("" if is_main else " — 续接式子流程, 出口应回接主流程判定"))
        bad = [n for n in nodes if shape_of(n["style"]) == "unknown"]
        for n in bad:
            rep.warn(f"[B 未知形状] {name}: 节点「{n['label'][:30]}」样式不在 5 类之内")
        # 高危标注一致性: risk_level=high 必须有红粗边框 (ERROR); 关键词启发式仅 WARN
        for n in nodes:
            if n["risk"] == "high" and style_int(n["style"], "strokeWidth", 1) < 3:
                rep.error(f"[B 高危标注] {name}: 「{n['label'][:30]}」risk_level=high 但无红粗边框(strokeWidth≥3)")
        for n in nodes:
            if shape_of(n["style"]) != "rect" or n["label"].startswith(READ_ONLY_PREFIX):
                continue
            if any(w in n["label"] for w in HIGH_RISK_WORDS) and style_int(n["style"], "strokeWidth", 1) < 3:
                rep.warn(f"[B 高危提示] {name}: 「{n['label'][:30]}」含高危关键词但未见红粗边框(人工确认)")


def check_subflow_refs(files_pages, rep: Report):
    """C: 【子流程：X】引用 → 库内页面存在; 带 target_lib/target_page 声明的
    跨库引用 → 校验目标告警库 drawio 中页面真实存在。图例/规范页豁免。"""
    all_names = [name for _, pages in files_pages for name, _ in pages]
    # 页名剥「主流程：/子流程：」前缀、全部去空白后比对 (节点文字含换行)
    keys = [re.sub(r"\s+", "", re.sub(r"^(主流程|子流程)：", "", n)) for n in all_names]
    hits = cross = 0
    for fname, pages in files_pages:
        for pname, nodes in pages:
            if "图例" in pname or "规范" in pname:
                continue
            for n in nodes:
                m = re.search(r"【\s*子流程[：:]\s*([^】]+?)\s*】", n["label"])
                if not m:
                    continue
                hits += 1
                ref = re.sub(r"\s+", "", m.group(1))
                if any(ref in k or k in ref for k in keys):
                    continue
                # 库内未命中 → 看是否声明了跨库引用
                if n["tlib"] and n["tpage"]:
                    names = lib_page_names(n["tlib"])
                    if names is None:
                        rep.error(f"[C 跨库引用] {fname.name}「{pname}」→ 目标库 {n['tlib']} 无法解析 (库未知/文件缺失)")
                    elif n["tpage"] not in names:
                        rep.error(f"[C 跨库引用] {fname.name}「{pname}」→ {n['tlib']}库「{n['tpage']}」页面不存在")
                    else:
                        cross += 1
                else:
                    rep.error(f"[C 引用悬空] {fname.name}「{pname}」→ 【子流程：{m.group(1)}】 库内无对应页面")
    return hits, cross, len(all_names)


def check_moc(kb_dir: Path, files_pages, rep: Report):
    """D: MOC 粗体页面清单 ↔ 实际页名 双向。"""
    moc = kb_dir / "MOC-首页索引.md"
    if not moc.exists():
        rep.error("[D MOC] MOC-首页索引.md 不存在")
        return
    text = moc.read_text(encoding="utf-8")
    listed = set(re.findall(r"\*\*((?:主流程|子流程)：[^*]+?)\*\*", text))
    actual = {name for _, pages in files_pages for name, _ in pages
              if "图例" not in name and "规范" not in name}
    # 裸页面名粗体登记 (业务创建两主题的并列页写法, 如 **OTN光层业务创建**):
    # 仅用于补漏登方向的认定, 不参与漂移方向 (裸名无法区分"页面登记"与"正文强调")
    bare = {name for name in actual if f"**{name}**" in text}
    for name in sorted(listed - actual):
        rep.error(f"[D MOC漂移] MOC 登记了不存在的页面「{name}」(被删/被改名?)")
    for name in sorted(actual - listed - bare):
        rep.error(f"[D MOC漏登] 页面「{name}」未登记进 MOC")
    return len(actual)


def check_readme(kb_dir: Path, files_pages, rep: Report):
    """E: README 规模表 页面数/节点数 ↔ 实际 (表列序: 主题|页数|节点|文件)。"""
    readme = kb_dir / "README.md"
    if not readme.exists():
        rep.error("[E README] README.md 不存在")
        return
    text = readme.read_text(encoding="utf-8")
    rows = re.findall(r"\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*`01-流程图/([^`]+)`", text)
    if not rows:
        rep.warn("[E README] 规模表未按 主题|页数|节点数|文件 格式书写, 跳过核对")
        return
    actual = {f.name: (len(pages), sum(len(nodes) for _, nodes in pages))
              for f, pages in files_pages}
    for pages_n, nodes_n, fname in rows:
        if fname not in actual:
            rep.error(f"[E README] 表中文件「{fname}」在 01-流程图/ 不存在")
            continue
        ap, an = actual[fname]
        if (ap, an) != (int(pages_n), int(nodes_n)):
            rep.error(f"[E README] {fname}: 表写 {pages_n}页/{nodes_n}节点, 实际 {ap}页/{an}节点")
    for fname in actual:
        if fname not in {r[2] for r in rows}:
            rep.error(f"[E README] 文件「{fname}」未进规模表")


def main():
    ap = argparse.ArgumentParser(description="网管故障知识库合并自查")
    ap.add_argument("--kb-dir", default=str(DEFAULT_KB), help="知识库目录 (默认 <repo>/网管故障知识库)")
    args = ap.parse_args()
    kb_dir = Path(args.kb_dir).resolve()
    flow_dir = kb_dir / "01-流程图"
    if not flow_dir.is_dir():
        print(f"✗ 目录不存在: {flow_dir}")
        return 1

    drawios = sorted(flow_dir.glob("*.drawio"))
    files_pages = [(f, load_pages(f)) for f in drawios]
    rep = Report()

    check_backup_files(kb_dir, rep)
    check_root_scaffold(files_pages, rep)
    for _, pages in files_pages:
        check_flow_spec(pages, rep)
    hits, cross, page_total = check_subflow_refs(files_pages, rep)
    check_moc(kb_dir, files_pages, rep)
    check_readme(kb_dir, files_pages, rep)

    print("━━━ 网管故障知识库 自查报告 ━━━")
    print(f"目录: {kb_dir}")
    print(f"文件: {len(drawios)} drawio / {page_total} 页, 子流程引用 {hits} 处 (含跨库 {cross} 处)\n")
    for line in rep.errors:
        print(f"✗ {line}")
    for line in rep.warns:
        print(f"⚠ {line}")
    if not rep.errors and not rep.warns:
        print("✓ A备份/B规范/C引用/D-MOC/E-README 全部通过")
    print(f"\n━━━ 结果: ERROR {len(rep.errors)} / WARN {len(rep.warns)} ━━━")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
