#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
js_check.py — sop_web.html 内联脚本语法校验 (零 node 依赖, 用 esprima 解析)。

esprima 4.0.1 不认 ?? 与 ?. (ES2020): 校验前做语法等价降级 (??→||, ?.→.), 语义不变。
用法: python3 tools/js_check.py    (需 pip install -r requirements-dev.txt)
"""
import re
import sys

import esprima

_ROOT = __import__("pathlib").Path(__file__).resolve().parent.parent


def main():
    html = (_ROOT / "tools/sop_web.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script>([\s\S]*?)</script>", html)
    if not scripts:
        sys.exit("sop_web.html 未找到 <script> 块")
    for i, s in enumerate(scripts, 1):
        s2 = s.replace("??", "||").replace("?.", ".")  # esprima 4.0.1 不认 ES2020 语法
        try:
            esprima.parseScript(s2)
            print(f"  script 块{i}: OK")
        except Exception as e:
            print(f"  script 块{i}: 语法错误 {e}")
            sys.exit(1)
    print("sop_web.html JS 语法全过 (esprima)")


if __name__ == "__main__":
    main()
