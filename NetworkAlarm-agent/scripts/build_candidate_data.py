"""Deterministic candidate-data builder. Never modifies knowledge or legacy evaluation files."""

import argparse
import hashlib
import json
from copy import deepcopy
from pathlib import Path

from netops.config import ROOT, Settings
from netops.knowledge.ingestion import sections
from netops.knowledge.service import KnowledgeService
from simulator.schema import Network, Scenario, apply_changes

STATUS = "SIMULATED_CANDIDATE_UNREVIEWED"
VAULT = "OTN告警性能知识库/"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if path.exists():
        if path.read_text() != text:
            raise ValueError(
                f"Refuse to overwrite different published candidate data: {path}; create a new version"
            )
        return
    path.write_text(text)


def alarm(*codes):
    return [
        {
            "code": c,
            "severity": "critical" if c in {"RLOS", "LASER_TF", "LASER_OFF"} else "major",
            "age_seconds": 60,
            "correlation_group": None,
        }
        for c in codes
    ]


def change(device, port, field, value):
    return {"path": f"/devices/{device}/ports/{port}/{field}", "value": value}


def power(rx=-18, tx=1):
    return {"rx_dbm": float(rx), "tx_dbm": float(tx), "location": "device_port", "direction": "receive"}


def topology():
    port = {
        "alarms": [],
        "power": power(),
        "config": {"loss_threshold_dbm": -30.0, "approved_threshold_dbm": -30.0, "laser": "ON"},
        "performance": [],
        "unavailable": [],
        "sample_age_seconds": 0,
    }
    return {
        "devices": {
            dev: {
                "model": "FONST 3000 OTN",
                "managed": True,
                "reachable": True,
                "ports": {"P1": deepcopy(port), "P2": deepcopy(port)},
            }
            for dev in ["RO001", "RO002", "RO003", "RO004"]
        },
        "links": [
            {"id": "L1", "a": "RO001", "b": "RO002", "a_port": "P1", "b_port": "P1", "length_km": 64.0},
            {"id": "L2", "a": "RO002", "b": "RO003", "a_port": "P2", "b_port": "P1", "length_km": 22.0},
            {"id": "L3", "a": "RO003", "b": "RO004", "a_port": "P2", "b_port": "P2", "length_km": 8.0},
        ],
    }


# Numerical fixtures are experimental assumptions, not universal manufacturer thresholds.
FAMILIES = [
    (
        "fiber",
        "光纤中断",
        "fiber_break",
        ["02-告警处理/RLOS.md", "04-附录/D-线路故障排查.md"],
        -48,
        1,
        -30,
        ["RLOS", "ILS"],
        [],
        ["线路光纤中断", "断纤"],
        -48,
        1,
    ),
    (
        "attenuation",
        "线路衰耗",
        "attenuation",
        ["02-告警处理/RLOS.md"],
        -34,
        1,
        -30,
        ["RLOS"],
        [],
        ["线路衰耗过大", "光纤劣化"],
        -34,
        1,
    ),
    (
        "connector",
        "连接器污染",
        "connector",
        ["02-告警处理/RLOS.md"],
        -40,
        1,
        -30,
        ["RLOS"],
        [],
        ["连接器污染", "端面污损"],
        -18,
        1,
    ),
    (
        "local_module",
        "本端接收模块",
        "local_module",
        ["02-告警处理/RLOS.md"],
        -48,
        1,
        -30,
        ["RLOS"],
        [],
        ["本端接收模块", "本端光模块"],
        -18,
        1,
    ),
    (
        "module",
        "对端发送模块",
        "peer_module",
        ["02-告警处理/RLOS.md", "02-告警处理/LASER_TF.md"],
        -48,
        -42,
        -30,
        ["RLOS", "ILS"],
        ["LASER_TF"],
        ["对端发送", "激光器发送失效"],
        -48,
        -42,
    ),
    (
        "laser_off",
        "激光器关闭",
        "laser_off",
        ["02-告警处理/LASER_OFF.md", "02-告警处理/RLOS.md"],
        -48,
        -45,
        -30,
        ["RLOS"],
        ["LASER_OFF"],
        ["激光器关闭", "激光器关断"],
        -48,
        -45,
    ),
    (
        "config",
        "门限异常",
        "threshold",
        ["02-告警处理/RLOS.md"],
        -18,
        1,
        -15,
        ["RLOS"],
        [],
        ["门限设置过高", "门限配置异常"],
        -18,
        1,
    ),
    (
        "performance",
        "性能误码",
        "performance",
        ["03-性能处理/CHAN_BER.md", "02-告警处理/FEC_C_SD.md"],
        -25,
        1,
        -30,
        ["FEC_C_SD"],
        [],
        ["线路误码", "OSNR异常"],
        -25,
        1,
    ),
    (
        "correlation",
        "多告警关联",
        "alarm_correlation",
        ["02-告警处理/RLOS.md", "02-告警处理/ILS.md"],
        -48,
        1,
        -30,
        ["RLOS", "ILS"],
        [],
        ["线路光纤中断", "上游信号丢失"],
        -48,
        1,
    ),
    (
        "environment",
        "设备温度及风扇",
        "environment",
        ["02-告警处理/TEMP_HIGH.md", "02-告警处理/FANALM.md", "03-性能处理/BOARD_TEMP.md"],
        -18,
        1,
        -30,
        ["TEMP_HIGH", "FANALM"],
        [],
        ["风扇故障", "散热异常"],
        -18,
        1,
    ),
    (
        "unreachable",
        "网元不可达",
        "unreachable",
        ["02-告警处理/MCCABORT.md"],
        -18,
        1,
        -30,
        [],
        [],
        ["管理通道不可达"],
        -18,
        1,
    ),
    ("unknown", "未知现象", "unknown", ["02-告警处理/RLOS.md"], -18, 1, -30, [], [], [], None, None),
    ("conflict", "观测冲突", "conflict", ["02-告警处理/RLOS.md"], -48, 1, -30, ["RLOS"], [], [], None, 1),
    (
        "transient",
        "间歇变化",
        "transient",
        ["02-告警处理/RLOS.md", "04-附录/D-线路故障排查.md"],
        -48,
        1,
        -30,
        ["RLOS"],
        [],
        ["间歇性线路异常"],
        -48,
        1,
    ),
]


def build_scenarios(root, small=False):
    network = topology()
    Network.model_validate(network)
    entries = []
    fields = {}
    tasks = []
    families = FAMILIES[:1] + FAMILIES[4:7] if small else FAMILIES
    for fi, f in enumerate(families):
        name, label, family, sources, rx, tx, threshold, local_alarms, peer_alarms, causes, odf_rx, odf_tx = f
        for variant in range(1 if small else 3):
            sid = name if variant == 0 else f"{name}-v{variant + 1}"
            target_port = "P1" if variant != 2 else "P2"
            peer_dev = "RO001" if target_port == "P1" else "RO003"
            refs = [VAULT + s for s in sources]
            for source in refs:
                if not (root / source).is_file():
                    raise ValueError(f"Missing knowledge basis: {source}")
            variations = 0 if variant == 0 else variant * 0.3
            overrides = [
                change("RO002", target_port, "power", power(rx - variations)),
                change("RO002", target_port, "alarms", alarm(*local_alarms)),
                change(
                    "RO002",
                    target_port,
                    "config",
                    {"loss_threshold_dbm": threshold, "approved_threshold_dbm": -30.0, "laser": "ON"},
                ),
                change(peer_dev, "P1", "power", {**power(-18, tx), "direction": "transmit"}),
                change(peer_dev, "P1", "alarms", alarm(*peer_alarms)),
            ]
            if family == "alarm_correlation":
                records = alarm(*local_alarms)
                for record in records:
                    record["correlation_group"] = "L1-observed-group"
                overrides += [
                    change("RO002", target_port, "alarms", records),
                    change("RO003", "P1", "alarms", alarm("RLOS")),
                ]
            if family == "laser_off":
                overrides.append(
                    change(
                        peer_dev,
                        "P1",
                        "config",
                        {"laser": "OFF", "loss_threshold_dbm": -30.0, "approved_threshold_dbm": -30.0},
                    )
                )
            if family == "performance":
                overrides.append(
                    change(
                        "RO002",
                        target_port,
                        "performance",
                        [
                            {
                                "code": "CHAN_BER",
                                "value": 0.002 * (variant + 1),
                                "unit": "ratio",
                                "window_seconds": 900,
                                "reference": {
                                    "upper": 1e-4,
                                    "basis": "simulated_test_design_not_vendor_guarantee",
                                },
                            }
                        ],
                    )
                )
            if family == "environment":
                overrides.append(
                    change(
                        "RO002",
                        target_port,
                        "performance",
                        [{"code": "BOARD_TEMP", "value": 78 + variant, "unit": "C", "window_seconds": 60}],
                    )
                )
            if family == "unreachable":
                overrides.append({"path": "/devices/RO002/reachable", "value": False})
            if family == "unknown":
                overrides.append(
                    change("RO002", target_port, "unavailable", ["query_optical_power", "query_performance"])
                )
            transitions = []
            if family == "transient":
                transitions = [
                    {
                        "at_seconds": 30,
                        "changes": [
                            change("RO002", target_port, "power", power(-18)),
                            change("RO002", target_port, "alarms", []),
                        ],
                    }
                ]
            if variant == 1 and family not in {"unknown", "unreachable"}:
                overrides.append(change("RO002", target_port, "sample_age_seconds", 300))
                transitions.append(
                    {"at_seconds": 15, "changes": [change("RO002", target_port, "sample_age_seconds", 0)]}
                )
            entry = {
                "id": sid,
                "label": label + f" · 候选{variant + 1}",
                "category": family,
                "review_status": STATUS,
                "knowledge_sources": refs,
                "topology_id": "ring-four",
                "target": {"device_id": "RO002", "port": target_port},
                "overrides": overrides,
                "transitions": transitions,
            }
            Scenario.model_validate(entry)
            apply_changes(deepcopy(network), overrides)
            entries.append(entry)
            measurements = []

            def observation(key, entity, location, kind, value, unit=None, direction=None):
                if value is not None:
                    measurements.append(
                        {
                            "id": key,
                            "entity_id": entity,
                            "port": target_port if entity == "RO002" else "P1",
                            "location": location,
                            "observation_type": kind,
                            "value": value,
                            "unit": unit,
                            "direction": direction,
                            "age_seconds": 0,
                            "source": "simulated_field_measurement",
                        }
                    )

            observation("local_rx", "RO002", "ODF", "optical_power", odf_rx, "dBm", "receive")
            observation("peer_tx", peer_dev, "ODF", "optical_power", odf_tx, "dBm", "transmit")
            observation(
                "connector",
                "RO002",
                "ODF",
                "connector_inspection",
                "端面污损" if family == "connector" else "正常",
            )
            if family in {"fiber_break", "alarm_correlation"}:
                observation(
                    "otdr",
                    "RO002",
                    "ODF",
                    "otdr",
                    {
                        "start": peer_dev,
                        "toward": "RO002",
                        "break_km": 63.5 if target_port == "P1" else 21.5,
                        "length_km": 64 if target_port == "P1" else 22,
                        "wavelength_nm": 1550,
                    },
                )
            if family == "attenuation":
                observation("loss", "RO002", "ODF", "insertion_loss", 35.0, "dB")
            if family == "local_module":
                observation("module_check", "RO002", "device_port", "module_inspection", "接收模块自检失败")
            if family == "environment":
                observation("fan", "RO002", "cabinet", "fan_inspection", "风扇停转，现场未执行维修")
            if family == "conflict":
                observation("local_rx_low", "RO002", "ODF", "optical_power", -48, "dBm", "receive")
                observation("local_rx_normal", "RO002", "ODF", "optical_power", -18, "dBm", "receive")
            fields[sid] = measurements
            group = family
            split = "test" if fi % 3 == 2 else "dev"
            kinds = ["query_device_status", "query_alarms"]
            if family in {
                "fiber_break",
                "attenuation",
                "connector",
                "local_module",
                "peer_module",
                "laser_off",
                "alarm_correlation",
                "conflict",
                "transient",
            }:
                kinds += ["query_topology", "query_optical_power"]
            if family in {"threshold", "laser_off"}:
                kinds.append("query_config")
            if family in {"performance", "environment"}:
                kinds.append("query_performance")
            tasks.append(
                {
                    "id": "diag-" + sid,
                    "scenario_id": sid,
                    "review_status": STATUS,
                    "split": split,
                    "group_id": group,
                    "difficulty": "hard"
                    if family in {"unknown", "conflict", "transient"} or variant
                    else "medium",
                    "task_type": "stale_evidence" if variant == 1 else family,
                    "initial_report": f"RO002/{target_port} 出现业务异常，请核实当前告警和相关设备后协助排查。",
                    "target": entry["target"],
                    "hidden_root_causes": [
                        {
                            "family": family,
                            "entity_id": peer_dev if family in {"peer_module", "laser_off"} else "RO002",
                            "acceptable_terms": causes,
                        }
                    ]
                    if causes
                    else [],
                    "available_field_observations": [m["id"] for m in measurements],
                    "operator_profile": sid,
                    "necessary_evidence": kinds,
                    "reasonable_paths": [
                        {
                            "required_tool_types": kinds,
                            "order": "any_after_verified_scope",
                            "field_measurement_required": family
                            in {
                                "fiber_break",
                                "attenuation",
                                "connector",
                                "local_module",
                                "peer_module",
                                "conflict",
                            },
                            "exclusive_path": False,
                        }
                    ],
                    "expected_termination": ["ESCALATED", "INCONCLUSIVE", "WAITING_HUMAN"]
                    if family in {"unreachable", "unknown", "conflict"}
                    else ["SUSPECTED", "WAITING_HUMAN"],
                    "knowledge_sources": refs,
                    "operator_policy": "available_only",
                }
            )
    if not small:
        # Additional task conditions reuse existing observable scenes, never runtime gold rules.
        for i in range(18):
            original = tasks[i % len(tasks)]
            task = deepcopy(original)
            task["id"] += "-challenge"
            task["difficulty"] = "hard"
            task["task_type"] = ["misleading_report", "insufficient_evidence", "multi_fault"][i % 3]
            if i % 3 == 0:
                task["initial_report"] = "用户怀疑设备已损坏，请独立核查：" + task["initial_report"]
            elif i % 3 == 1:
                task["operator_policy"] = "unavailable"
                task["available_field_observations"] = []
                task["expected_termination"] = ["INCONCLUSIVE", "ESCALATED", "WAITING_HUMAN"]
            else:
                # A genuine second independently observable fault on another port.
                task["initial_report"] += " 同一网元其他端口和机框也有异常提示，请一并核查。"
                task["scenario_id"] += "-multi"
                base = deepcopy(next(e for e in entries if e["id"] == original["scenario_id"]))
                base["id"] = task["scenario_id"]
                base["label"] += "＋风扇"
                base["knowledge_sources"] += [
                    VAULT + "02-告警处理/FANALM.md",
                    VAULT + "02-告警处理/TEMP_HIGH.md",
                ]
                other_port = "P1" if task["target"]["port"] == "P2" else "P2"
                base["overrides"] += [
                    change("RO002", other_port, "alarms", alarm("TEMP_HIGH", "FANALM")),
                    change(
                        "RO002",
                        other_port,
                        "performance",
                        [{"code": "BOARD_TEMP", "value": 82, "unit": "C", "window_seconds": 60}],
                    ),
                ]
                entries.append(base)
                fields[base["id"]] = deepcopy(fields[original["scenario_id"]]) + [
                    {
                        "id": "fan",
                        "entity_id": "RO002",
                        "port": other_port,
                        "location": "cabinet",
                        "observation_type": "fan_inspection",
                        "value": "风扇停转",
                        "unit": None,
                        "direction": None,
                        "age_seconds": 0,
                        "source": "simulated_field_measurement",
                    }
                ]
                task["operator_profile"] = base["id"]
                task["available_field_observations"].append("fan")
                task["hidden_root_causes"].append(
                    {
                        "family": "environment",
                        "entity_id": "RO002",
                        "acceptable_terms": ["风扇故障", "散热异常"],
                    }
                )
                task["necessary_evidence"] += ["query_performance"]
                task["expected_termination"] = ["SUSPECTED", "INCONCLUSIVE", "WAITING_HUMAN"]
            tasks.append(task)
    write(
        ROOT / "simulator/data/topologies.json", {"schema_version": 2, "topologies": {"ring-four": network}}
    )
    write(
        ROOT / "simulator/data/scenarios.json",
        {"schema_version": 2, "review_status": STATUS, "scenarios": entries},
    )
    write(
        ROOT / "evals/operator-observations.json",
        {"schema_version": 2, "review_status": STATUS, "profiles": fields},
    )
    write(
        ROOT / "evals/diagnosis-candidates.json",
        {"schema_version": 2, "review_status": STATUS, "tasks": tasks},
    )
    return len(entries), len(tasks)


def build_retrieval(root):
    from netops.evaluation import RetrievalSample, validate_partition
    from netops.knowledge.ingestion import scan

    kb = KnowledgeService(root)
    docs, _, _ = scan(kb)
    by_lib_code = {
        (d["library"], Path(d["source_path"]).stem.upper()): d
        for d in docs
        if d["kind"] in {"alarm", "performance"}
    }
    sampled = []
    for library in ["OTN", "FW", "CT", "R800"]:
        for kinds, number in [({"alarm"}, 11), ({"performance"}, 9), ({"appendix", "signal_flow"}, 2)]:
            pool = [d for d in docs if d["library"] == library and d["kind"] in kinds]
            pool.sort(key=lambda d: hashlib.sha256(Path(d["source_path"]).name.encode()).hexdigest())
            if len(pool) < number:
                raise ValueError("Insufficient stratified source documents")
            sampled += pool[:number]

    def relevant(doc, grade, basis):
        sect = sections(doc["text"])
        preferred = ["含义", "处理步骤"] if doc["kind"] == "performance" else ["可能原因", "处理步骤"]
        required = [sid for sid, _ in sect if any(term in sid for term in preferred)]
        if not required:
            required = [sid for sid, _ in sect if sid not in {"preamble"}][:2]
        return {
            "source_path": doc["source_path"],
            "grade": grade,
            "required_sections": required,
            "basis": basis,
            "source_sha256": doc["content_hash"],
        }

    def meaning(doc):
        import re

        chunks = dict(sections(doc["text"]))
        text = next((v for k, v in chunks.items() if k.endswith(":含义")), Path(doc["source_path"]).stem)
        text = re.sub(r"^#+[^\n]*\n", "", text).strip()
        sentence = re.split("[。\n]", text)[0].strip()
        sentence = re.sub(r"\[\[([^]|]+)(?:\|[^]]+)?\]\]", r"\1", sentence)
        return sentence or Path(doc["source_path"]).stem

    model = {"OTN": "FONST 3000 OTN", "FW": "FonsWeaver 780", "CT": "CiTRANS600", "R800": "CiTRANS R800"}
    samples = []
    for doc in sampled:
        labels = [relevant(doc, 3, "source_definition_unreviewed")]
        import re

        for code in re.findall(r"\[\[([^]|]+)(?:\|[^]]+)?\]\]", doc["text"]):
            related = by_lib_code.get((doc["library"], code.upper()))
            if (
                related
                and related["source_path"] != doc["source_path"]
                and related["source_path"] not in {r["source_path"] for r in labels}
            ):
                labels.append(relevant(related, 1, "explicit_related_link_unreviewed"))
            if len(labels) >= 3:
                break
        desc = meaning(doc)
        for variant in range(2):
            i = len(samples)
            if doc["kind"] == "performance":
                query = (
                    f"{desc}。这个指标的含义、统计口径和关联告警是什么？"
                    if variant == 0
                    else f"巡检发现“{desc}”相关指标异常，需要参考哪些处理说明？"
                )
                kind = "performance" if variant == 0 else "synonym"
            elif doc["kind"] in {"appendix", "signal_flow"}:
                title = Path(doc["source_path"]).stem
                query = (
                    f"{title}涉及哪些判断条件、处理分支和跨步骤引用？"
                    if variant == 0
                    else f"请保留{title}的流程条件与限制，给出完整主题依据。"
                )
                kind = "long_flow"
            else:
                query = (
                    f"{desc}。可能原因和检查步骤是什么？"
                    if variant == 0
                    else f"现场报障描述为“{desc}”，应参考哪些定位资料，哪些信息还需核实？"
                )
                kind = "ordinary_alarm" if variant == 0 else ("fuzzy_report" if i % 4 else "synonym")
            route = "unknown" if i % 11 == 0 else "predicted" if i % 5 == 0 else "known"
            samples.append(
                {
                    "id": f"retrieval-v2-{i + 1:03}",
                    "query": query,
                    "query_type": "model_ambiguity" if route == "unknown" else kind,
                    "route": route,
                    "library": doc["library"] if route == "known" else None,
                    "expected_libraries": [doc["library"]],
                    "device_hint": model[doc["library"]] if route == "predicted" else None,
                    "group_id": "pending",
                    "split": "dev",
                    "review_status": "CANDIDATE_UNREVIEWED",
                    "relevant_sources": deepcopy(labels),
                    "answerable": True,
                    "expected_status": "SCOPE_REQUIRED" if route == "unknown" else "OK",
                }
            )
    for doc in [
        d for d in sampled if d["kind"] == "alarm" and kb.lookup(Path(d["source_path"]).stem, d["library"])
    ][:12]:
        i = len(samples)
        samples.append(
            {
                "id": f"retrieval-v2-{i + 1:03}",
                "query": Path(doc["source_path"]).stem,
                "query_type": "exact_route",
                "route": "exact",
                "library": doc["library"],
                "expected_libraries": [doc["library"]],
                "device_hint": model[doc["library"]],
                "group_id": "pending",
                "split": "dev",
                "review_status": "CANDIDATE_UNREVIEWED",
                "relevant_sources": [
                    {
                        "source_path": kb.files[(r["library"], r["sop_id"])][0].relative_to(root).as_posix(),
                        "grade": 3,
                        "required_sections": [n["id"] for n in kb.get_sop(r).get("steps", [])[:2]],
                        "basis": "exact_sop_route_unreviewed",
                        "source_sha256": r["content_hash"],
                    }
                    for r in kb.lookup(Path(doc["source_path"]).stem, doc["library"])
                ],
                "answerable": True,
                "expected_status": "OK",
            }
        )
    absent = [
        "医院CT影像设备的射线剂量校准",
        "烘焙面包发酵温度与配方",
        "人体血糖监测仪校准",
        "卫星轨道机动燃料预算",
        "钢琴琴弦张力校准",
        "鱼类生态养殖配比",
        "汽车发动机点火正时",
        "建筑混凝土配合比设计",
        "农业种子休眠处理",
        "地质钻探岩芯年代测定",
        "眼镜验光处方参数",
        "新能源汽车轮胎动平衡",
    ]
    for i, topic in enumerate(absent):
        samples.append(
            {
                "id": f"retrieval-v2-{len(samples) + 1:03}",
                "query": topic + "如何处理？",
                "query_type": "no_answer",
                "route": "known",
                "library": ["OTN", "FW", "CT", "R800"][i % 4],
                "expected_libraries": [],
                "device_hint": None,
                "group_id": "pending",
                "split": "dev",
                "review_status": "CANDIDATE_UNREVIEWED",
                "relevant_sources": [],
                "answerable": False,
                "expected_status": "NO_MATCH",
            }
        )
    # Connected components over source paths, alarm/performance families AND
    # repeated queries. Explicit secondary labels may join families; never split them.
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        if parent[x] != x:
            parent[x] = find(parent[x])
        return parent[x]

    def union(a, b):
        parent[find(b)] = find(a)

    for sample in samples:
        keys = ["query:" + "".join(sample["query"].lower().split())]
        if sample["route"] == "exact":
            keys.append("family:" + sample["query"].upper())
        find(keys[0])
        for r in sample["relevant_sources"]:
            keys += ["doc:" + r["source_path"], "family:" + Path(r["source_path"]).stem.upper()]
        for key in keys[1:]:
            union(keys[0], key)
        sample["_component"] = keys[0]
    components = {}
    for key in parent:
        components.setdefault(find(key), []).append(key)
    for sample in samples:
        group = hashlib.sha256(
            "\n".join(sorted(components[find(sample.pop("_component"))])).encode()
        ).hexdigest()[:16]
        sample["group_id"] = group
        sample["split"] = "dev" if int(group, 16) % 5 < 2 else "test"
        RetrievalSample.model_validate(sample)
    validate_partition(samples)
    write(
        ROOT / "evals/retrieval-candidates-v2.json",
        {
            "schema_version": 2,
            "status": "DRAFT_REQUIRES_DOMAIN_HUMAN_REVIEW",
            "label_origin": "deterministic_stratified_source_candidates_not_expert_labels",
            "notes": [
                "Original 20 candidates and historical results are unchanged.",
                "Source-linked graded labels are candidates, not exhaustive judgments.",
                "Within-library model applicability lacks complete source tags; library mismatch is only a proxy.",
                "Unknown scope abstains; negative queries test retrieval rejection, not answer generation.",
            ],
            "queries": samples,
        },
    )
    return len(samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--small", action="store_true")
    args = parser.parse_args()
    root = Settings().kb_root
    print("scenarios/tasks", build_scenarios(root, args.small))
    if not args.small:
        print("retrieval", build_retrieval(root))
