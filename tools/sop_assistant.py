#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_assistant.py — 自然语言告警处理助手 (LLM 层, 路由仍走确定性引擎)。

设计原则: LLM 只做输入理解与结论解读, **不参与路由决策**——告警提取后
诊断/向导全部走 sop_diagnose/sop_wizard 的确定性图引擎 (防漂移)。

用法:
  python3 tools/sop_assistant.py "线路盘报了 OTU_LOF，支路盘还有 ODU_AIS，帮我看看"
  python3 tools/sop_assistant.py                       # 交互模式

LLM 配置 (可选, 未配置时用正则回退提取), 优先级: 环境变量 > 配置文件 > 默认:
  1) 环境变量 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL  (或 OPENAI_API_KEY/OPENAI_BASE_URL/OPENAI_MODEL)
  2) 配置文件 (JSON): 项目根 llm_config.json, 或 ~/.config/otn-assistant/llm_config.json,
     或 SOP_LLM_CONFIG 指向的路径。格式:
        {"api_key": "sk-...", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini",
         "verify": false}          # verify:false = 内网自签名端点跳过证书验证 (默认验证);
                                    # 也可用环境变量 LLM_SSL_VERIFY=0 (env 优先)
     (llm_config.json 已加入 .gitignore, 密钥不入库)
"""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_GRAPH_DIR = _ROOT / "tools/sop_graph"

sys.path.insert(0, str(_ROOT / "tools"))
from sop_diagnose import load_index, normalize_alarm, print_diagnosis  # noqa: E402
from sop_wizard import load_sop, Wizard, finish  # noqa: E402

# 告警码 token: 允许小写与连字符 (OTU-LOF / otu_lof 均为合法写法; 2026-09-04
# 工单匹配会话发现旧版只认大写下划线, 「OTU-LOF」被拆成 OTU/LOF 两词错配 LOF)
CODE_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_/\-]{1,}")

# 告警码笔误归一 (2026-09-04 重点地市工单全量编辑距离≤1扫描所得, 每个误码唯一候选)
TYPO_ALIASES = {
    "OUT_LOF": "OTU_LOF", "TOU_LOF": "OTU_LOF",
    "DBL_FAI": "DBL_FAIL", "SM_DBI": "SM_BDI", "LIK_LOS": "LINK_LOS",
}

# 现网惯用名 → 告警码 (工单/运维口述与手册标准名不一致的显式映射, 确定性、可复核;
# 依据重点地市工单 820 行人工核对, 2026-09-04)。码不存在时自动跳过 (多库索引过滤)。
FIELD_ALIASES = [
    (r"连接信号丢失", ["LINK_LOS"],
     "现网惯用名「连接信号丢失」→ 链路信号丢失告警"),
    (r"连接确认信号丢失", ["LOC"],
     "现网惯用名「连接确认信号丢失」→ 对端连接确认信号丢失告警"),
    (r"连接信号中断|信号连接中断", ["LINK_DOWN"],
     "现网惯用名「连接信号中断」(词序倒写) → 信号连接中断告警"),
    (r"指针(调整)?越限|正(指针)?调整越限|负(指针)?调整越限",
     ["AU_PPJE_ALARM", "AU_NPJE_ALARM"],
     "现网惯用名「指针(调整)越限」→ 指针正/负调整越限告警"),
    (r"指针丢失", ["AU_LOP"],
     "现网惯用名「指针丢失」(省略 AU 前缀) → AU 指针丢失告警"),
    (r"偏流(越限|过限)", ["PUMP_CCT"],
     "现网惯用名「偏流越限」→ 泵浦激光器偏流过限告警"),
    (r"电源故障(告警)?", ["POWERALM"],
     "现网惯用名「电源故障」→ 盘内关键电压告警"),
    (r"单盘失效|本盘失效|设备故障告警", ["FAIL"],
     "现网惯用名「单盘/本盘失效、设备故障告警」→ 机盘故障告警"),
    (r"环回告警|上报环回", ["LOOP", "LOOPL"],
     "现网惯用名「环回告警」→ 设备环回/线路环回控制告警族"),
    (r"远端缺陷", ["RDI", "REM_FAULT"],
     "现网惯用名「远端缺陷告警」→ 远端故障指示/以太网远端缺陷 (两候选供核对)"),
    (r"光开关(告警|切换|失效|异常|锁定)", ["OSW_FAIL", "OSW_LOCK"],
     "现网惯用名「光开关(切换失效)告警」→ 光开关告警族 (须带告警/切换语境)"),
    (r"载荷不匹配|净荷不匹配", ["OPU_PLM"],
     "现网惯用名「载荷不匹配」→ OPU净荷类型失配"),
    (r"再生段标识适配", ["RS_TIM"],
     "现网惯用名「再生段标识适配告警」→ 再生段踪迹标识失配"),
    (r"发送失效", ["LASER_TF"],
     "现网惯用名「(波长模块)发送失效」→ 激光器发送失效告警"),
    (r"单盘通信中断|盘通信中断", ["COMFAIL"],
     "现网惯用名「单盘通信中断」→ 机盘通信中断告警 (一字之差)"),
    (r"K1K2失配", ["K1K2_MISMATCH"],
     "现网惯用名「K1K2失配告警」→ K1、K2字节失配"),
    (r"电源防雷|防雷模块失效", ["POWER_LIGHTNING_FAIL", "PDP_LIGHTNING_FAIL"],
     "现网惯用名「电源防雷模块失效」→ 电源盘/PDP防雷模块失效告警"),
    (r"GFP_LOF", ["GFP_LFD"],
     "现网惯用名「GFP_LOF」→ GFP帧定界丢失告警"),
    (r"输入时钟丢失", ["CLKIN_LOS"], "现网词序「输入时钟丢失」→ 时钟输入信号丢失"),
    (r"备用5V电源告警", ["BAK_5V_FAIL"], "口语「备用5V电源告警」→ 电源盘备用5V模块失效"),
    (r"(板卡|单盘|盘)报?不在位告警|模块不在位", ["CARD_ABSENT", "OTRX_ABSENT"],
     "口语「板卡/单盘报不在位告警」→ 盘/光模块不在位"),
    (r"PTP时钟失锁", ["PTP_CLOCK_UNLOCK"], "词序变体「PTP时钟失锁」→ PTP时间失锁"),
    (r"发送失败|发送异常", ["LASER_TF"], "现网写「发送失败/发送异常」→ 激光器发送失效"),
    (r"通信中断告警", ["COMFAIL"], "「上报/闪报通信中断告警」省略主语 → 机盘通信中断"),
    (r"[Ff]ailed告警", ["FAIL"], "混写「Failed告警」→ 机盘故障"),
    (r"(上报|报|闪报)设备故障", ["FAIL"], "「上报设备故障」无告警后缀 → 机盘故障"),
    (r"(?<![A-Za-z])SSF(?![A-Za-z])", ["OTU_SSF"], "裸写「SSF及LOF」→ OTU服务层信号失效"),
    (r"激光器关断", ["LASER_OFF", "LASER_CUT"], "裸写「激光器关断」未分软硬 → 软/硬关断两候选"),
    (r"输入光功率(过高|过低)", ["IOP_HIGH", "IOP_LOW"], "直陈「输入光功率过高/过低」→ IOP 族"),
    (r"(?i)(?<![A-Za-z])OTU[ \-]?LOF(?![A-Za-z])", ["OTU_LOF"], "空格/裸写「OTU LOF」→ OTU帧丢失"),
    (r"(?i)(?<![A-Za-z])ODU[ \-]?LOF(?![A-Za-z])", ["ODU_LOF"], "空格/裸写「ODU LOF/odu lof」→ ODU帧丢失"),
    (r"(?<![A-Za-z_])[Tt][Ii][Mm]告警", ["SM_TIM", "RS_TIM"],
     "现网惯用名「tim告警」→ SM/RS踪迹标识失配告警"),
]

# B08 泛化名/共用后缀拉黑: 这些变体做子串匹配会跨域抢命中 (2026-09-04 工单会话
# 实锤: 「温度过高告警」被 DCVOLOVER 的「过高告警」变体抢走、「电压过低告警」被
# TEMP_LOW 抢走、「连接信号丢失」被 LOS 抢走); 具体复合词走 FIELD_ALIASES 归位。
GENERIC_NAME_BLACKLIST = {"过高告警", "过低告警", "信号丢失"}

# 索引派生缓存 (id(index) → index 引用 + 派生结构), 索引对象进程内常驻只读
_INDEX_CACHE = {}


def _index_derived(index):
    """→ (known 集合, 全名变体索引, 共享短词表)。全名变体取 {变体, 去告警级后缀基名}
    中长度≥4 且未被黑名单命中者; 变体本身或其基名是泛化词则整组拉黑。"""
    ent = _INDEX_CACHE.get(id(index))
    if ent and ent[0] is index:
        return ent[1]
    known = set(index.get("relations", {})) | set(index.get("alarms", {}))
    names = index.get("names") or {}
    full = {}
    for code, variants in (names.get("full") or {}).items():
        for v in variants:
            if not v:
                continue
            base = re.split(r"[（(告警]", v)[0].strip()
            if base in GENERIC_NAME_BLACKLIST or v in GENERIC_NAME_BLACKLIST:
                continue
            for alias in {v, base}:
                if len(alias) >= 4 and alias not in GENERIC_NAME_BLACKLIST:
                    full.setdefault(alias, set()).add(code)
    short = names.get("short") or {}
    derived = (known, full, short)
    _INDEX_CACHE[id(index)] = (index, derived)
    return derived


def _code_like(raw):
    """token 是否具备告警码形态: 含分隔符/数字, 或整词大写 —— 排除自由文本里的
    普通小写英文词 (如 ping/switch) 进码匹配与近邻归正。"""
    return ("_" in raw or "-" in raw or "/" in raw
            or any(c.isdigit() for c in raw) or raw.isupper())


def _edit_le1(a, b):
    """Damerau-Levenshtein 距离是否 ≤1 (含相邻换位; 仅判定, 不算完整距离)。
    码值先经精确/笔误表, 近邻只兜未知名, 且要求唯一候选, 不会改写真实码。"""
    if abs(len(a) - len(b)) > 1:
        return False
    if a == b:
        return True
    if len(a) > len(b):
        a, b = b, a                    # a 为短者
    if len(a) == len(b):               # 等长: 恰一处替换, 或一处相邻换位
        diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        if len(diff) == 1:
            return True
        return (len(diff) == 2 and diff[1] == diff[0] + 1
                and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    skipped = False                    # b 比 a 长 1: 删除一个字符可相等
    i = j = 0
    while i < len(a):
        if a[i] == b[j]:
            i += 1
            j += 1
        elif skipped:
            return False
        else:
            skipped = True
            j += 1
    return True


# ---------------- LLM (OpenAI 兼容, 无 key 时回退) ----------------
CONFIG_CANDIDATES = [
    Path(os.environ.get("SOP_LLM_CONFIG", "")),            # 显式指定路径
    Path(__file__).resolve().parent.parent / "llm_config.json",  # 项目根
    Path.home() / ".config" / "otn-assistant" / "llm_config.json",
]


def _read_config_file():
    for p in CONFIG_CANDIDATES:
        if p and p.is_file():
            try:
                if os.name == "posix":
                    mode = p.stat().st_mode & 0o077
                    if mode:
                        print(f"  [安全提示] LLM 配置文件权限过宽 {oct(p.stat().st_mode & 0o777)}"
                              f" (建议 chmod 600): {p}", file=sys.stderr)
                cfg = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(cfg, dict):
                    cfg["_source"] = str(p)
                    return cfg
            except Exception as e:
                print(f"  [配置文件读取失败 {p}: {e}]", file=sys.stderr)
    return {}


def llm_config():
    """LLM 配置, 优先级: 环境变量 > 配置文件 > 默认值。返回 (key, base_url, model, source)。"""
    key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
    base = os.environ.get("LLM_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
    model = os.environ.get("LLM_MODEL") or os.environ.get("OPENAI_MODEL")
    if key and base:
        return key, base.rstrip("/"), model or "gpt-4o-mini", "环境变量"
    cfg = _read_config_file()
    key = key or cfg.get("api_key")
    base = base or cfg.get("base_url") or "https://api.openai.com/v1"
    model = model or cfg.get("model") or "gpt-4o-mini"
    source = cfg.get("_source", "环境变量" if key else "默认")
    if key and cfg.get("_source"):
        source = f"配置文件 {cfg['_source']}"
    return key, base.rstrip("/"), model, source


def _norm_base(url):
    """base_url 归一: OpenAI 兼容端点根(如 http://host:1234)自动补 /v1;
    已带版本路径(/v1 等)则原样。"""
    url = url.rstrip("/")
    from urllib.parse import urlparse
    p = urlparse(url)
    if p.path in ("", "/v1", "/v2", "/v3", "/api"):
        return url if p.path else url + "/v1"
    return url


_LLM_STATE = {"ok": None, "at": None, "err": ""}   # 最近一次调用结果 (供状态灯/诊断展示)


def llm_state():
    """最近一次 LLM 调用状态: ok=True/False/None(未调用), at=时间戳, err=错误摘要。"""
    import time
    s = dict(_LLM_STATE)
    if s["at"] is not None:
        s["age"] = round(time.time() - s["at"])
    return s


def ssl_context():
    """LLM 端点 SSL 证书验证上下文。内网自签名端点可关闭验证:
    env LLM_SSL_VERIFY=0/false/no/off 或 配置 verify:false; 默认验证 (安全)。
    返回 None 用 urllib 默认验证; 否则返回不验证的 context (跳过证书校验)。"""
    import ssl
    env = os.environ.get("LLM_SSL_VERIFY")
    if env is not None:
        verify = env.strip().lower() not in ("0", "false", "no", "off")
    else:
        verify = bool(_read_config_file().get("verify", True))
    if verify:
        return None
    return ssl._create_unverified_context()


def llm_chat(messages, temperature=0):
    """OpenAI 兼容 chat 调用。交互路径延迟预算 (2026-08-21): 超时默认 8s/单次尝试
    (LLM_TIMEOUT / LLM_RETRIES 可覆盖), 连续失败 60s 熔断直接回退 —— 端点慢时
    「分析中」不再卡 30s×2。失败回退 None (调用方有确定性兜底)。"""
    import time
    key, base, model, _ = llm_config()
    if not key:
        _LLM_STATE.update({"ok": False, "at": time.time(), "err": "未配置密钥"})
        return None
    now = time.time()
    if now < _LLM_STATE.get("break_until", 0):
        return None          # 熔断中: 上次失败后 60s 内不再等 LLM
    timeout = float(os.environ.get("LLM_TIMEOUT", "8"))
    retries = int(os.environ.get("LLM_RETRIES", "1"))
    req = urllib.request.Request(
        _norm_base(base) + "/chat/completions",
        data=json.dumps({"model": model, "messages": messages, "temperature": temperature}).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    last_err = None
    ctx = ssl_context()
    for attempt in range(max(1, retries)):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                out = json.loads(r.read())["choices"][0]["message"]["content"]
                _LLM_STATE.update({"ok": True, "at": time.time(), "err": "",
                                   "break_until": 0})
                return out
        except Exception as e:
            last_err = e
            if attempt + 1 < max(1, retries):
                time.sleep(0.5)  # 重试前短暂退避
    _LLM_STATE.update({"ok": False, "at": time.time(),
                       "err": str(last_err)[:80],
                       "break_until": time.time() + 60})
    print(f"  [LLM 调用失败({timeout}s 超时, 60s 内熔断), 回退本地解析: {last_err}]",
          file=sys.stderr)
    return None


def llm_extract_alarms(text, index):
    """LLM 提取告警代码 → JSON 数组; 失败返回 None (走本地兜底)。"""
    prompt = ("从用户的网管告警描述中提取所有出现的告警, 只输出 JSON 字符串数组。"
              "告警代码形如 OTU_LOF、ODU_AIS 等大写字母数字下划线组合; "
              "输入中出现告警的中文全称时翻译为对应代码 (如「ODU帧丢失告警」→ ODU_LOF, "
              "「输入光功率过高」→ IOP_HIGH); 没有告警时输出 []。不要输出任何其他内容。")
    out = llm_chat([{"role": "system", "content": prompt}, {"role": "user", "content": text}])
    if not out:
        return None
    m = re.search(r"\[.*\]", out, re.S)
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def regex_extract_detail(text, index):
    """告警码确定性直查 → {code: 命中依据}。
    归一(-→_) 精确命中优先 → 去下划线唯一命中 → 笔误表归正 → 唯一近邻归正
    (Damerau≤1, token≥6 字符; 去下划线多义时放弃 —— LOOP_L/LOOPL 共键教训,
    2026-09-04 工单会话: 去下划线归一曾把 LOOP_L 静默吞成 LOOPL)。"""
    known, _, _ = _index_derived(index)
    out = {}
    for m in CODE_TOKEN_RE.finditer(text or ""):
        raw = m.group(0)
        if not _code_like(raw):
            # 纯小写码 + 紧邻中文「告警」(如「上报fail告警」「闪报los告警」) 放行 ——
            # 2026-09-04 工单评测: 裸小写词仍排除 (unm/mongodb 为网管进程名, 行489)
            tail = (text or "")[m.end():m.end() + 4]
            if re.match(r"^[\s,，:：、]{0,1}告警", tail):
                pass
            elif len(raw) >= 6:
                # 无分隔符小写长 token 仅允许去下划线唯一命中 (linklos→LINK_LOS,
                # 行134); 不进精确/笔误/近邻链 —— switch/mongodb 等普通英文词零误入
                tok0 = raw.upper()
                stripped0 = [k for k in known
                             if k.upper().replace("_", "") == tok0]
                if len(stripped0) == 1:
                    out.setdefault(stripped0[0],
                                   f"告警码直查(无分隔符{raw}→{stripped0[0]})")
                continue
            else:
                continue
        for part in raw.split("/"):
            tok = part.upper().replace("-", "_").strip("_")
            if len(tok) < 3:
                continue
            hit, why = None, "告警码直查"
            if tok in known:
                hit = tok
            else:
                stripped = [k for k in known
                            if k.upper().replace("_", "") == tok.replace("_", "")]
                if len(stripped) == 1:
                    hit, why = stripped[0], "告警码直查(无分隔符)"
                elif tok in TYPO_ALIASES and TYPO_ALIASES[tok] in known:
                    hit = TYPO_ALIASES[tok]
                    why = f"笔误归正 {part}→{hit}"
                elif len(tok) >= 6:
                    near = [k for k in known if _edit_le1(tok, k)]
                    if len(near) == 1:
                        hit = near[0]
                        why = f"近邻归正 {part}→{hit} (单字符差/换位)"
            if hit:
                out.setdefault(hit, why)
    return out


def regex_extract_alarms(text, index):
    """正则回退: 文本 token 与已知告警键归一匹配 (最长优先)。"""
    return list(regex_extract_detail(text, index))


def name_extract_detail(text, index):
    """中文全称/简称匹配 (确定性字典) → {code: 命中依据}。
    全名变体(≥4字, 泛化名拉黑)与现网惯用名 FIELD_ALIASES 先行; 两者均无命中才用
    共享短词兜底 —— 泛化名跨域抢命中 (「连接信号丢失」→LOS) 由黑名单+分层门禁阻断。"""
    known, full, short = _index_derived(index)
    norm = re.sub(r"[\s\u3000]+", "", text or "")
    ev = {}
    for alias in sorted(full, key=len, reverse=True):
        if alias in norm:
            for c in sorted(full[alias]):
                ev.setdefault(c, f"中文名「{alias}」")
    for pat, codes, why in FIELD_ALIASES:
        if re.search(pat, norm):
            for c in codes:
                if c in known:
                    ev.setdefault(c, why)
    if ev:
        return ev
    for word in sorted(short, key=len, reverse=True):
        if word and word in norm:
            for c in short[word]:
                ev.setdefault(c, f"共享短词「{word}」")
    return ev


def name_extract_alarms(text, index):
    """中文全称/简称匹配 (确定性字典): 全名变体精确优先, 全名无命中才用共享短词兜底。"""
    return list(name_extract_detail(text, index))


def extract_alarms_detail(text, index):
    """LLM + 正则 + 中文名 三路并集 (同 extract_alarms), 并给出每个告警的命中依据
    (why: 告警码直查/笔误归正/近邻归正/中文名/现网惯用名/共享短词/LLM 提取),
    供 API/前端向用户解释「为什么识别到它」(可复核, 2026-09-04)。"""
    rx = regex_extract_detail(text, index)
    nm = name_extract_detail(text, index)
    ev = {}
    for code, why in list(rx.items()) + list(nm.items()):
        ev.setdefault(code, why)
    local = list(ev)
    known = set(index.get("alarms", {})) | set(index.get("relations", {}))
    local_known = [a for a in local if a in known]
    norm = re.sub(r"[\s\u3000]+", "", text)
    llm = None
    if not local_known or os.environ.get("LLM_ALWAYS") \
            or _uncovered_hint_words(norm, local_known, index):
        llm = llm_extract_alarms(text, index) if llm_config()[0] else None
    merged = list(dict.fromkeys([a for a in (llm or []) if a] + local))
    out, seen = [], set()
    for a in merged:
        na = normalize_alarm(index, a)
        if na in known and na not in seen:
            seen.add(na)
            out.append({"alarm": na, "why": ev.get(a, "LLM 提取")})
    return out


def extract_alarms(text, index):
    """LLM + 正则 + 中文名 三路并集: LLM 理解口语, 正则/中文名精确匹配已知键 (不会编造);
    结果过滤到已知告警键集, 消除 LLM 幻觉。
    本地优先短路 (2026-08-21): 正则/中文名已命中告警时直接返回, 不再同步等待 LLM
    (交互延迟从最坏 60s+ 降到毫秒级); 设 LLM_ALWAYS=1 恢复全量并集。
    本地命中但输入含**未被已命中告警解释的疑似告警词** (HINT_NOUNS, 如「OTU_LOF
    并且光功率太低」) 时补调 LLM 补全口语描述 (2026-08-21, 仍受 8s 预算/熔断约束)。"""
    return [d["alarm"] for d in extract_alarms_detail(text, index)]


# 疑似告警词 (域名词): 本地已命中告警时, 输入中还出现这些词且不被已命中告警
# 的中文名/短词字典解释 → 可能还有未提取的告警, 补调 LLM 理解口语。
HINT_NOUNS = (
    "光功率", "发光", "收光", "误码", "误块", "劣化", "越限", "丢包", "帧丢失",
    "复帧", "指针丢失", "信号丢失", "无光", "脱管", "通信", "中断", "不在位",
    "温度", "风扇", "散热", "电源", "电压", "时钟", "同步", "倒换", "保护",
    "失配", "踪迹", "锁定", "环回", "信噪比", "色散", "衰减", "激光器",
    "客户信号", "告警指示", "缺陷指示", "失效",
)


def _uncovered_hint_words(norm, found, index):
    """输入里的疑似告警词中, 哪些未被已命中告警解释 (代码/中文全名变体包含,
    或短词字典映射的告警与已命中有交集 → 视为已解释)。"""
    names = index.get("names") or {}
    full = names.get("full") or {}
    short = names.get("short") or {}
    covered = " ".join(found + [v for a in found for v in (full.get(a) or [])])
    out = []
    for w in HINT_NOUNS:
        if w not in norm or w in covered:
            continue
        codes = short.get(w) or []
        if codes and set(codes) & set(found):
            continue
        out.append(w)
    return out


# 现象关键词 → (现象入口标签, 入口说明, 关键词组, [关联告警])。
# 输入无法解析出告警代码时, 用现象词兜底给出「可能的告警/现象入口」候选,
# 明确告知为基于描述关键词的推测(非精确解析); 关联告警归一到已知键集后返回。
PHENOMENON_KEYWORDS = [
    ("误码/性能劣化", "误码/性能劣化排查-总入口",
     ("误码", "劣化", "误块", "误码率", "性能越限", "丢包", "漂波", "波道漂移", "错包", "CRC", "FEC", "GFP告警"),
     ("FEC_D_SD", "FEC_C_SD", "PM_BIP8_SD", "SM_BIP8_SD", "MS_SD")),
    ("业务中断/光路", "业务中断/光路中断排查-总入口",
     ("中断", "不通", "无光", "掉线", "信号丢失", "业务", "断网", "上不了", "失联",
      "闪断", "断纤", "光缆", "抢修", "恢复不了", "帧丢失", "帧失步"),
     ("OTU_LOF", "ODU_LOF", "RLOS", "LOS")),
    ("单盘脱管/通信", "单盘脱管/通信异常排查-总入口",
     ("脱管", "托管", "上管", "上管失败", "状态查不到", "性能读不到", "掉盘", "不在位", "通信异常", "通信中断", "离线",
      "连不上", "网管看不到", "吊死", "挂死"),
     ("CARD_ABSENT", "COMFAIL", "CC_FAIL", "MCOMFAIL")),
    ("保护倒换", "保护倒换异常排查-总入口",
     ("倒换", "保护", "主备", "切换", "主用", "备用"),
     ("MANUAL_SWITCH", "FORCE_SWITCH")),
    ("光功率", "光功率检查(公共)",
     ("光功率", "衰耗", "衰减", "收光", "过强", "过弱", "发光", "光衰",
      "输出光", "输入光", "增益", "发光异常", "收光异常", "插损"),
     ("IOP_LOW", "IOP_HIGH", "GAIN_LOW", "OLS")),
    ("温度/风扇", "电源风扇温度排查-总入口",
     ("温度", "风扇", "散热", "防尘", "过热", "发烫", "高温", "风量", "停转",
      "壳温", "盘温"),
     ("CASETEMP_HIGH", "CARD_TCT", "FANALM", "DEV_TEMP_HIGH")),
    ("时钟同步", "时钟同步异常处理",
     ("时钟", "失步", "失锁", "时钟闪丢", "时钟丢失", "对时", "校时", "时间不准"),
     ("CLKIN_LOS", "PTP_CLOCK_UNLOCK")),
    ("电源/供电", "电源风扇温度排查-总入口",
     ("停电", "掉电", "下电", "不通电", "电源", "供电", "48V", "电压"),
     ("BAK_5V_FAIL", "POWER_LACK", "SHUT_DOWN_48V")),
    ("单盘/光模块异常", "单盘异常光模块激光器处理",
     ("光模块", "激光器", "单盘故障", "盘故障", "模块故障", "黑盘", "无法上电",
      "宕机", "死机", "重启"),
     ("LASER_TF", "FAIL", "BOARD_ERR", "OTRX_ABSENT")),
]

# 第二层兜底: 症状词 → 可能原因告警 (现象关键词也未命中时的高精度映射)。
SYMPTOM_ALARM_KEYWORDS = [
    (("红灯", "告警灯", "面板灯"), ("FAIL", "BOARD_ERR", "CARD_ABSENT")),
    (("上电", "复位后", "升级后"), ("GID_MISMATCH", "BOARD_ERR")),
    (("挖断", "断缆", "熔纤"), ("RLOS", "LINK_LOS", "FERF")),
    (("客户设备", "对接设备", "交换机", "客户侧"), ("CSF", "LOC_FAULT", "GFP_LFD")),
]

# 第三层兜底: 任何关键词都未命中时, 给常见根因告警短清单供逐个核对 (永远非空)。
COMMON_CAUSE_ALARMS = ("RLOS", "OTU_LOF", "ODU_LOF", "LINK_LOS", "MS_AIS",
                       "PM_BIP8_SD", "IOP_LOW", "IOP_HIGH", "COMFAIL", "FAIL")


# 否定守卫 (2026-09-05 工单现象级穷尽审查移植): 命中词前文 8 字内紧连
# 没有/未/不/无(无故/无法等排除) 视为否定陈述; 「错误码」含误码子串同样跳过
_NEG_CTX = re.compile(r"(?:没有|未|不|无(?![故意法需害人]))[^，。;；、\s]{0,6}$")

def _kw_hit(norm, kw):
    for m in re.finditer(re.escape(kw), norm):
        pre = norm[max(0, m.start() - 8):m.start()]
        if _NEG_CTX.search(pre):
            continue
        if kw == "误码" and pre.endswith("错"):
            continue          # 错误码 ≠ 误码 (行17 教训)
        return True
    return False

def phenomenon_hints(text, index):
    """输入解析不出告警代码时: 按现象关键词命中给出可能的入口与关联告警(推测候选)。"""
    known = set(index.get("alarms", {})) | set(index.get("relations", {}))
    norm = re.sub(r"[\s\u3000]+", "", text)
    hints = []
    for label, entry, kws, alarms in PHENOMENON_KEYWORDS:
        hit = [k for k in kws if _kw_hit(norm, k)]
        if not hit:
            continue
        hints.append({"label": label, "entry": entry, "matched": hit[:3],
                      "alarms": [a for a in alarms if a in known]})
    return hints


def cause_fallback_hints(text, index):
    """现象关键词也未命中时的第二/三层兜底 (2026-08-21: 保证永远给出候选, 不再裸报错)。
    第二层: 症状词 → 可能原因告警 (高精度映射);
    第三层: 任何关键词都未命中 → 常见根因告警短清单供逐个核对。
    返回项带 layer 字段 (symptom/common) 供前端措辞区分。"""
    known = set(index.get("alarms", {})) | set(index.get("relations", {}))
    norm = re.sub(r"[\s\u3000]+", "", text)
    for kws, alarms in SYMPTOM_ALARM_KEYWORDS:
        hit = [k for k in kws if _kw_hit(norm, k)]
        if hit:
            cand = [a for a in alarms if a in known]
            if cand:
                return [{"label": "按症状关键词推测的可能原因告警", "entry": "",
                         "matched": hit[:3], "alarms": cand, "layer": "symptom"}]
    common = [a for a in COMMON_CAUSE_ALARMS if a in known]
    return [{"label": "常见根因告警（输入未命中任何现象/症状关键词，供逐个核对）",
             "entry": "", "matched": [], "alarms": common, "layer": "common"}]


def main():
    index = load_index()
    key, base, model, source = llm_config()
    if key:
        print(f"[LLM] {source} | model={model} | key=...{key[-4:]}")
    else:
        print("[LLM] 未配置 API key（正则回退模式）。配置方式见文件头 docstring。")
    if len(sys.argv) > 1 and sys.argv[1] != "-i":
        text = sys.argv[1]
        run_once(index, text)
        return
    # 交互模式
    print("OTN 告警处理助手（自然语言入口）。q 退出。")
    while True:
        text = input("\n描述告警情况 > ").strip()
        if text.lower() == "q":
            return
        if not text:
            continue
        run_once(index, text)


def run_once(index, text):
    alarms = extract_alarms(text, index)
    if not alarms:
        print("未识别到告警代码。（可尝试直接输入告警代码，如 OTU_LOF）")
        return
    _, scored = print_diagnosis(index, alarms)
    # 定版口径: 诊断区 AI 解读停用 (LLM 仅输入理解 + /api/report/cause 原因总结)
    if not scored or all(not r["sop"] for r in scored):
        return
    # 接向导 (默认第一名)
    c = input("\n进入向导: 直接回车=第1名候选, 输入编号=其他候选, q 退出 > ").strip().lower()
    if c == "q":
        return
    idx = 1 if not c else (int(c) if c.isdigit() and 1 <= int(c) <= len(scored) else 0)
    if not idx or not scored[idx - 1]["sop"]:
        print("  无效选择")
        return
    g = load_sop(scored[idx - 1]["sop"])
    trace = []
    w = Wizard(g, trace, index)
    term = w.run()
    finish(g, term, trace)


if __name__ == "__main__":
    main()
