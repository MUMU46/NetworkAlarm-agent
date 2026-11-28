# SOP↔流程图 双向校验清单

SOP 草稿完成后，用本清单逐项核对它与该告警 drawio 流程图的一致性。**任一不通过都要修**（缺漏互补）。

## 一、提取该告警的流程图内容

### 1. 找出该告警的所有页面
```bash
DRAWIO="OTN告警性能知识库/05-流程图/告警处理流程图集.drawio"
# 用告警前缀(如 OTU_LOF / ODU_LOF / RLOS)查页面名
grep -oP 'name="[^"]*<前缀>[^"]*"' "$DRAWIO"
# 再看引用的公共子流程页
grep -oP 'name="公共[^"]*"' "$DRAWIO"
```

### 2. 提取每页的节点 + 边（XML 解析）
用 Python 解析，把节点 label、边、UserObject(link/risk_level/risk_note) 全部dump 出来逐节比对。模板：
```python
import re
from xml.etree import ElementTree as ET
tree = ET.parse('OTN告警性能知识库/05-流程图/告警处理流程图集.drawio')
for dia in tree.iter('diagram'):
    if dia.get('name') not in {'<页面名1>', '<页面名2>', ...}:  # 只看该告警相关页
        continue
    m = dia.find('mxGraphModel'); r = m.find('root')
    lab = {}
    for c in r.iter():
        cid = c.get('id')
        if cid and cid not in lab:
            l = c.get('label') or c.get('value') or ''
            lab[cid] = re.sub(r'\s+', ' ', l.replace('\n', ' ')).strip()
    print('===', dia.get('name'), '===')
    for c in r.findall('mxCell'):
        if c.get('edge') == '1':
            s, t = c.get('source'), c.get('target')
            print(f'  [{lab.get(s,s)[:22]}] --{c.get("value","")}--> [{lab.get(t,t)[:22]}]')
```
> 注意：link/risk_level/risk_note 在 `<UserObject>` 上、geometry 在子 `<mxCell>`，`r.iter()` 递归才能取全；UserObject 节点 id 在 UserObject 自身属性。

## 二、逐项校验清单

对「原文处理步骤」与「流程图节点」与「SOP 步骤」三方做三角核对：

| # | 校验点 | 通过标准 | 不通过的修法 |
|---|--------|---------|-------------|
| 1 | **原文每步有流程图节点** | 原文 a/b/c/d… 每步在流程图都有对应节点/子页 | 流程图压缩了→补节点（改 py 源） |
| 2 | **原文每步有 SOP 步骤** | 原文每步在 SOP 都有可执行节 | SOP 漏了→补 SOP 节 |
| 3 | **流程图每个节点有 SOP 对应** | 流程图节点（尤其现象分支/子流程）SOP 都覆盖 | SOP 漏了→补（最易漏，如色散补偿） |
| 4 | **引用子流程都展开** | 流程图=可跳转子页；SOP=子流程表格，不是文字提示 | 压成文字→展开 |
| 5 | **高危操作都标注** | 环回/换盘/换光模块/换法兰盘/光缆抢修：流程图=红框(risk_level)；SOP=标高危 | 漏标→检查是否命中 HIGH_RISK_RULES 关键词（子串匹配！） |
| 6 | **伴随告警正确** | 按上报位置：线路盘上报→观察 SM_BDI/PM_BDI；支路侧上报→观察 ODU_AIS | 错→改（参考告警信号流图） |
| 7 | **页码/章节准确** | 流程图注释页码/章节 == KB 笔记 frontmatter（源页码/章节） | 过时(B06残留等)→更新 |
| 8 | **条件完整** | 原文「A 或 B」类原因，流程图判断与 SOP 都覆盖两者 | 漏一项→补（如「光功率异常或信噪比异常」） |
| 9 | **公共子流程完整** | IOP_LOW(9步)/IOP_HIGH(5步)等公共页未压缩原文字步（如换盘） | 压缩了→补回（改 public.py） |
| 10 | **结果判断闭环** | 子流程末尾 + 调用方每跳转后都有「处理后告警消除?」 | 缺→补 |

## 三、OTU_LOF 首次校验发现的 7 处偏差（案例，commit 59a53a8）

作为校验清单的实战范例——这些都是只查单侧会漏的典型：

| # | 偏差 | 方向 | 修法 |
|---|------|------|------|
| ① | pub_low 漏「更换机盘」(IOP_LOW 步骤8) | 流程图缺 | public.py 补节点+边 |
| ② | pub_high 漏「更换机盘」(IOP_HIGH 步骤4) | 流程图缺 | public.py 补节点+边 |
| ③ | 光功率判断漏「信噪比」(原因2: 光功率异常**或**信噪比异常) | 流程图缺 | otu_lof.py 判断节点文字加信噪比 |
| ④ | 支路侧环回对端写「线路盘」(应为泛称「对应机盘」) | 流程图错 | otu_lof.py 改用词 |
| ⑤ | SOP 多波排查漏「色散补偿/DCM」(原因6) | **SOP 缺**（流程图反有） | SOP 补 5.6 子节 |
| ⑥ | 页码注释 p358/章节6.185 是 B06 残留 | 流程图过时 | otu_lof.py 改 p370/6.193 |
| ⑦ | 环回节点 risk_note 缺「按需串接衰减器」提示 | 流程图缺 | flowlib.py HIGH_RISK_RULES 环回规则补 |

**附带发现**：「更换告警机盘」因「告警」夹中间不匹配关键词「更换机盘」，全文件 8 处换盘节点漏标红框→补关键词修复。

**教训**：⑤ 是反向的（SOP 缺、流程图全）——证明必须双向查，不能只信一侧。
