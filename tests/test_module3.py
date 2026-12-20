"""Module 3 (Stage 3 fine-tuned Analyst) notebook harness and tests."""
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
    """Exec the `# M3-PURE: <name>` code cells, in the order given, into a namespace that starts from risklens_support."""
    ns = dict(vars(risklens_support))
    ns["__name__"] = "m3_test"
    for name in names:
        marker = f"# M3-PURE: {name}"
        cells = [c for c in _code_cells(nb) if c.source.split("\n", 1)[0].strip() == marker]
        if not cells:
            raise KeyError(name)
        for cell in cells:
            exec(compile(cell.source, f"<M3-PURE {name}>", "exec"), ns)
    return ns


# ---- Task 1: harness, setup cell, workspace release -------------------------

def test_stage3_headings_present():
    for h in ["✏️ D3.2", "✏️ D3.1", "D3.4 ·", "✏️ D3.5", "✏️ D3.7", "📊 Evaluation · Stage 3"]:
        assert any(h in c.source for c in nb.cells if c.cell_type == "markdown"), h


def test_given_stage3_eval_still_guarded():
    cell = next(c for c in nb.cells if c.source.startswith("# D3.6 · Preserve all judge identities"))
    recorded = json.loads((ROOT / "tests/m1_given_cells.json").read_text())
    assert hashlib.sha256(cell.source.encode()).hexdigest() in recorded["hashes"]
    assert {77, 79, 81, 83, 85} <= set(recorded["excluded_upstream_indices"])


def test_m3_guard_modes(tmp_path):
    guard = pure_namespace("setup")["m3_guard"]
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


def test_training_is_off_by_default():
    assert pure_namespace("setup")["TRAIN_MODE"] == "load"


def test_setup_cell_opens_stage3():
    idx = next(i for i, c in enumerate(nb.cells) if "# STAGE 3 ·" in c.source)
    assert nb.cells[idx + 1].source.startswith("# M3-PURE: setup")


# ---- Task 2: rules and inputs ------------------------------------------------
import copy

from risklens_support import REQUIRED_SECTIONS, format_ok, make_input, split_input

DATA = ROOT / "data"
CORPUS = json.loads((ROOT / "evidence/rag_gold_v1.json").read_text(encoding="utf-8"))["payload"]["corpus"]
AUTHORED = {"origin": "authored", "note": "fictional document written for Module 3"}


def _doc(source, product, split, text="Some facts about it."):
    return {"source": source, "product": product, "split": split, "kind": "doc", "text": text, "facts": ["f"],
            "provenance": AUTHORED}


def _scenario(sid, product, ptype, split, covered, case, defect, seen, severity="minor", key_docs=()):
    tail = f"; {severity}." if severity else "."
    return {"id": sid, "product": product, "product_type": ptype, "split": split, "covered": covered, "case": case,
            "defect": defect, "severity": severity, "note": f"{ptype}. {defect}: {seen}{tail}",
            "key_docs": list(key_docs)}


def good_inputs():
    docs = [_doc("m3_iron_spec", "iron", "train"), _doc("m3_iron_service", "iron", "train"),
            _doc("m3_fan_spec", "fan", "validation"), _doc("m3_fan_service", "fan", "validation"),
            _doc("m3_grill_spec", "grill", "test"), _doc("m3_grill_service", "grill", "test")]
    scenarios = [
        _scenario("iron-01", "iron", "Steam iron", "train", True, "supported", "clogged_vents", "Crust fills the vents",
                  key_docs=["m3_iron_service"]),
        _scenario("iron-02", "iron", "Steam iron", "train", True, "not_established", "bent_stand", "The stand is bent"),
        _scenario("mug-01", "mug", "Mug", "train", False, "uncovered", "loose_handle", "The handle wobbles", "moderate"),
        _scenario("fan-01", "fan", "Desk fan", "validation", True, "condition", "bent_guard", "The guard is pushed in",
                  key_docs=["m3_fan_spec"]),
        _scenario("grill-01", "grill", "Electric grill", "test", True, "supported", "peeling", "Coating has lifted", None,
                  key_docs=["m3_grill_spec"]),
        _scenario("bottle-01", "bottle", "Bottle", "test", False, "uncovered", "chipped_rim", "A chip is missing", "severe")]
    return docs, scenarios


def test_note_severity_uses_last_word():
    sev = pure_namespace("inputs")["note_severity"]
    assert sev("Mug. mark: A severe-looking mark on the side; minor.") == "minor"
    assert sev("Mug. mark: A severe-looking mark on the side.") is None
    assert sev("Mug. mark: A mark; severe in places; moderate.") == "moderate"


def test_rules_name_every_heading_in_order():
    rules = pure_namespace("rules")["ANALYST_RULES"]
    pos = [rules.index(h) for h in REQUIRED_SECTIONS]
    assert pos == sorted(pos)
    assert "180 words" in rules


def test_messages_shapes():
    ns = pure_namespace("rules")
    msgs = ns["analyst_messages"]("INPUT")
    assert msgs == [{"role": "system", "content": ns["ANALYST_RULES"]}, {"role": "user", "content": "INPUT"}]
    teacher = ns["teacher_messages"]("INPUT")
    assert [m["role"] for m in teacher] == ["system", "user", "assistant", "user", "assistant", "user"]
    assert teacher[0]["content"].startswith(ns["ANALYST_RULES"]) and teacher[-1]["content"] == "INPUT"


def test_teacher_examples_are_valid_and_outside_the_products():
    ns = pure_namespace("rules")
    for user, report in ns["TEACHER_EXAMPLES"]:
        split_input({"input": user})
        assert format_ok(report) and report.startswith("## ROOT CAUSE ANALYSIS")
    path = DATA / "m3_scenarios.json"
    if not path.exists():
        pytest.skip("scenarios are authored in Task 3")
    types = {s["product_type"] for s in json.loads(path.read_text(encoding="utf-8"))}
    for user, _ in ns["TEACHER_EXAMPLES"]:
        assert split_input({"input": user})[0].split(". ", 1)[0] not in types


def test_teacher_never_sees_case_type():
    ns = pure_namespace("rules")
    text = "\n".join(m["content"] for m in ns["teacher_messages"]("INPUT"))
    for label in ("not_established", "uncovered", "case type", "key_docs"):
        assert label not in text


def test_check_inputs_accepts_good_fixture():
    pure_namespace("inputs")["check_inputs"](*good_inputs())


@pytest.mark.parametrize("name, edit", [
    ("product in two splits", lambda d, s: s[1].update(split="validation")),
    ("document split differs", lambda d, s: d[0].update(split="test")),
    ("duplicate note", lambda d, s: s[1].update(note=s[0]["note"], defect=s[0]["defect"])),
    ("same defect twice", lambda d, s: s[1].update(defect="clogged_vents", note="Steam iron. clogged_vents: Other text; minor.")),
    ("model number", lambda d, s: s[0].update(note="Steam iron. clogged_vents: Crust fills the SI-310 vents; minor.")),
    ("note prefix", lambda d, s: s[0].update(note="clogged_vents: Crust fills the vents; minor.")),
    ("severity mismatch", lambda d, s: s[0].update(severity="severe")),
    ("bottle outside test", lambda d, s: s[5].update(split="train")),
    ("bottle defect reused", lambda d, s: s[2].update(defect="chipped_rim", note="Mug. chipped_rim: A bit is gone; moderate.")),
    ("no key document", lambda d, s: s[0].update(key_docs=[])),
    ("unknown key document", lambda d, s: s[0].update(key_docs=["m3_nope"])),
    ("duplicate id", lambda d, s: s[1].update(id="iron-01")),
    ("bad case", lambda d, s: s[2].update(case="supported")),
])
def test_check_inputs_rejects(name, edit):
    docs, scenarios = copy.deepcopy(good_inputs())
    edit(docs, scenarios)
    with pytest.raises(ValueError):
        pure_namespace("inputs")["check_inputs"](docs, scenarios)


def test_split_pool_has_no_foreign_docs():
    docs, _ = good_inputs()
    pool = pure_namespace("inputs")["split_pool"](CORPUS, docs, "train")
    assert len(CORPUS) == 126 and len(pool) == 128
    assert [p["source"] for p in pool[-2:]] == ["m3_iron_spec", "m3_iron_service"]
    assert all(set(p) == {"source", "text", "kind"} for p in pool)


def _fake_retrieve(query, k=4):
    return [{"source": f"s{i}", "text": f"text {i}", "kind": "doc", "score": 1.0 - i / 10} for i in range(k)]


def test_build_row_trims_lowest_ranked():
    ns = pure_namespace("inputs")
    _, scenarios = good_inputs()
    count = lambda text: 600 if text.count("\n- s") > 2 else 500  # over the limit until two passages are left
    row = ns["build_row"](scenarios[0], _fake_retrieve, count)
    assert row["n_trimmed"] == 2 and row["evidence_ids"] == ["s0", "s1"]
    assert row["evidence"] == "- s0: text 0\n- s1: text 1"
    with pytest.raises(ValueError):
        ns["build_row"](scenarios[0], _fake_retrieve, lambda text: 600)


def test_build_row_round_trips():
    ns = pure_namespace("inputs")
    _, scenarios = good_inputs()
    row = ns["build_row"](scenarios[0], _fake_retrieve, lambda text: 100)
    assert row["n_trimmed"] == 0 and split_input(row) == (row["note"], row["evidence"])
    assert row["input"] == make_input(row["note"], row["evidence"]) and row["case"] == "supported"


def test_coverage_problems():
    problems = pure_namespace("inputs")["coverage_problems"]
    docs, scenarios = good_inputs()
    rows = [{**scenarios[0], "evidence_ids": ["m3_iron_service", "review_001"]},            # fine
            {**scenarios[0], "id": "x1", "evidence_ids": ["m3_iron_spec"]},                  # key document missing
            {**scenarios[1], "id": "x2", "evidence_ids": ["review_001", "policy_returns"]},  # no own document
            {**scenarios[2], "evidence_ids": ["review_001"]},                                # uncovered: ignored
            {**scenarios[1], "id": "k1", "product": "kettle", "evidence_ids": ["auth_parts_catalog"]},
            {**scenarios[1], "id": "b1", "product": "blender", "evidence_ids": ["auth_service_bulletin_sb07"]}]
    assert problems(rows, docs) == ["x1", "x2", "b1"]


# ---- Task 3: authored documents and notes --------------------------------------
import re
from collections import Counter, defaultdict

ORIGINALS = {"kettle", "toaster", "blender"}
PROBE_MODELS = ("KT-2100", "TS-450", "BL-950")


def _data(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def test_authored_counts():
    docs, scenarios = _data("m3_product_docs.json"), _data("m3_scenarios.json")
    counts = Counter((s["split"], s["covered"]) for s in scenarios)
    assert counts == {("train", True): 188, ("train", False): 48, ("validation", True): 16, ("validation", False): 4,
                      ("test", True): 32, ("test", False): 8}
    assert len(docs) == 56 and len({s["product"] for s in scenarios}) == 39


def test_case_mix_per_product():
    mix = defaultdict(Counter)
    for s in _data("m3_scenarios.json"):
        mix[s["product"]][s["case"]] += 1
    for product, cases in mix.items():
        if product in ORIGINALS:
            assert cases["supported"] + cases["condition"] == 2 and cases["not_established"] == 2, product
        elif "uncovered" in cases:
            assert set(cases) == {"uncovered"} and cases["uncovered"] in (4, 8), product
        else:
            assert cases == {"supported": 4, "condition": 2, "not_established": 2}, product


def test_each_document_pair_has_six_facts():
    facts, n_docs = Counter(), Counter()
    for d in _data("m3_product_docs.json"):
        facts[d["product"]] += len(d["facts"])
        n_docs[d["product"]] += 1
        assert 45 <= len(d["text"].split()) <= 80, (d["source"], len(d["text"].split()))
        assert d["source"].startswith("m3_") and d["provenance"] == AUTHORED
    assert set(n_docs.values()) == {2} and min(facts.values()) >= 6


def test_part_codes_belong_to_one_product():
    owner = {}
    shared = {c for d in CORPUS for c in re.findall(r"\b[A-Z]{2,4}-\d+[A-Z]?\b", d["text"])}
    for d in _data("m3_product_docs.json"):
        for code in re.findall(r"\b[A-Z]{2,4}-\d+[A-Z]?\b", d["text"]):
            assert code not in shared, (d["source"], code)
            assert owner.setdefault(code, d["product"]) == d["product"], (d["source"], code)


def test_authored_files_pass_check_inputs():
    check, docs = pure_namespace("inputs")["check_inputs"], _data("m3_product_docs.json")
    check(docs, _data("m3_scenarios.json"))
    check(docs, _data("m3_trial_scenarios.json"))


def test_trial_is_separate():
    trial, scenarios = _data("m3_trial_scenarios.json"), _data("m3_scenarios.json")
    assert len(trial) == 10 and all(t["split"] == "train" for t in trial)
    used = {(s["product"], s["defect"]) for s in scenarios}
    assert not used & {(t["product"], t["defect"]) for t in trial}
    assert not {s["note"] for s in scenarios} & {t["note"] for t in trial}


def test_module1_wording_is_a_test_note():
    assert any(s["note"] == "Bottle. broken_large: A large crack on the rim; severe." and s["split"] == "test"
               for s in _data("m3_scenarios.json"))


def test_about_one_in_five_notes_omit_severity():
    scenarios = _data("m3_scenarios.json")
    assert 0.15 <= sum(s["severity"] is None for s in scenarios) / len(scenarios) <= 0.25


def test_probes_absent_from_training():
    text = json.dumps([_data("m3_product_docs.json"), _data("m3_scenarios.json"), _data("m3_trial_scenarios.json")])
    assert not any(model in text for model in PROBE_MODELS)
    probes = _data("m3_ood_probes.json")
    assert len(probes) == 3 and all(any(m in p["note"] for m in PROBE_MODELS) for p in probes)


def test_rules_exclude_other_products_documents():
    assert "Documents about other products do not apply" in pure_namespace("rules")["ANALYST_RULES"]


def test_rows_have_evidence_and_no_foreign_documents():
    ns, docs = pure_namespace("inputs"), _data("m3_product_docs.json")
    split_of = {d["source"]: d["split"] for d in docs}
    for name in ("m3_rows.json", "m3_trial_rows.json"):
        rows = _data(name)
        assert ns["coverage_problems"](rows, docs) == []
        for r in rows:
            assert r["input"] == make_input(r["note"], r["evidence"]) and r["evidence_ids"]
            assert all(split_of.get(e, r["split"]) == r["split"] for e in r["evidence_ids"]), r["id"]
    notes = {s["id"]: s["note"] for s in _data("m3_scenarios.json")}
    assert notes == {r["id"]: r["note"] for r in _data("m3_rows.json")}
