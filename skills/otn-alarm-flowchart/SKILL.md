---
name: otn-alarm-flowchart
description: Incrementally generate OTN/POTN alarm-handling flowcharts into the single drawio file `OTN告警性能知识库/05-流程图/告警处理流程图集.drawio`. Use when the user asks to add/generate a new alarm's processing flowchart (e.g. "增量生成XX流程图", "生成XX告警处理流程图", "加一个XX的流程图"). Drives the registry-based generator `gen_flow_library.py`, reuses public subprocesses, enforces occlusion-free layout, runs two-stage validation, and registers in the knowledge base.
---

# OTN 告警处理流程图增量生成

所有告警处理流程集中在**单文件多页面** drawio 图集。新增告警 = 在生成脚本注册表加页面 + 写构建函数 + 增量生成 + 两道校验 + 知识库登记。

## 关键文件（相对项目根）

- `gen_flow_library.py` — **入口**：聚合注册表、注入 PAGE_IDS、build_index/patch_index、main(生成+校验)。新增告警**不改这个文件**。
- `flowlib.py` — 共享库：`Page` 类、`STYLE_*` 常量、`ANCHOR` 字典（写 builder 时 import 用）。
- `tools/tools/flows/<告警>.py` — 每告警一个模块：builder 函数 + 本模块 `PAGES`/`INDEX_ENTRIES`。**新增告警 = 新建此文件**。现有同类 builder 是最佳模板（Read 对应模块）。
- `tools/tools/flows/__init__.py` — 按固定顺序聚合各模块注册表。新增告警要在此 `_MODULES` 加一行 import。
- `check_edges.py` — 深度遮挡检查器（补内置校验盲区）。
- `OTN告警性能知识库/02-告警处理/<告警名>.md` — 告警原文笔记（处理步骤来源）。
- `OTN告警性能知识库/05-流程图/_drawio生成规范.md` — 完整规范。

## 工作流（7 步）

### 1. 读告警笔记，拆页面
读 `02-告警处理/<告警名>.md`「处理步骤」。按职责拆页面，每页 5-13 节点（必要时到 17）：
- **主流程**：定位 → 预检/分流判断 → 子流程跳转 → 「处理后告警消除?」结果判断 → 结束
- **子流程**：一类排查（串行 判断+处理+回检），末尾「消除?」：是→end_ok，否→返回主流程
- 页面名 `<告警>-主流程` / `<告警>-本端排查` / ...，**不带数字前缀**

**页面数按流程复杂度定，不强求拆分**：
- 有分流/多类排查 → 主流程 + N 个子流程（如 ODU_LOF 3 页、RLOS 3 页）
- 纯单链硬件升级（定位→动作→「仍存在?」→下一动作→…→售后，无分流无子流程引用）→ **单页主流程即可**（参照 LASER_TF）。INDEX_ENTRIES 写「(1 页面)」。

### 2. 识别复用点（重要，避免重复造页）
先查 `tools/tools/flows/public.py` 里 `pub_*` 公共子流程能否复用：
- `pub_opwr`（公共-光功率检查）— 测量并分流 正常/过低(IOP_LOW)/过高(IOP_HIGH)。**凡"测光功率→过低过高→参照IOP_LOW/HIGH"一律复用它，不新建光功率处理页。**
- `pub_low` / `pub_high` / `pub_fiber` / `pub_lpwr`
- 复用 = 主流程放一个 `link="pub_xxx"` 跳转节点，不写 builder。

### 3. 新建告警模块（`tools/tools/flows/<告警>.py`）
新建一个模块文件，结构：
```python
"""<告警> 处理流程。源: 02-告警处理/<告警>.md。"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

def build_<key>_main():
    p = Page("<key>")
    ...
    return p

# 函数定义在前, PAGES 引用函数对象(非字符串)
PAGES = [("<key>", "<告警>-<职责>", build_<key>_main), ...]
INDEX_ENTRIES = [("<告警> 告警\n(N 子页面)", "<key>", "left")]
```
再到 `tools/tools/flows/__init__.py` 的 `_MODULES` 列表加一行 `from . import <告警>` 并按合适位置放入 `_MODULES`（顺序 = drawio 页面顺序 = 总入口导航顺序）。key 用短前缀如 `ll_main`。

### 4. 写 builder 函数（在新建的模块里）
用 Read 读**现有同类 builder**当模板，照搬其布局骨架再改内容（都在 `tools/flows/` 各模块里）：
- 主流程（定位+分流+结果判断+结束）→ `tools/tools/flows/odu_lof.py:build_odu_main` / `tools/tools/flows/rlos.py:build_rlos_main`
- 串行排查子流程（判断+处理+回检循环）→ `tools/tools/flows/odu_lof.py:build_odu_back` / `tools/tools/flows/rlos.py:build_rlos_local`
- 单页线性硬件升级（动作→「仍存在?」→下一动作，多条「否→end_ok」汇聚）→ `tools/tools/flows/laser_tf.py:build_laser_tf`（汇聚几何照搬 `tools/tools/flows/link_down.py:build_ld_main`）

每个 builder：`Page("<key>")` + `add_node/add_edge`（支持 `src_side/tgt_side/points`）。写完先过一遍下方「必守规则」。**布局防遮挡的几何手法见 `references/layout-patterns.md`。**

三类 builder 模板（按流程形态选）：
- **主流程（定位+分流+结果判断+结束）** → 模板 `build_odu_main` / `build_rlos_main`
- **串行排查子流程（判断+处理+回检循环，两列布局）** → 模板 `build_odu_back` / `build_rlos_local`
- **单页线性硬件升级（动作→「仍存在?」→下一动作，多条「否→end_ok」汇聚）** → 模板 `build_laser_tf`（汇聚用 3 独立通道 top/left/bottom，照搬 `build_ld_main` 的汇聚几何）

### 5. 增量生成
```bash
python3 tools/gen_flow_library.py          # 增量（默认）：已有页全保留，只加新页 + 总入口补丁
```
**绝不默认 `--force`**（会覆盖所有页 + 用户在 drawio 的手动修改）。改某页逻辑用 `--update <key>`。

### 6. 两道校验（都必跑，全 0 才算完成）
```bash
python3 tools/gen_flow_library.py 2>&1 | grep -E "页面数|id重复|emoji|跳转链接|边穿越|边方向"
python3 tools/check_edges.py
```
- 内置：单页id重复 / emoji / 跳转链接无效 / 边穿越节点 / 边方向冲突 **全必须 0**
- 深度 `check_edges.py`：**A(穿入端点节点)=0 必须**；**C(标签压节点)=0 必须**；B 若全是"多成功分支→单结束节点"同向合流可接受，**独立边重叠必须修**。修法见 `references/layout-patterns.md`。

**「全 0」指你本次新增/修改的页面**。若校验报出**其他已有页面**的预存在问题（可能是用户在 drawio 手动改边、或历史遗留）：
- **不要擅自动他页**（增量模式下他页应原样保留；改他页逻辑须 `--update <key>` 且会丢弃该页手动修改）。
- 在最终报告里把预存在问题列给用户，由用户决定是否单独处理。本次任务的"完成"只要求你新增的页面干净。

### 7. 登记 + 提交
- `OTN告警性能知识库/README.md`「处理流程图」段加该告警一行
- `02-告警处理/<告警名>.md` 顶部 blockquote 后加：`> **可视化处理流程图**：见 [[告警处理流程图集|告警处理流程图集]]（从「总入口」进入 <告警>-主流程…）`
- `git add`：生成脚本、drawio 文件、README、告警笔记。**不提交** `.obsidian/graph.json`（已 gitignore）和 `*.drawio.bak`。

## 必守规则（违反必返工）

1. **不压缩逻辑**：原文每个判断/动作都成节点；「判断菱形+处理+回检」完整保留。
2. **引用必须展开**：「参照某告警/附录」→ 可跳转子流程页 或 复用公共页，**不得压成文字节点**。
3. **子流程后必判结果**：子流程内部末尾 + 调用方每个跳转之后，都要「处理后告警消除?」判断。
4. **公共子流程返回通用**：返回节点用「返回调用流程」link 指总入口 `index`，**不写死调用方名**。
5. **连线防遮挡**：每条边指定出入锚点；**汇聚通道 x 坐标必须在结束节点外侧**（落在节点内部→drawio 渲染竖线穿节点，内置校验漏检）；多分支入同节点用 `l_a/l_b/l_c/l_d` 错位左入或不同边入。
6. **id 全局唯一**：增量补丁生成的新 cell id 必须先扫描已有 id 再取名（绝不用"从 0 起的局部计数器"；内置「单页id重复」检查兜底）。
7. **零 emoji**；**固定语义色**（用 `STYLE_*` 常量，不可改色值）。
8. **增量优先**：默认增量模式保留已有页；用户在 drawio 的手动修改永不覆盖。

## 详细参考
- 防遮挡布局几何手法（通道/锚点/汇聚模式）→ `references/layout-patterns.md`
- 完整规范 → `OTN告警性能知识库/05-流程图/_drawio生成规范.md`
