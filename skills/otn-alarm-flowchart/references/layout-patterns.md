# 布局几何手法（防遮挡）

drawio 用 `edgeStyle=orthogonalEdgeStyle` 正交布线。内置校验的「边穿越节点」检测会**跳过连线的源/目标节点**，所以"汇聚通道穿过结束节点"这类最常见遮挡会漏检——必须按下方手法从源头避免，并以 `check_edges.py`（A 类=0）兜底确认。

## 坐标约定（沿用现有 builder）

- 主流程中线 `CX = 460`
- 两列子流程：判断列 `QX = 200`，动作列 `AX = 560`（间距 360，足够走线）
- 行距 `DY ≈ 95~120`（决策 h=75/动作 h=65，留回检空间）
- 节点中线 = top + h/2（决策 h75→+37, h80→+40, h90→+45；动作 h55→+27, h65→+32）

## 模式 1：回检循环（判断→处理→回检）

适用："X 异常？是→处理→再确认"。判断在左列(QX)，处理在右列(AX)。

```python
q = p.add_node("X 是否异常?", STYLE_DECISION, x=QX, y=Y, w=200, h=75)
a = p.add_node("处理 X", STYLE_ACTION, x=AX, y=Y+3, w=210, h=65)
p.add_edge(q, a, label="是", src_side="right", tgt_side="left")
# 回检: a 顶部出 → 上绕到 q 右边沿上方 → 下行入 q 右侧
p.add_edge(a, q, src_side="top", tgt_side="right",
           points=[(AX+105, Y-3), (QX+200, Y-3)])   # Y-3 在 q 顶部之上, 两点 x=动作中线/判断右边沿
p.add_edge(q, <下一节点>, label="否", src_side="bottom", tgt_side="top")
```
**要点**：回检横线 y 必须在判断顶部**之上**（`Y-3`），x 落在判断**右边沿**（`QX+200`，不是任意值），下行段沿右边沿入右侧锚点。✗ 若 x 落在判断内部 → 竖线穿判断本体。

## 模式 2：汇聚通道必须避开结束节点（最高频遮挡）

✗ **错误**：多条"是→end_ok"共用竖直通道 x=700，而 end_ok 在 x[670,840] → 通道落在 end_ok 内部 → 竖线穿节点（内置校验漏检，因 end_ok 是目标节点）。

✓ **正确**：通道 x 在结束节点**外侧**（左/右），入点用不同边或错位：

```python
# 3 条"是"边分别走 3 条独立通道入 end_ok 三个不同边, 零合流重叠
end_ok = p.add_node("业务恢复", STYLE_END_OK, x=670, y=250, w=170, h=60)  # x[670,840]
# q1(CX列, y345) -> end_ok 底部: 通道 x=755(end_ok 中线), 从下方入
p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="bottom", points=[(755, 345)])
# q2(y525) -> end_ok 左侧: 通道 x=635(end_ok 左外)
p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="left", points=[(635, 525), (635, 280)])
# q3(y705) -> end_ok 右侧: 通道 x=860(end_ok 右外)
p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="right", points=[(860, 705), (860, 280)])
```

**判断→结束节点的通用干净走法**：在判断中线 y 直接横到结束节点顶部中线 x，再下落入顶：
```python
p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top",
           points=[(end_ok_center_x, q_done_center_y)])   # 单 waypoint, 横到顶部中线再下落
```
注意下落竖段落在结束节点顶部锚点上（不穿入）；waypoint 的 y 用判断中线（不是结束节点内部 y）。

## 模式 3：多分支入同一节点 —— 错位或不同边

`ANCHOR` 字典已提供错位左入：`l_a`(entryY=0.2) / `l_b`(0.4) / `l_c`(0.6) / `l_d`(0.8)。串行多分支汇聚到同一结束节点时，各边第二条 waypoint 的 y 要对齐各自 entryY 对应的入点 y。

```python
end_ok_y = ...; end_ok_h = 55
# 4 条 d 边分别用 l_a/l_b/l_c/l_d, 第 2 个 waypoint y = end_ok_y + entryY*end_ok_h
p.add_edge(d1, end_ok, ..., tgt_side="l_a", points=[(ch_x, d1_y), (ch_x, end_ok_y + 0.2*55)])
```
通道竖线仍会共线（同向合流），但入点错开 → 视觉是"一条合流干线 + 错位支管"，`check_edges.py` 的 B 类会标"汇聚同源/同目标(可接受)"。

## 模式 4：子流程两路汇入结果判断

主流程分流后两个跳转节点 → 一个 `q_done`。两路从**上方**汇入 `q_done` 左右两侧（不要从同一侧，会与 `q_done→end` 出边共线）：

```python
j_back  # 右跳转, j_panel  # 左跳转, 都在 q_done 上方一行
p.add_edge(j_back, q_done, src_side="bottom", tgt_side="right",
           points=[(j_back_center_x, q_done_top-15), (q_done_right_edge, q_done_top-15)])   # 从上方入右
p.add_edge(j_panel, q_done, src_side="bottom", tgt_side="left",
           points=[(j_panel_center_x, q_done_top-15), (q_done_left_edge, q_done_top-15)])  # 从上方入左
```
**要点**：汇入横线 y 在 `q_done` 顶部之上；下行段沿 `q_done` 左/右边沿入侧锚点。这样 `q_done→end_ok`(右出)/`q_done→end_b`(底出或左出) 才不会与汇入边共线。

## 模式 5：N 分支判断的出口分配

一个判断菱形多出口时，每个出口用**不同锚点**（内置「边方向冲突」检查要求同源出边/同目标入边方向互斥）：
- 2 分支：`bottom`(是) / `right`(否)
- 3 分支：`left` / `bottom` / `right`（如"过低过高/正常/收不到光"）
- 自定义偏移锚点：`b_left`(exitX=0.2,exitY=1) / `b_right`(0.8,1)

## 模式 6：跳转节点（跨页）

```python
j = p.add_node("子流程: XX排查", STYLE_JUMP, x=..., y=..., w=290, h=55, link="<目标页key>")
```
`link` 写目标页的 **key**（不是 id），`add_node` 内部转成 `data:page/d,page_<key>`。STYLE_JUMP（紫虚线）专用于跨页跳转。返回类跳转 link 指总入口 key `"index"`。

## 自检清单（写完 builder、生成后逐条核对）

- [ ] 每条汇聚/回检边的 waypoint x 是否落在某节点内部？（通道在结束节点外侧吗？）
- [ ] 多分支入同节点是否用了不同边 / l_a-d 错位？
- [ ] 判断多出口是否每个不同锚点？
- [ ] 回检横线 y 在判断顶部之上？x 落在判断右边沿？
- [ ] 跑 `check_edges.py`：A=0、C=0、B 无"独立边重叠"？
