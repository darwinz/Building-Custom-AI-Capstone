"""Module 4 (Stage 4 optimized Analyst) notebook harness and tests."""
import hashlib
import json
import sys
from pathlib import Path

import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import risklens_support

NB_PATH = ROOT / "capstone_starter.ipynb"
nb = nbformat.read(NB_PATH, as_version=4)


def _code_cells(notebook):
    return [c for c in notebook.cells if c.cell_type == "code"]


def pure_namespace(*names):
    """Exec the `# M4-PURE: <name>` code cells, in the order given, into a namespace that starts from risklens_support."""
    ns = dict(vars(risklens_support))
    ns["__name__"] = "m4_test"
    for name in names:
        marker = f"# M4-PURE: {name}"
        cells = [c for c in _code_cells(nb) if c.source.split("\n", 1)[0].strip() == marker]
        if not cells:
            raise KeyError(name)
        for cell in cells:
            exec(compile(cell.source, f"<M4-PURE {name}>", "exec"), ns)
    return ns


# ---- Task 1: harness, setup cell, workspace release -------------------------

def test_stage4_headings_present():
    for h in ["✏️ D4.1", "D4.2 ·", "✏️ D4.3", "D4.4 ·", "Module 4 standalone checkpoint", "📊 Evaluation · Stage 4"]:
        assert any(h in c.source for c in nb.cells if c.cell_type == "markdown"), h


def test_given_stage4_eval_still_guarded():
    cell = next(c for c in nb.cells if c.source.startswith("# Combined Stage 4 / Module 5 check"))
    recorded = json.loads((ROOT / "tests/m1_given_cells.json").read_text())
    assert hashlib.sha256(cell.source.encode()).hexdigest() in recorded["hashes"]
    assert {90, 92, 94, 96, 98} <= set(recorded["excluded_upstream_indices"])


def test_m4_guard_modes(tmp_path):
    guard = pure_namespace("setup")["m4_guard"]
    missing, present = tmp_path / "a.json", tmp_path / "b.json"
    present.write_text("{}")
    assert guard(str(missing), mode="run") is True
    with pytest.raises(FileExistsError):
        guard(str(present), mode="run")
    assert guard(str(present), mode="load") is False
    with pytest.raises(FileNotFoundError):
        guard(str(missing), mode="load")
    with pytest.raises(ValueError):
        guard(str(missing), mode="other")


def test_setup_values():
    ns = pure_namespace("setup")
    assert ns["ARMS"] == ["reference", "folded_half", "folded_int8", "folded_nf4"]
    assert ns["CANDIDATES"] == ["folded_int8", "folded_nf4"]
    assert ns["ARM_SETTINGS"] == {
        "folded_half": {},
        "folded_int8": {"load_in_8bit": True},
        "folded_nf4": {"load_in_4bit": True, "bnb_4bit_quant_type": "nf4",
                       "bnb_4bit_use_double_quant": True, "bnb_4bit_compute_dtype": "float16"},
    }
    assert ns["FOLD_MODE"] == "create"
    assert ns["M4_EVIDENCE_MODE"] == "run"
    assert ns["EMBEDDER_PIN"] == "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
    assert ns["FOLDED_DIR"] == "/content/analyst-folded-fp16"
    assert ns["DRIVE_FOLDED_DIR"] == "analyst-folded-fp16"
    assert ns["M4_RUN"] == "v2"   # attempt v1 lost its VM after the reference arm (2026-12-28)


def test_per_vm_files_carry_the_run_tag():
    ns = pure_namespace("setup")
    assert ns["run_path"]("build") == "evidence/m4_build_v2.json"
    assert ns["run_path"]("quality") == "evidence/m4_quality_v2.json"


def test_torchao_blocker():
    blocker = pure_namespace("setup")["torchao_blocker"]
    assert blocker(None) is None and blocker("0.16.0") is None and blocker("0.17.1+cu126") is None
    msg = blocker("0.10.0")
    assert "0.10.0" in msg and "pip uninstall -y torchao" in msg and "Restart session" in msg


def test_setup_checks_torchao_only_in_colab():
    import ast
    tree = ast.parse(next(c for c in _code_cells(nb) if c.source.startswith("# M4-PURE: setup")).source)
    guard = next(n for n in tree.body if isinstance(n, ast.If) and "m4_test" in ast.unparse(n.test))
    assert "torchao_blocker(" in ast.unparse(guard)
    assert "torchao_blocker(" not in "".join(ast.unparse(n) for n in tree.body if n is not guard
                                            and not isinstance(n, ast.FunctionDef))


def test_setup_cell_follows_module3_checkpoint():
    idx = next(i for i, c in enumerate(nb.cells) if c.source.startswith("**Module 3 checkpoint:**"))
    assert nb.cells[idx + 1].source.startswith("# M4-PURE: setup")


# ---- Task 2: pure measures, decision rule and hash checks --------------------
import numpy as np

from risklens_support import format_ok

SPLIT = json.loads((ROOT / "evidence/analyst_data_split_v1.json").read_text(encoding="utf-8"))["payload"]
GOOD = SPLIT["test"][0]["output"]
M = pure_namespace("setup", "measures")


def fake_embed(texts):
    """Deterministic normalized vectors: equal texts get equal vectors."""
    vecs = []
    for t in texts:
        seed = int(hashlib.sha256(t.encode()).hexdigest()[:8], 16)
        v = np.random.default_rng(seed).normal(size=8)
        vecs.append(v / np.linalg.norm(v))
    return np.array(vecs)


def test_good_fixture_is_well_formed():
    assert format_ok(GOOD)


def test_empty_and_truncated_reports_stay_in_denominator():
    recs = [{"text": "", "new_tokens": 0, "seconds": 1.0, "hit_limit": False},
            {"text": GOOD, "new_tokens": 350, "seconds": 2.0, "hit_limit": True}]
    s = M["arm_scores"](recs, [GOOD, GOOD], fake_embed, format_ok)
    assert (s["n"], s["n_format_ok"]) == (2, 1)
    assert s["format_rate"] == 0.5
    t = M["throughput"](recs)
    assert t["total_new_tokens"] == 350 and t["n_hit_limit"] == 1 and t["tok_per_s"] == 350 / 3.0
    assert t["total_seconds"] == 3.0
    assert t["per_row_tok_per_s"] == {"min": 0.0, "mean": 87.5, "max": 175.0}


def test_arm_scores_content_is_mean_cosine():
    recs = [{"text": GOOD}, {"text": GOOD}]
    s = M["arm_scores"](recs, [GOOD, GOOD], fake_embed, format_ok)
    assert s["content_cosine"] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        M["arm_scores"](recs, [GOOD], fake_embed, format_ok)


def test_arms_to_run_skips_saved_arms():
    saved = {M["arm_path"]("reference"), M["arm_path"]("folded_half")}
    assert M["arm_path"]("folded_nf4") == "evidence/m4_arm_folded_nf4_v2.json"
    assert M["arms_to_run"](M["ARMS"], lambda p: p in saved) == ["folded_int8", "folded_nf4"]
    assert M["arms_to_run"](M["ARMS"], lambda p: False) == M["ARMS"]


def test_content_refuses_other_embedder_revision():
    M["check_embedder"](M["EMBEDDER_PIN"])
    with pytest.raises(ValueError) as err:
        M["check_embedder"]("abc")
    assert "abc" in str(err.value) and M["EMBEDDER_PIN"] in str(err.value)


def test_mean_cosine_on_small_vectors():
    a = np.array([[1.0, 0.0], [0.0, 1.0]])
    assert M["mean_cosine"](a, a) == pytest.approx(1.0)
    assert M["mean_cosine"](a, np.array([[1.0, 0.0], [1.0, 0.0]])) == pytest.approx(0.5)
    with pytest.raises(ValueError):
        M["mean_cosine"](a, np.array([[1.0, 0.0]]))


def test_footprint_ratio():
    assert M["footprint_ratio"](3000, 1000) == 3.0


def test_length_summary():
    assert M["length_summary"]([1, 2, 6]) == {"min": 1, "mean": 3, "max": 6}


def test_determinism_diff():
    old = {"a": "x", "b": "y"}
    assert M["determinism_diff"]({"a": "x", "b": "z"}, old) == {"same": 1, "different": ["b"]}
    with pytest.raises(ValueError):
        M["determinism_diff"]({"a": "x"}, old)


def test_folded_hash_check(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "model.safetensors").write_bytes(b"weights")
    (tmp_path / "sub" / "config.json").write_text("{}")
    recorded = M["folded_hashes"](str(tmp_path))
    assert set(recorded) == {"model.safetensors", "sub/config.json"}
    assert recorded["model.safetensors"] == hashlib.sha256(b"weights").hexdigest()
    M["check_folded"](recorded, M["folded_hashes"](str(tmp_path)))
    (tmp_path / "model.safetensors").write_bytes(b"weightz")
    with pytest.raises(ValueError) as err:
        M["check_folded"](recorded, M["folded_hashes"](str(tmp_path)))
    msg = str(err.value)
    assert "model.safetensors" in msg and recorded["model.safetensors"] in msg
    assert hashlib.sha256(b"weightz").hexdigest() in msg
    (tmp_path / "model.safetensors").write_bytes(b"weights")
    (tmp_path / "sub" / "config.json").unlink()
    with pytest.raises(ValueError) as err:
        M["check_folded"](recorded, M["folded_hashes"](str(tmp_path)))
    assert "sub/config.json" in str(err.value)


def test_review_rows():
    ids = [f"r{i:02d}" for i in range(28)]
    same = [True] * 28
    base = M["review_rows"](ids, same, same)
    assert len(base) == 6 and base == M["review_rows"](ids, same, same)
    assert base == [i for i in ids if i in base]
    outside = next(i for i in ids if i not in base)
    flags = [i != outside for i in ids]
    rows = M["review_rows"](ids, same, flags)
    assert len(rows) == 7 and outside in rows and set(base) < set(rows)
    assert rows == [i for i in ids if i in rows]


def test_decide_branches():
    decide = M["decide"]
    clean, dirty = {"unsupported_change": False}, {"unsupported_change": True}
    d = decide({"folded_nf4": "PASS", "folded_int8": "PASS"}, {"folded_nf4": clean})
    assert d == {"chosen": "folded_nf4", "fell_back": False, "rejected": {}}
    d = decide({"folded_nf4": "FAIL", "folded_int8": "PASS"}, {"folded_int8": clean})
    assert d == {"chosen": "folded_int8", "fell_back": True, "rejected": {"folded_nf4": "failed gate"}}
    d = decide({"folded_nf4": "PASS", "folded_int8": "FAIL"}, {"folded_nf4": dirty})
    assert d["chosen"] == "reference" and d["fell_back"] is True
    assert d["rejected"] == {"folded_nf4": "review found unsupported change", "folded_int8": "failed gate"}
    d = decide({"folded_nf4": "FAIL", "folded_int8": "FAIL"}, {})
    assert d["chosen"] == "reference"
    assert d["rejected"] == {"folded_nf4": "failed gate", "folded_int8": "failed gate"}


def test_decide_requires_review_for_passing_arm():
    with pytest.raises(ValueError):
        M["decide"]({"folded_nf4": "PASS", "folded_int8": "PASS"}, {})


# ---- Task 3: the gate cell and scripts/m4_gate.py ----------------------------
import importlib.util
import shutil

from risklens_support import quality_gate, stable_hash

GATE_FIRST_LINE = "# D4.1 — complete and preserve BEFORE compressed-model scoring."


def _gate_cell():
    return next(c for c in _code_cells(nb) if c.source.startswith(GATE_FIRST_LINE))


def _gate_script():
    spec = importlib.util.spec_from_file_location("m4_gate", ROOT / "scripts/m4_gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def gate_ns(tmp_path, monkeypatch):
    """Exec setup and the D4.1 cell in a scratch folder holding copies of the two evidence files it reads."""
    (tmp_path / "evidence").mkdir()
    for name in ["analyst_data_split_v1.json", "m3_config.json"]:
        shutil.copy(ROOT / "evidence" / name, tmp_path / "evidence" / name)
    monkeypatch.chdir(tmp_path)
    ns = pure_namespace("setup")
    ns["GPU_PRICE_PER_H"] = 0.35
    exec(compile(_gate_cell().source, "<D4.1>", "exec"), ns)
    return ns


def test_gate_holds_approved_values(gate_ns):
    g = gate_ns["GATE"]
    assert (g["max_format_drop_pts"], g["max_content_drop_pts"]) == (3.6, 2.0)
    assert g["format_units"] == "percentage points" and g["content_units"] == "cosine difference multiplied by 100"
    assert g["arm_to_ship"] == "folded_nf4" and g["candidates"] == ["folded_int8", "folded_nf4"]
    assert g["fallback_order"] == ["folded_nf4", "folded_int8", "reference"]
    assert g["gpu_price_per_h"] == 0.35 and "checked 2026-12-24" in g["price_source"]
    assert "an assumption, not a bill" in g["price_source"]
    assert len(g["rows"]["ids"]) == 28 and g["content_proxy"]["revision"] == EMBEDDER_PIN_TEXT
    assert g["rows"]["ids"] == [r["id"] for r in SPLIT["test"]]
    assert g["rows"]["split_sha256"] == json.loads((ROOT / "evidence/analyst_data_split_v1.json").read_text())["sha256"]
    assert g["candidate_settings"]["folded_nf4"]["bnb_4bit_quant_type"] == "nf4"
    assert g["candidate_settings"]["folded_int8"] == {"load_in_8bit": True}
    assert g["control_settings"] == {} and g["control"]["arm"] == "folded_half"
    cfg = json.loads((ROOT / "evidence/m3_config.json").read_text())["payload"]
    assert g["reference"]["adapter_sha256"] == cfg["run_a"]["adapter_sha256"]
    assert g["reference"]["adapter_revision"] == "1314c1000791fcd99f4237c019d18a335fe6d394"
    assert g["reference"]["base_revision"] == "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
    assert g["generation"] == {"prompt_version": "m3_p3", "messages": "analyst_messages()", "decoding": "greedy",
                               "max_new_tokens": 350, "dtype": "float16"}
    assert g["measurement"]["warmup_ids"] == [r["id"] for r in SPLIT["validation"][:2]]


EMBEDDER_PIN_TEXT = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"


def test_gate_freezes_and_prints_record(gate_ns, tmp_path):
    record = json.loads((tmp_path / "evidence/gate_v1.json").read_text())
    assert record["sha256"] == stable_hash(gate_ns["GATE"]) == gate_ns["GATE_RECORD"]["sha256"]


def test_gate_passes_given_quality_gate_inputs(gate_ns):
    g = gate_ns["GATE"]
    ref = {"format_rate": 1.0, "content_cosine": 0.90}
    assert quality_gate(ref, {"format_rate": 27 / 28, "content_cosine": 0.885}, g)["verdict"] == "PASS"
    assert quality_gate(ref, {"format_rate": 26 / 28, "content_cosine": 0.90}, g)["verdict"] == "FAIL"
    assert quality_gate(ref, {"format_rate": 1.0, "content_cosine": 0.875}, g)["verdict"] == "FAIL"


def test_gate_has_no_none(gate_ns):
    def walk(value, where):
        assert value is not None, where
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, f"{where}.{k}")
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, f"{where}[{i}]")
    walk(gate_ns["GATE"], "GATE")


def test_gate_cell_keeps_first_line_and_no_stub():
    src = _gate_cell().source
    assert "NotImplementedError" not in src
    assert 'freeze_record("evidence/gate_v1.json", GATE)' in src


def test_price_read_from_cell_4():
    assert _gate_script().read_price(NB_PATH) == 0.35


# ---- Task 5: serving cells (GPU; syntax-checked here) -------------------------
import ast
import re

D42_FIRST = "# D4.2 — your work goes here"
D43_FIRST = "# D4.3 — your work goes here"
HELPERS_FIRST = "# M4: serving helpers"
RELOAD_FIRST = "# M4: reload check (run after Runtime → Restart session)"


def _cell(first_line):
    hits = [c for c in _code_cells(nb) if c.source.startswith(first_line)]
    assert len(hits) == 1, (first_line, len(hits))
    return hits[0]


def _function_ns(first_line, name, base=None):
    """Exec one top-level def from a cell (the rest of the cell needs torch) into a namespace."""
    tree = ast.parse(_cell(first_line).source)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    ns = dict(M if base is None else base)
    exec(compile(ast.Module(body=[node], type_ignores=[]), f"<{name}>", "exec"), ns)
    return ns


def _folder(path, payload=b"weights"):
    path.mkdir(parents=True)
    (path / "model.safetensors").write_bytes(payload)
    (path / "config.json").write_text("{}")
    return path


def _serving_fixture(tmp_path, chosen="folded_int8"):
    local = _folder(tmp_path / "local")
    drive = _folder(tmp_path / "drive")
    build = tmp_path / "build.json"
    build.write_text(json.dumps({"folded_files": M["folded_hashes"](str(local))}))
    decision = tmp_path / "decision.json"
    decision.write_text(json.dumps({"chosen": chosen}))
    return local, drive, build, decision


def test_serving_plan_follows_decision_not_gate(tmp_path):
    local, drive, build, decision = _serving_fixture(tmp_path)
    ns = _function_ns(D43_FIRST, "serving_plan")
    ns["GATE"] = {"arm_to_ship": "folded_nf4"}
    plan = ns["serving_plan"](str(decision), str(build), str(local), str(drive))
    assert plan == {"arm": "folded_int8", "settings": {"load_in_8bit": True}, "folder": str(local)}


def test_serving_plan_reference_needs_no_folder(tmp_path):
    local, drive, build, decision = _serving_fixture(tmp_path, chosen="reference")
    plan = _function_ns(D43_FIRST, "serving_plan")["serving_plan"](str(decision), str(build), str(local), str(drive))
    assert plan == {"arm": "reference", "settings": None, "folder": None}


def test_serving_plan_requires_decision(tmp_path):
    local, drive, build, decision = _serving_fixture(tmp_path)
    decision.unlink()
    with pytest.raises(FileNotFoundError):
        _function_ns(D43_FIRST, "serving_plan")["serving_plan"](str(decision), str(build), str(local), str(drive))


def test_serving_plan_prefers_checked_local_then_drive(tmp_path):
    local, drive, build, decision = _serving_fixture(tmp_path, chosen="folded_nf4")
    serving_plan = _function_ns(D43_FIRST, "serving_plan")["serving_plan"]
    (local / "model.safetensors").write_bytes(b"corrupt")
    assert serving_plan(str(decision), str(build), str(local), str(drive))["folder"] == str(drive)
    (drive / "config.json").unlink()
    assert serving_plan(str(decision), str(build), str(local), str(drive))["folder"] == "refold"
    assert serving_plan(str(decision), str(build), str(tmp_path / "none"), str(tmp_path / "nope"))["folder"] == "refold"


def test_arm_file_written_after_all_rows():
    tree = ast.parse(_cell(D42_FIRST).source)
    run_arm = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run_arm")
    loops = [n for n in ast.walk(run_arm) if isinstance(n, ast.For)]
    writes = [n for n in ast.walk(run_arm) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "write_json"]
    assert loops and len(writes) == 1
    for loop in loops:
        inside = {id(n) for n in ast.walk(loop)}
        assert id(writes[0]) not in inside, "the arm file must not be written inside a loop"
    row_loop = next(l for l in loops if "TEST_ROWS" in ast.unparse(l.iter))
    assert writes[0].lineno > row_loop.end_lineno


def test_no_bench_or_new_token_cap_shortcut():
    for first in (HELPERS_FIRST, D42_FIRST, D43_FIRST, RELOAD_FIRST):
        src = _cell(first).source
        assert "bench(" not in src, first
        assert not re.search(r"(?<!max_)new_tokens\"?\s*[:=]\s*(MAX_NEW_TOKENS|350)\b", src), first
    helpers = _cell(HELPERS_FIRST).source
    assert '"new_tokens": len(new_ids)' in helpers
    assert helpers.count("torch.cuda.synchronize()") >= 2 and "time.perf_counter()" in helpers


def test_contract_cell_has_no_stub():
    src = _cell(D43_FIRST).source
    assert "NotImplementedError" not in src
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "analyst_report_compressed")
    assert [a.arg for a in fn.args.args] == ["defect_note", "evidence"]
    doc = ast.get_docstring(fn)
    assert "arm_to_ship" in doc and "fallback" in doc and "m4_decision_v1.json" in doc


def test_serving_cells_parse_and_sit_in_stage4():
    order = [i for i, c in enumerate(nb.cells) if c.cell_type == "code" and c.source.startswith(
        (HELPERS_FIRST, D42_FIRST, D43_FIRST, RELOAD_FIRST))]
    assert len(order) == 4
    module5 = next(i for i, c in enumerate(nb.cells) if c.source.startswith("# Module 5 ·"))
    assert max(order) < module5
    for first in (HELPERS_FIRST, D42_FIRST, D43_FIRST, RELOAD_FIRST):
        ast.parse(_cell(first).source)


# ---- Task 6: scoring, benchmark, decision, checkpoint, review script ---------
QUALITY_FIRST = "# D4.3 · Same-row quality and gate verdicts"
D44_FIRST = "# D4.4 — your work goes here"
DECISION_FIRST = "# M4: decision (run after the paired review is saved)"
CHECKPOINT_FIRST = "# Add your genuine standalone Module 4 checkpoint outputs here."

# The Module 1–3 cells rerun in the Module 4 Colab session, by first line (the runbook lists them by heading).
M4_SESSION_M3_CELLS = [
    '"""Run this cell first in a fresh Colab session, before importing model libraries."""',
    "import torch, json, os, re, time, random",
    '"""Given evidence utilities for RiskLens.',
    "from transformers import AutoProcessor, AutoModelForImageTextToText",
    "from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig",
    "def build_index(texts):",
    "# ⚙️ GIVEN · CAPSTONE_DOCS",
    "# M1 run setup (Colab)",
    "# M3-PURE: setup",
    "# Stage 3 · GPU memory",
    "# D3.2 + D3.3 · The dataset card",
    "# M3-PURE: rules",
    "# M3-PURE: training",
    "# D3.4 · Train function",
    "# D3.4 · Train or load run A",
]
WRITERS = {"write_json", "freeze_record", "record_metrics", "save_pretrained", "write_text", "write_bytes",
           "copytree", "push_to_hub", "upload_folder"}
GUARDS = ("TRAIN_MODE == 'train'", "m3_guard(", "run2_guard(", "m1_guard(", "m2_guard(")  # as ast.unparse prints them


def _record(n_ok, cosine, seconds=2.0, tokens=100):
    return [{"id": f"r{i}", "text": GOOD if i < n_ok else "", "new_tokens": tokens, "prompt_tokens": 400,
             "seconds": seconds, "hit_limit": False} for i in range(28)]


def _fixture_evidence():
    arms = {
        "reference": {"arm": "reference", "identity": {"lora_layers": 196, "quantized_layer_classes": ["Linear4bit"]},
                      "footprint_bytes": 1200 * 2**20, "peak_bytes": 1500 * 2**20, "records": _record(28, 0.9)},
        "folded_half": {"arm": "folded_half", "identity": {"lora_layers": 0, "quantized_layer_classes": []},
                        "footprint_bytes": 3000 * 2**20, "peak_bytes": 3300 * 2**20, "records": _record(28, 0.9)},
        "folded_int8": {"arm": "folded_int8", "identity": {"lora_layers": 0, "quantized_layer_classes": ["Linear8bitLt"]},
                        "footprint_bytes": 2000 * 2**20, "peak_bytes": 2300 * 2**20, "records": _record(27, 0.9, 5.0)},
        "folded_nf4": {"arm": "folded_nf4", "identity": {"lora_layers": 0, "quantized_layer_classes": ["Linear4bit"]},
                       "footprint_bytes": 1250 * 2**20, "peak_bytes": 1550 * 2**20, "records": _record(28, 0.9, 3.0)},
    }
    scores = {"reference": {"format_rate": 1.0, "n_format_ok": 28, "n": 28, "content_cosine": 0.91},
              "folded_half": {"format_rate": 1.0, "n_format_ok": 28, "n": 28, "content_cosine": 0.905},
              "folded_int8": {"format_rate": 27 / 28, "n_format_ok": 27, "n": 28, "content_cosine": 0.90},
              "folded_nf4": {"format_rate": 1.0, "n_format_ok": 28, "n": 28, "content_cosine": 0.88}}
    gate = {"max_format_drop_pts": 3.6, "max_content_drop_pts": 2.0}
    quality = {"scores": scores,
               "verdicts": {c: quality_gate(scores["reference"], scores[c], gate) for c in ["folded_int8", "folded_nf4"]},
               "control": quality_gate(scores["reference"], scores["folded_half"], gate)}
    bench = {a: {"latency": risklens_support.latency_summary([r["seconds"] for r in arms[a]["records"]]),
                 "throughput_tok_s": 50.0, "cost_per_1000": 0.2} for a in arms}
    decision = {"chosen": "folded_int8", "fell_back": True, "rejected": {"folded_nf4": "failed gate"}}
    reload = {"arm": "folded_int8", "row_id": "r0", "format_ok": True, "matches_2a": True}
    build = {"folded_files": {"model.safetensors": "x", "config.json": "y"}}
    return build, arms, quality, bench, decision, reload


def test_checkpoint_table_rows():
    table = M["checkpoint_table"](*_fixture_evidence())
    assert [r["arm"] for r in table] == ["reference", "folded_half", "folded_int8", "folded_nf4"]
    by = {r["arm"]: r for r in table}
    assert by["folded_half"]["verdict"] == "control" and by["reference"]["verdict"] == "reference"
    assert by["folded_nf4"]["verdict"] == "FAIL" and by["folded_int8"]["verdict"] == "PASS"
    assert by["folded_half"]["footprint_ratio"] == 1.0
    assert by["folded_int8"]["footprint_ratio"] == 1.5 and by["folded_int8"]["footprint_mib"] == 2000.0
    assert by["folded_int8"]["format_rate"] == 27 / 28 and by["folded_int8"]["n_format_ok"] == 27
    assert by["folded_int8"]["format_drop_pts"] == pytest.approx(100 / 28)
    assert by["reference"]["format_drop_pts"] == 0.0 and by["reference"]["content_drop_pts"] == 0.0
    assert by["folded_int8"]["p50_s"] == 5.0 and by["folded_int8"]["cost_per_1000"] == 0.2
    assert by["folded_int8"]["chosen"] is True and by["folded_nf4"]["chosen"] is False
    assert by["folded_int8"]["reload_matches_2a"] is True and "reload_matches_2a" not in by["folded_nf4"]


def test_decision_record_links_gate_and_follows_rule():
    _, _, quality, _, _, _ = _fixture_evidence()
    review = {"arms": {"folded_int8": {"rows": [], "unsupported_change": False}}, "confirmed_by": "Brandon"}
    payload = {"arm_to_ship": "folded_nf4", "fallback_order": ["folded_nf4", "folded_int8", "reference"]}
    gate_record = {"sha256": stable_hash(payload), "payload": payload}
    d = M["decision_record"](quality, review, gate_record)
    assert d["chosen"] == "folded_int8" and d["fell_back"] is True and d["intended"] == "folded_nf4"
    assert d["rejected"] == {"folded_nf4": "failed gate"} and d["gate_sha256"] == stable_hash(payload)
    with pytest.raises(ValueError):
        M["decision_record"](quality, review, {**gate_record, "sha256": "edited"})
    assert d["links"]["quality"] == "evidence/m4_quality_v2.json" and d["links"]["bench"] == "evidence/m4_bench_v2.json"
    assert d["links"]["build"] == "evidence/m4_build_v2.json" and d["links"]["review"] == "evidence/m4_review_v1.json"
    assert d["links"]["arm_files"]["folded_int8"] == "evidence/m4_arm_folded_int8_v2.json"
    assert d["links"]["gate"] == "evidence/gate_v1.json" and d["measurement_run"] == "v2"
    assert d["review_confirmed_by"] == "Brandon"


def test_checkpoint_never_calls_analyze_product():
    src = _cell(CHECKPOINT_FIRST).source
    assert "analyze_product" not in src
    assert src.startswith(CHECKPOINT_FIRST + "\n# Do not use an integration stub to satisfy this checkpoint.\n")
    assert 'record_metrics("stage4_compression"' in src and "checkpoint_table(" in src


def test_cost_uses_mean_not_p50():
    src = _cell(D44_FIRST).source
    assert re.search(r'"cost_per_1000":\s*cost_per_1000\(_lat\["mean_s"\],\s*GATE\["gpu_price_per_h"\]', src)
    assert re.search(r'"p50_cost_proxy":\s*cost_per_1000\(_lat\["p50_s"\]', src)
    assert "latency_summary(" in src and "throughput(" in src


def test_quality_cell_checks_embedder_and_uses_given_gate():
    src = _cell(QUALITY_FIRST).source
    assert src.index("check_embedder(EMBEDDER_REVISION)") < src.index("arm_scores(")
    assert "quality_gate(" in src and "determinism_diff(" in src and 'r["output"]' in src


def _guarded(node, parents):
    """Under a TRAIN_MODE == "train" or evidence-guard branch, or inside a throwaway temporary directory."""
    for p in parents:
        if isinstance(p, ast.If) and any(g in ast.unparse(p.test) for g in GUARDS):
            return True
        if isinstance(p, ast.With) and any("TemporaryDirectory" in ast.unparse(i.context_expr) for i in p.items):
            return True
    return False


def test_session_m3_cells_write_nothing():
    cells = [_cell(first) for first in M4_SESSION_M3_CELLS]
    trees = [ast.parse(c.source) for c in cells]
    # Functions defined in the session cells that write when called.
    writing_fns = set()
    for tree in trees:
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)]
            if any(getattr(c.func, "attr", getattr(c.func, "id", "")) in WRITERS for c in calls):
                writing_fns.add(fn.name)
    problems = []
    for first, tree in zip(M4_SESSION_M3_CELLS, trees):
        def visit(node, parents):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                return
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                if (name in WRITERS or name in writing_fns) and not _guarded(node, parents):
                    problems.append(f"{first}: {ast.unparse(node)[:80]}")
            for child in ast.iter_child_nodes(node):
                visit(child, parents + [node])
        visit(tree, [])
    assert not problems, problems


def _review_script():
    spec = importlib.util.spec_from_file_location("m4_review", ROOT / "scripts/m4_review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _review(rows):
    checks = {k: {"ok": True, "note": "same"} for k in
              ["product_identity", "cited_sources", "severity", "uncertainty", "recommended_action"]}
    return {"arms": {"folded_nf4": {"rows": [{"id": i, "checks": dict(checks)} for i in rows],
                                    "unsupported_change": False}},
            "confirmed_by": "Brandon Johnson", "confirmed_utc": "2026-12-27T12:00:00+00:00"}


def test_review_freeze_validation(tmp_path):
    script = _review_script()
    expected = {"folded_nf4": ["a", "b"]}
    script.validate_review(_review(["a", "b"]), expected)
    bad = _review(["a", "b"]); del bad["arms"]["folded_nf4"]["rows"][0]["checks"]["severity"]
    with pytest.raises(ValueError):
        script.validate_review(bad, expected)
    bad = _review(["a", "b"]); bad["arms"]["folded_nf4"]["unsupported_change"] = "no"
    with pytest.raises(ValueError):
        script.validate_review(bad, expected)
    bad = _review(["a"])
    with pytest.raises(ValueError):
        script.validate_review(bad, expected)
    bad = _review(["a", "b"]); bad["confirmed_by"] = " "
    with pytest.raises(ValueError):
        script.validate_review(bad, expected)
    src, out = tmp_path / "review.json", tmp_path / "evidence" / "m4_review_v1.json"
    src.write_text(json.dumps(_review(["a", "b"])))
    record = script.freeze_review(src, out, expected)
    assert json.loads(out.read_text())["sha256"] == record["sha256"] == stable_hash(_review(["a", "b"]))


def test_stage4_cell_order():
    firsts = ["# M4-PURE: setup", "# M4-PURE: measures", HELPERS_FIRST, GATE_FIRST_LINE, D42_FIRST, QUALITY_FIRST,
              D43_FIRST, D44_FIRST, DECISION_FIRST, RELOAD_FIRST, CHECKPOINT_FIRST, "# Module 5 ·"]
    positions = [next(i for i, c in enumerate(nb.cells) if c.source.startswith(f)) for f in firsts]
    assert positions == sorted(positions), dict(zip(firsts, positions))


def test_review_sheet_and_expected_rows(tmp_path, monkeypatch):
    script = _review_script()
    (tmp_path / "evidence").mkdir()
    (tmp_path / "data").mkdir()
    shutil.copy(ROOT / "evidence/analyst_data_split_v1.json", tmp_path / "evidence")
    shutil.copy(NB_PATH, tmp_path / "capstone_starter.ipynb")
    ids = [r["id"] for r in SPLIT["test"]]
    ref = [{"id": i, "text": r["output"]} for i, r in zip(ids, SPLIT["test"])]
    nf4 = [dict(r) for r in ref]
    nf4[-1]["text"] = ""   # one format failure the sample may not include
    for arm, recs in [("reference", ref), ("folded_nf4", nf4)]:
        (tmp_path / M["arm_path"](arm)).write_text(json.dumps({"records": recs}))
    monkeypatch.setattr(script, "ROOT", tmp_path)
    monkeypatch.setattr(script, "EVIDENCE", tmp_path / "evidence")
    ns = script.notebook_namespace()
    rows = script.expected_rows(ns, ["folded_nf4"])["folded_nf4"]
    assert ids[-1] in rows and len(rows) in (6, 7) and rows == [i for i in ids if i in rows]
    script.write_sheet(ns, "folded_nf4")
    sheet = (tmp_path / "data/m4_review_sheet_folded_nf4.md").read_text()
    assert all(f"## {i}" in sheet for i in rows) and "(empty report)" in sheet


# ---- Task 7: technique note, method note, runbook ----------------------------
def _markdown(start):
    hits = [c for c in nb.cells if c.cell_type == "markdown" and c.source.startswith(start)]
    assert len(hits) == 1, (start, len(hits))
    return hits[0]


def test_technique_note_covers_rubric_pairs():
    note = _markdown("### Technique note (C4.1)")
    text = note.source.lower()
    for phrase in ["data parallelism", "model parallelism", "training-time", "inference-time",
                   "teacher-output distillation", "logit distillation", "adapter folding", "multi-model merging",
                   "quantization", "bottleneck", "device placement"]:
        assert phrase in text, phrase
    assert "evidence/gate_v1.json" in note.source and "ARM_SETTINGS" in note.source
    idx = nb.cells.index(note)
    assert nb.cells[idx + 1].source.startswith("### ✏️ D4.1")


def test_method_note_explains_latency():
    note = _markdown("#### D4.4 · How the serving numbers were measured")
    text = note.source.lower()
    for phrase in ["warm-up", "28", "perf_counter", "synchron", "max_new_tokens", "mean", "p50",
                   "not a production sla", "dequantiz", "save memory without reducing latency", "assumption"]:
        assert phrase in text, phrase
    d44 = next(i for i, c in enumerate(nb.cells) if c.source.startswith(D44_FIRST))
    assert nb.cells[d44 + 1] is note


def test_runbook_lists_session_cells_by_heading():
    book = _markdown("#### Module 4 session runbook")
    setup = next(i for i, c in enumerate(nb.cells) if c.source.startswith("# M4-PURE: setup"))
    assert nb.cells[setup + 1] is book
    for first in ["# Stage 3 · GPU memory", "# D3.2 + D3.3 · The dataset card", "# D3.4 · Train or load run A",
                  HELPERS_FIRST, QUALITY_FIRST, DECISION_FIRST, RELOAD_FIRST, "Restart session", "Run all",
                  "_v2", "M4_RUN", "pip uninstall -y torchao", "free -h", "pkill -f pyright-langserver",
                  "GIVEN · Evidence, contracts and measurement helpers"]:
        assert first.lstrip("# ") in book.source, first
    assert "failed fold" in book.source.lower() and "m4_arm_reference_v1.json" in book.source


def test_fold_memory_problem():
    problem = M["fold_memory_problem"]
    assert problem(8 * 2**30) is None and problem(int(7.5 * 2**30)) is None
    msg = problem(7 * 2**30)
    assert "7.0 GiB" in msg and "7.5 GiB" in msg and "Restart session" in msg


def test_d42_checks_memory_before_folding():
    src = _cell(D42_FIRST).source
    assert src.index("fold_memory_problem(") < src.index("fold_to(FOLDED_DIR)")
    assert "/proc/meminfo" in src and "MemAvailable" in src


def test_no_hardcoded_per_vm_paths():
    import re
    start = next(i for i, c in enumerate(nb.cells) if c.source.startswith("# M4-PURE: setup"))
    end = next(i for i, c in enumerate(nb.cells) if c.source.startswith("# Module 5 ·"))
    # Code only: the write-ups (the decision note) name the actual v2 files on purpose.
    texts = [c.source for c in nb.cells[start:end] if c.cell_type == "code"] + [(ROOT / "scripts/m4_review.py").read_text()]
    per_vm = re.compile(r"m4_(arm_\w+|build|quality|bench|reload)_v\d")
    for text in texts:
        for line in text.splitlines():
            if per_vm.search(line) and "m4_arm_reference_v1.json" not in line:
                raise AssertionError(line)
    for first, kept in [(DECISION_FIRST, "evidence/m4_decision_v1.json"),
                        (CHECKPOINT_FIRST, "evidence/m4_checkpoint_v1.json"),
                        (D43_FIRST, "evidence/m4_decision_v1.json")]:
        assert kept in _cell(first).source, (first, kept)
    assert 'FROZEN = EVIDENCE / "m4_review_v1.json"' in (ROOT / "scripts/m4_review.py").read_text()


# ---- Task 4: the frozen gate --------------------------------------------------
def test_frozen_gate_matches_cell(gate_ns):
    frozen = json.loads((ROOT / "evidence/gate_v1.json").read_text(encoding="utf-8"))
    assert stable_hash(gate_ns["GATE"]) == frozen["sha256"] == stable_hash(frozen["payload"])
    assert frozen["payload"]["reference"]["adapter_sha256"].startswith("e8d5cda6")  # run A, not run B (dda9c32e)


def test_frozen_gate_reverifies_through_script():
    record = _gate_script()
    assert record.read_price(NB_PATH) == json.loads((ROOT / "evidence/gate_v1.json").read_text())["payload"]["gpu_price_per_h"]


# ---- Task 8: the session's evidence ------------------------------------------
def _ev(name):
    return json.loads((ROOT / "evidence" / name).read_text(encoding="utf-8"))


def test_stage4_metrics_entry_comes_from_the_saved_evidence():
    metrics = json.loads((ROOT / "capstone_metrics.json").read_text(encoding="utf-8"))
    history = [json.loads(l) for l in (ROOT / "capstone_metrics_history.jsonl").read_text(encoding="utf-8").splitlines()
               if l.strip()]
    assert [h["stage"] for h in history] == ["stage1_vlm", "stage2_rag", "stage2_rag", "stage3_analyst",
                                             "stage4_compression"]
    m = metrics["stage4_compression"]
    assert m == history[-1]["metrics"]
    decision = _ev("m4_decision_v1.json")
    assert (m["chosen_arm"], m["intended_arm"], m["fell_back"]) == (decision["chosen"], decision["intended"], True)
    assert decision["chosen"] == "reference" and decision["measurement_run"] == "v2"


def test_session_v2_arms_share_one_vm_and_versions():
    arms = {a: _ev(f"m4_arm_{a}_v2.json") for a in M["ARMS"]}
    assert {r["gpu"] for r in arms.values()} == {"Tesla T4"}
    assert len({json.dumps(r["versions"], sort_keys=True) for r in arms.values()}) == 1
    assert _ev("m4_build_v2.json")["versions"] == arms["reference"]["versions"]
    assert all(r["identity"]["ok"] and len(r["records"]) == 28 for r in arms.values())
    v1 = _ev("m4_arm_reference_v1.json")   # attempt v1's record, from the VM that was lost
    assert [r["text"] for r in v1["records"]] == [r["text"] for r in arms["reference"]["records"]]


# ---- Task 9: the write-ups quote only numbers recomputed from the saved evidence ---------
def _numbers():
    """Every number the decision note and the summary quote, recomputed from the evidence files."""
    q, b = _ev("m4_quality_v2.json"), _ev("m4_bench_v2.json")
    arms = {a: _ev(f"m4_arm_{a}_v2.json") for a in M["ARMS"]}
    rev = _ev("m4_review_v1.json")["payload"]
    mib = {a: r["footprint_bytes"] / 2**20 for a, r in arms.items()}
    half_fail = [r["id"] for r in arms["folded_half"]["records"] if not format_ok(r["text"])]
    return {
        "q": q, "b": b, "dec": _ev("m4_decision_v1.json"), "rel": _ev("m4_reload_v2.json"), "rev": rev,
        "mib": {a: f"{v:.1f} MiB" for a, v in mib.items()},
        "ratio": {a: f"{mib['folded_half'] / v:.2f}" for a, v in mib.items()},
        "drops": {a: f"{v['format_drop_pts']:.2f} / {v['content_drop_pts']:.2f}" for a, v in q["verdicts"].items()},
        "mean": {a: f"{v['latency']['mean_s']:.2f} s" for a, v in b.items()},
        "p50": {a: f"{v['latency']['p50_s']:.2f} s" for a, v in b.items()},
        "p95": {a: f"{v['latency']['p95_s']:.2f} s" for a, v in b.items()},
        "tok": {a: f"{v['throughput']['tok_per_s']:.1f} tok/s" for a, v in b.items()},
        "cost": {a: f"${v['cost_per_1000']:.4f}" for a, v in b.items()},
        "nf4_cost_share": f"{b['folded_nf4']['cost_per_1000'] / b['reference']['cost_per_1000']:.0%}",
        "nf4_speedup": f"{b['folded_nf4']['throughput']['tok_per_s'] / b['reference']['throughput']['tok_per_s']:.1f}×",
        "severity_kept": {a: f"{sum(r['checks']['severity']['ok'] for r in v['rows'])} of {len(v['rows'])}"
                          for a, v in rev["arms"].items()},
        "same_as_m3": f"{q['determinism']['same']} of {len(arms['reference']['records'])}",
        "half_format": f"{q['scores']['folded_half']['n_format_ok']}/{q['scores']['folded_half']['n']}",
        "half_fail": half_fail,
        "half_drop": f"{q['control']['format_drop_pts']:.2f}",
        "reload_s": f"{_ev('m4_reload_v2.json')['seconds']:.1f} s",
    }


def _quotes_numbers(md, n):
    missing = [s for s in [
        n["mib"]["reference"], n["mib"]["folded_half"], n["mib"]["folded_int8"], n["mib"]["folded_nf4"],
        n["ratio"]["reference"], n["ratio"]["folded_int8"], n["ratio"]["folded_nf4"],
        n["drops"]["folded_nf4"], n["drops"]["folded_int8"],
        n["mean"]["reference"], n["mean"]["folded_nf4"], n["mean"]["folded_int8"],
        n["cost"]["reference"], n["cost"]["folded_nf4"], n["cost"]["folded_int8"],
        n["tok"]["reference"], n["tok"]["folded_nf4"], n["tok"]["folded_int8"],
        n["nf4_cost_share"], n["nf4_speedup"]] if s not in md]
    assert not missing, missing


def test_decision_note_quotes_the_saved_evidence():
    note = _markdown("#### D4.3 · Decision note")
    decision = next(i for i, c in enumerate(nb.cells) if c.source.startswith(DECISION_FIRST))
    assert nb.cells[decision + 1] is note
    md, n = note.source, _numbers()
    assert n["dec"]["chosen"] == "reference" and "**Served: the Module 3 reference**" in md
    _quotes_numbers(md, n)
    for s in [n["p50"]["reference"], n["p95"]["reference"], n["p50"]["folded_nf4"], n["p95"]["folded_nf4"],
              n["severity_kept"]["folded_nf4"], n["same_as_m3"], n["half_format"], n["half_drop"], n["reload_s"],
              n["rel"]["row_id"], "review found unsupported change", "SH-221", "dust screen",
              "stepped on the heater", "SEVERE", *n["half_fail"]]:
        assert s in md, s
    assert n["severity_kept"]["folded_nf4"] == n["severity_kept"]["folded_int8"] == "6 of 6"
    for f in ["gate_v1.json", "m4_quality_v2.json", "m4_bench_v2.json", "m4_build_v2.json", "m4_review_v1.json",
              "m4_decision_v1.json", "m4_reload_v2.json", "m4_checkpoint_v1.json", "m4_arm_reference_v1.json"]:
        assert f"evidence/{f}" in md, f
    text = md.lower()
    for limit in ["proxy", "512 tokens", "3.57", "regression check", "not a production sla", "$0.35", "2026-12-24",
                  "2026-12-27t01:03:23z", "production-ready", "dequantiz", "latency did not decide", "folder: null"]:
        assert limit in text, limit


def test_checkpoint_record_recomputes_from_the_evidence():
    saved = _ev("m4_checkpoint_v1.json")
    arms = {a: _ev(f"m4_arm_{a}_v2.json") for a in M["ARMS"]}
    table = M["checkpoint_table"](_ev("m4_build_v2.json"), arms, _ev("m4_quality_v2.json"), _ev("m4_bench_v2.json"),
                                  _ev("m4_decision_v1.json"), _ev("m4_reload_v2.json"))
    assert saved["table"] == table
    assert saved["decision"] == _ev("m4_decision_v1.json") and saved["reload"] == _ev("m4_reload_v2.json")
    assert [r["arm"] for r in table if r["chosen"]] == ["reference"]


def test_module4_summary():
    text = (ROOT / "submissions/module4/SUMMARY.md").read_text(encoding="utf-8")
    summary = text.split("## Summary", 1)[1].split("\n## ", 1)[0]
    assert len(summary.split()) <= 200
    evidence_map = text.split("## Where the evidence is", 1)[1].split("\n## ", 1)[0]
    order = [evidence_map.index(f"| C4.{k}") for k in (2, 1, 3, 4, 5)]
    assert order == sorted(order)
    n = _numbers()
    _quotes_numbers(text, n)
    issues = text.split("## Known issues", 1)[1]
    for s in ['GATE["arm_to_ship"]', "stage4_ship", "attempt v1", "SH-221", "m4-gate-frozen", "2026-12-27T01:03:23Z",
              "folder: null", n["half_format"]]:
        assert s in text, s
    assert 'GATE["arm_to_ship"]' in issues and "m4-submission-1" in text


# ---- Final review fix pass: each assertion pins one finding ------------------------------
DRIVE_CREATED = {"build": "08:10:48Z", "first_compressed": "08:13:30Z"}


def test_write_ups_answer_the_final_review():
    note = _markdown("#### D4.3 · Decision note").source
    d44 = _markdown("#### D4.4 · How the serving numbers were measured").source
    summary = (ROOT / "submissions/module4/SUMMARY.md").read_text(encoding="utf-8")
    step2a = next(r for r in _ev("m4_arm_reference_v2.json")["records"] if r["id"] == _ev("m4_reload_v2.json")["row_id"])
    # 1. The reload time is one un-warmed generation; the reference path loads nothing.
    for md in (note, summary):
        assert "including the load" not in md and "does not include loading" in md
        assert f"{step2a['seconds']:.1f} s in step 2a" in md and "loads nothing" in md
    # 2. C4.4 states input and output lengths, per arm, from the bench file.
    b = _ev("m4_bench_v2.json")
    p = b["reference"]["prompt_tokens"]
    assert all(v["prompt_tokens"] == p for v in b.values())
    assert f"{p['min']}–{p['max']} tokens (mean {p['mean']:.0f})" in d44
    for arm, v in b.items():
        n = v["new_tokens"]
        assert f"`{arm}` {n['min']}–{n['max']} (mean {n['mean']:.1f})" in d44, arm
    assert "partly reflect" in d44
    # 3. The fallback's own error on the deciding row; the review is relative, not a factual check.
    assert "carries the factual check" not in note
    assert "working as designed" in note and "relative to the reference, on 6 of 28 rows" in note
    ref = _ev("m4_arm_reference_v2.json")["records"]
    for md in (note, summary):
        assert f"{sum('m3_space_heeler_' in r['text'] for r in ref)} of its {len(ref)} reports" in md
    # 4. What was fixed before the results and what was written after.
    assert "frozen on 2026-12-27" in note and "written on 2026-12-29" in note and "stricter reading" in note
    # 5. Outside evidence for both sides of the chronology, and the exact GitHub record.
    for md in (note, summary):
        assert DRIVE_CREATED["build"] in md and DRIVE_CREATED["first_compressed"] in md
        assert "07:24:26Z" in md and "4aa6444" in md and "branch" in md
        assert "push of the gate commit and tag" not in md and "with the tag `m4-gate-frozen` at" not in md
    # Re-graded minors: v1/v2, execution order, what PASS means, hedged causes, rule 3's wording.
    assert "measurement attempt" in note and "24–31" in note and "32–34" in note
    assert "PASS is the numeric gate verdict only" in note
    assert "its unmerged LoRA layers add extra matrix multiplies" not in note and "likely" in note
    assert "no compressed arm met the gate" in note
