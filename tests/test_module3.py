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
    assert [m["role"] for m in teacher] == ["system"] + ["user", "assistant"] * len(ns["TEACHER_EXAMPLES"]) + ["user"]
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


N_DESIGNED = 296  # the notes the spec planned; the rest were added to training when review left too few covered rows


def test_authored_counts():
    docs, scenarios = _data("m3_product_docs.json"), _data("m3_scenarios.json")[:N_DESIGNED]
    counts = Counter((s["split"], s["covered"]) for s in scenarios)
    assert counts == {("train", True): 188, ("train", False): 48, ("validation", True): 16, ("validation", False): 4,
                      ("test", True): 32, ("test", False): 8}
    assert len(docs) == 56 and len({s["product"] for s in scenarios}) == 39


def test_case_mix_per_product():
    mix = defaultdict(Counter)
    for s in _data("m3_scenarios.json")[:N_DESIGNED]:
        mix[s["product"]][s["case"]] += 1
    for product, cases in mix.items():
        if product in ORIGINALS:
            assert cases["supported"] + cases["condition"] == 2 and cases["not_established"] == 2, product
        elif "uncovered" in cases:
            assert set(cases) == {"uncovered"} and cases["uncovered"] in (4, 8), product
        else:
            assert cases == {"supported": 4, "condition": 2, "not_established": 2}, product



def test_extra_notes_are_covered_training_notes_for_existing_products():
    scenarios = _data("m3_scenarios.json")
    designed, extra = scenarios[:N_DESIGNED], scenarios[N_DESIGNED:]
    train_products = {s["product"] for s in designed if s["split"] == "train" and s["covered"]}
    assert len(extra) == 67
    assert all(s["split"] == "train" and s["covered"] and s["product"] in train_products for s in extra)
    assert {s["case"] for s in extra} <= {"supported", "condition", "not_established"}


def test_no_product_is_mostly_cause_not_established_in_approved_training_rows():
    """Spec §3: few notes per product, so that 'cannot be determined' is never the usual answer for a product."""
    rows = {r["id"]: r for r in _data("m3_rows.json")}
    review = {d["id"]: d["decision"] for d in _data("m3_review.json")["claude"]}
    mix = defaultdict(Counter)
    for rid, decision in review.items():
        row = rows[rid]
        if decision == "approve" and row["split"] == "train" and row["covered"]:
            mix[row["product"]][row["case"]] += 1
    assert all(c["not_established"] * 2 <= sum(c.values()) for c in mix.values()), dict(mix)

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


# ---- Task 4: teacher client and report checks ------------------------------------
import importlib.util
import io

EVIDENCE = ("- m3_a: CP-40 cooker. Load limit 15 kg. Seals made before 2022-09 shrink; seal kit CP-7 is free.\n"
            "- m3_b: Cracks come from drops. Warranty: 24 months.")
ROW = {"id": "cooker-01", "covered": True, "severity": "moderate", "note": "Cooker. bent_rim: The rim is bent; moderate.",
       "evidence": EVIDENCE, "evidence_ids": ["m3_a", "m3_b"],
       "input": make_input("Cooker. bent_rim: The rim is bent; moderate.", EVIDENCE)}
GOOD = """## ROOT CAUSE ANALYSIS
**Product:** Cooker (CP-40)
**Defect:** The rim is bent.
**Severity:** MEDIUM
**Evidence:**
- Load limit is 15 kg [m3_a].
- Cracks come from drops [m3_b].
**Probable cause:** The load probably went over 15 kg [m3_a].
**Recommended action:** Stop using it and check the rim."""
WORDS = lambda text: len(text.split())


def _reasons(report, row=ROW, count=WORDS, finish="stop"):
    return pure_namespace("setup", "inputs", "checks")["check_report"](report, row, count, finish)


def test_good_report_passes():
    assert _reasons(GOOD) == []
    assert _reasons("\n" + GOOD + "\n") == []


def test_report_must_start_with_heading():
    assert "preamble" in _reasons("Here is the report:\n" + GOOD)
    assert "preamble" in _reasons("```markdown\n" + GOOD + "\n```")


def test_headings_must_be_complete_and_in_order():
    assert "format" in _reasons(GOOD.replace("**Probable cause:**", "Cause:"))
    assert "format" in _reasons(GOOD.replace("MEDIUM", "MEDIUM (moderate)"))
    lines = GOOD.split("\n")
    assert "format" in _reasons("\n".join([lines[0], lines[2], lines[1], *lines[3:]]))


def test_combined_citation_is_rejected():
    assert "combined_citation" in _reasons(GOOD.replace("[m3_a].\n-", "[m3_a, m3_b].\n-"))
    assert "combined_citation" in _reasons(GOOD.replace("[m3_a].\n-", "[m3_a; m3_b].\n-"))


def test_number_check_tokens():
    say = lambda text: _reasons(GOOD.replace("Stop using it and check the rim.", text))
    assert say("Keep the load under 15kg.") == []
    assert say("1. Stop using it.\n2) Check the rim.\n- 3. Call service.") == []
    assert say("1. Stop using it. 2. Check the rim.") == []
    assert say("Keep the load under 5. Stop using it.") == ["unsupported_number"]
    assert say("Seals from before 2022-09, or earlier in 2022, shrink.") == []
    assert say("Order kit CP-7, then check again in 24 months.") == []
    for wrong in ("Keep the load under 5 kg.", "Order kit CP-41.", "Order kit CP-70.", "Seals from 2022-10 shrink.",
                  "Wait 1.5 hours.", "It costs $12."):
        assert say(wrong) == ["unsupported_number"], wrong
    digits = {**ROW, "evidence_ids": ["auth_sb07", "m3_b", "m3_a"]}
    assert _reasons(GOOD.replace("[m3_b]", "[auth_sb07]"), digits) == []  # digits inside a cited ID are not facts


def test_severity_follows_note_word():
    assert _reasons(GOOD.replace("MEDIUM", "HIGH")) == ["severity"]
    silent = {**ROW, "severity": None}
    assert _reasons(GOOD.replace("MEDIUM", "HIGH"), silent) == [] and _reasons(GOOD, silent) == []


def test_citation_rules():
    assert _reasons(GOOD.replace("[m3_b]", "[m3_z]")) == ["unknown_citation"]
    bare = GOOD.replace(" [m3_a]", "").replace(" [m3_b]", "")
    assert _reasons(bare) == ["no_citation"]
    assert _reasons(bare, {**ROW, "covered": False}) == []


def test_length_and_cutoff():
    assert _reasons(GOOD, count=lambda text: 350) == []
    assert _reasons(GOOD, count=lambda text: 351) == ["too_long"]
    assert _reasons(GOOD, finish="length") == ["cut_off"]


def test_teacher_examples_pass_the_checks():
    ns = pure_namespace("setup", "rules", "inputs", "checks")
    assert len(ns["TEACHER_EXAMPLES"]) == 3
    for (user, report), covered in zip(ns["TEACHER_EXAMPLES"], (True, False, True), strict=True):
        note, evidence = split_input({"input": user})
        row = {"covered": covered, "severity": ns["note_severity"](note), "input": user,
               "evidence_ids": re.findall(r"(?m)^- (\w+):", evidence)}
        assert ns["check_report"](report, row, WORDS) == []
    # the third shows a covered product whose documents do not explain this defect: no cause is built from other parts
    covered_unknown = ns["TEACHER_EXAMPLES"][2][1]
    assert "**Probable cause:** Cannot be determined from this evidence." in covered_unknown
    assert "Not identified" not in covered_unknown and re.search(r"\[ex_\w+\]", covered_unknown)


def test_call_teacher_parses_response():
    ns, seen = pure_namespace("teacher"), {}

    def opener(request, timeout):
        seen.update(url=request.full_url, body=json.loads(request.data))
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "R"}, "finish_reason": "stop"}],
                                      "usage": {"prompt_tokens": 9, "completion_tokens": 3}}).encode())

    record = ns["call_teacher"]("http://127.0.0.1:8081", [{"role": "user", "content": "x"}], opener=opener)
    assert record == {"text": "R", "finish_reason": "stop", "prompt_tokens": 9, "completion_tokens": 3}
    assert seen["url"] == "http://127.0.0.1:8081/v1/chat/completions"
    assert seen["body"] == {"messages": [{"role": "user", "content": "x"}], "temperature": 0.15, "seed": 42,
                            "max_tokens": 700}


def _m3_data():
    spec = importlib.util.spec_from_file_location("m3_data", ROOT / "scripts/m3_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_generate_resumes(tmp_path):
    out, calls = tmp_path / "work/raw.jsonl", []
    out.parent.mkdir()
    # two finished records, then a line cut off by an interruption
    out.write_text('{"id": "a", "text": "A"}\n{"id": "b", "text": "B"}\n{"id": "c", "te')

    def call(row):
        calls.append(row["id"])
        return {"text": row["id"].upper()}

    records = _m3_data().generate_reports([{"id": "a"}, {"id": "b"}, {"id": "c"}], out, call)
    assert calls == ["c"]
    assert records == [{"id": "a", "text": "A"}, {"id": "b", "text": "B"}, {"id": "c", "text": "C"}]
    assert [json.loads(line)["id"] for line in out.read_text().splitlines()] == ["a", "b", "c"]



def test_probe_rows_name_the_near_miss_model():
    ns = pure_namespace("setup", "rules", "inputs")
    spec = {"source": "spec_kettle", "text": "KT-2000 electric kettle. Lid assembly part PP-114.", "kind": "spec"}
    review = {"source": "review_1", "text": "My kettle lid broke.", "kind": "review"}
    rows = _m3_data().probe_rows(ns, [{"id": "probe-01", "note": "KT-2100 kettle. worn_hinge_pin: worn; moderate.",
                                       "near_miss": "KT-2000"}], lambda q, k: [spec, review], lambda t: len(t.split()))
    (row,) = rows
    assert (row["id"], row["named_model"], row["documented_model"]) == ("probe-01", "KT-2100", "KT-2000")
    assert row["evidence_ids"] == ["spec_kettle", "review_1"] and row["near_miss_in_evidence"] is True
    assert risklens_support.make_input(*risklens_support.split_input(row)) == row["input"]
    assert set(row) == {"id", "named_model", "documented_model", "note", "input", "evidence_ids", "n_trimmed",
                        "near_miss_in_evidence"}

# ---- Task 5: cleaning, split and card ----------------------------------------------
import numpy as np

CLEANING = ("setup", "rules", "inputs", "checks", "cleaning")
CARD_KEYS = {"teacher_model", "teacher_revision_and_settings", "embedding_model_revision_and_method",
             "frozen_split_record", "generation_strategy", "n_raw", "dedup_threshold", "n_after_dedup",
             "n_dropped_decontamination", "max_train_test_similarity", "n_train", "n_test"}


def _tilt(cosine):
    """A unit vector with exactly this cosine to (1, 0)."""
    return [cosine, (1 - cosine ** 2) ** 0.5]


def test_load_frozen_checks_the_hash(tmp_path):
    load = pure_namespace("setup")["load_frozen"]
    path = tmp_path / "x.json"
    risklens_support.freeze_record(path, {"a": 1})
    assert load(path) == {"a": 1}
    path.write_text(path.read_text().replace('"a": 1', '"a": 2'))
    with pytest.raises(ValueError):
        load(path)


def test_dedup_keeps_first_and_uses_strict_limit():
    dedup = pure_namespace(*CLEANING)["dedup_within"]
    rows = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
    kept, dropped = dedup(rows, np.array([[1.0, 0.0], _tilt(0.90), _tilt(0.91)]))
    assert [r["id"] for r in kept] == ["a", "b"]  # exactly 0.90 stays
    assert dropped[0]["id"] == "c" and dropped[0]["nearest_id"] in ("a", "b") and dropped[0]["cosine"] > 0.90
    kept, dropped = dedup([{"id": "a"}, {"id": "c"}], np.array([[1.0, 0.0], _tilt(0.91)]))
    assert dropped == [{"id": "c", "nearest_id": "a", "cosine": pytest.approx(0.91)}]


def test_decontaminate_counts_test_and_validation_separately():
    ns = pure_namespace(*CLEANING)
    train = [{"id": "t1"}, {"id": "t2"}, {"id": "t3"}, {"id": "t4"}]
    test, val = [{"id": "x"}], [{"id": "v"}]
    train_vecs = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0.70710678, 0.70710678, 0]], dtype=float)
    test_vecs, val_vecs = np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]])
    before = copy.deepcopy((train, test, val))
    kept, dropped = ns["decontaminate"](train, train_vecs, test, test_vecs, val, val_vecs)
    assert [r["id"] for r in kept] == ["t3", "t4"] and (train, test, val) == before
    assert [(d["id"], d["nearest_id"], d["against"]) for d in dropped] == [("t1", "x", "test"), ("t2", "v", "validation")]
    # a row too close to both counts once, as a test drop
    kept, dropped = ns["decontaminate"]([{"id": "t"}], np.array([[1.0, 0, 0]]), test, test_vecs, val, test_vecs)
    assert kept == [] and [d["against"] for d in dropped] == ["test"]
    assert ns["max_cosine"](train_vecs[2:], test_vecs) == pytest.approx(0.70710678)


def _clean_case():
    """Ten rows with exactly one removal at each step: checks, review, dedup, test screen, validation screen."""
    rows, records = [], []
    for i, split in enumerate(["train"] * 7 + ["validation"] + ["test"] * 2):
        note = f"Cooker. part_{'abcdefghij'[i]}: Seen here; moderate."
        rows.append({**ROW, "id": f"r{i}", "split": split, "note": note, "covered": i != 6,
                     "case": "uncovered" if i == 6 else "supported", "input": make_input(note, EVIDENCE)})
        records.append({"id": f"r{i}", "text": GOOD, "finish_reason": "stop"})
    records[0]["text"] = "Here you go:\n" + GOOD
    review = [{"id": f"r{i}", "decision": "reject" if i == 1 else "approve", "reason": "x"} for i in range(1, 10)]

    def encode(texts):
        out = np.zeros((len(texts), 10))
        for n, text in enumerate(texts):
            i = "abcdefghij".index(text.split("part_")[1][0])
            full_input = text.startswith("Defect note")
            same = {3: 2} if not full_input else {4: 8, 5: 7}  # r3 repeats r2; r4 is close to test r8, r5 to validation r7
            out[n, same.get(i, i)] = 1.0
        return out

    return rows, records, review, encode


def _clean(**changes):
    rows, records, review, encode = _clean_case()
    args = {"min_test": 2, "min_train": 2, "uncovered": (0.4, 0.6), **changes}
    review = args.pop("review", review)
    return pure_namespace(*CLEANING)["clean_dataset"](rows, args.pop("records", records), review, encode, WORDS, **args)


def test_clean_dataset_order_and_counts():
    result = _clean()
    assert {k: [r["id"] for r in v] for k, v in result["split"].items()} == {
        "train": ["r2", "r6"], "validation": ["r7"], "test": ["r8", "r9"]}
    assert result["removed"]["automatic"] == [{"id": "r0", "reasons": ["preamble"]}]
    assert result["removed"]["review"] == [{"id": "r1", "reason": "x"}]
    assert [d["id"] for d in result["removed"]["dedup"]] == ["r3"]
    assert [(d["id"], d["against"]) for d in result["removed"]["decontamination"]] == [("r4", "test"), ("r5", "validation")]
    assert result["counts"] == {"n_raw": 10, "n_failed_checks": 1, "n_rejected_in_review": 1, "n_duplicates": 1,
                                "n_after_dedup": 7, "n_dropped_decontamination": 1, "n_dropped_near_validation": 1,
                                "n_train": 2, "n_validation": 1, "n_test": 2}
    assert result["max_train_test"] == 0.0 and result["max_train_validation"] == 0.0
    assert result["split"]["test"][0]["output"] == GOOD


def test_reconcile_catches_missing_row():
    ns, counts = pure_namespace(*CLEANING), _clean()["counts"]
    ns["reconcile"](counts)
    for key in ("n_after_dedup", "n_train", "n_failed_checks"):
        with pytest.raises(ValueError):
            ns["reconcile"]({**counts, key: counts[key] - 1})


@pytest.mark.parametrize("change, word", [({"min_test": 3}, "test"), ({"min_train": 3}, "training"),
                                          ({"uncovered": (0.15, 0.25)}, "uncovered")])
def test_clean_dataset_stops_when_sizes_are_wrong(change, word):
    with pytest.raises(ValueError, match=word):
        _clean(**change)


def test_review_must_cover_every_candidate():
    _, records, review, _ = _clean_case()
    with pytest.raises(ValueError, match="r9"):
        _clean(review=review[:-1])
    with pytest.raises(ValueError, match="decision"):
        _clean(review=[{**review[0], "decision": "maybe"}, *review[1:]])
    with pytest.raises(ValueError, match="r9"):
        _clean(records=records[:-1])


PROVENANCE = {"teacher_model": "Teacher", "teacher_settings": "rev 1, temperature 0.15", "prompt_version": "m3_p1",
              "embedder": "bge @ rev", "n_products": 39, "n_trimmed": 12, "n_designed": 6, "n_uncovered_notes": 2,
              "n_no_severity": 3, "n_human_checked": 5, "n_human_overrides": 1}


def test_card_has_exact_given_keys_and_no_none():
    card = pure_namespace(*CLEANING)["build_card"](_clean(), PROVENANCE)
    assert set(card) == CARD_KEYS and all(v is not None for v in card.values())
    assert card["n_raw"] == 10 and card["n_after_dedup"] == 7 and card["n_dropped_decontamination"] == 1
    assert card["dedup_threshold"] == 0.90 and card["max_train_test_similarity"] == 0.0
    assert "Claude" in card["generation_strategy"] and "1 validation" in card["frozen_split_record"]
    json.dumps(card, allow_nan=False)



def test_card_states_measured_fractions_and_the_added_notes():
    build_card = pure_namespace(*CLEANING)["build_card"]
    text = build_card(_clean(), PROVENANCE)["generation_strategy"]
    assert "2 of the 10 notes are for products no document covers" in text and "3 omit the severity word" in text
    assert "1 note in 5" not in text
    assert "The plan was 6 notes; 4 more training notes were added" in text
    assert "Brandon checked 5 of Claude's calls and changed 1" in text
    plain = build_card(_clean(), {**PROVENANCE, "n_designed": 10})["generation_strategy"]
    assert "were added" not in plain


def test_split_rows_work_with_given_helpers():
    for rows in _clean()["split"].values():
        for r in rows:
            assert split_input(r) == (r["note"], r["evidence"]) and format_ok(r["output"])


def test_review_flags():
    flags = _m3_data().review_flags
    own = {"cooker": {"m3_a", "m3_b"}}
    row = {**ROW, "product": "cooker", "case": "supported", "key_docs": ["m3_b"]}
    assert flags(GOOD, row, own) == []
    assert flags(GOOD.replace("[m3_b]", "[review_001]"), row, own) == [
        "cites review_001, which is not about this product", "does not cite the key document m3_b"]
    unknown = GOOD.replace("The load probably went over 15 kg [m3_a].", "Cannot be determined from this evidence.")
    assert flags(unknown, row, own) == ["says the cause cannot be determined, but the evidence supports one"]
    assert flags(GOOD, {**row, "case": "not_established", "key_docs": []}, own) == [
        "names a cause, but none was planted in the evidence"]
    assert flags(GOOD, {**row, "product": "mug", "case": "uncovered", "covered": False, "key_docs": []}, own) == [
        "cites m3_a, which is not about this product", "cites m3_b, which is not about this product",
        "names a cause, but none was planted in the evidence"]


# ---- Task 7: training configuration, adapter loading and evaluation logic ------
import re as _re


def _stage3_code_cells():
    lo = next(i for i, c in enumerate(nb.cells) if "# STAGE 3 ·" in c.source)
    hi = next(i for i, c in enumerate(nb.cells) if "**Module 3 checkpoint:**" in c.source)
    return [c for c in nb.cells[lo:hi] if c.cell_type == "code"]


def _train():
    return pure_namespace("setup", "rules", "training")


def _evaluate():
    return pure_namespace("setup", "rules", "checks", "evaluation")


def test_ablation_changes_only_learning_rate():
    ns = _train()
    a, b = ns["run_config"]("A", 2e-4), ns["run_config"]("B", 1e-4)
    assert ns["config_diff"](a, b) == {"learning_rate"}
    assert ns["config_diff"](a, ns["run_config"]("A2", 2e-4, epochs=5)) == {"epochs"}
    assert ns["config_diff"](a, ns["run_config"]("A", 2e-4, data_sha256="x")) == {"data_sha256"}


def test_run_config_holds_the_spec_settings():
    c = _train()["run_config"]("A", 2e-4, data_sha256="abc")
    assert (c["base_id"], c["base_revision"]) == ("Qwen/Qwen2.5-1.5B-Instruct", "989aa7980e4cf806f80c7fef2b1adb7bc71aa306")
    assert (c["lora_r"], c["lora_alpha"], c["lora_dropout"]) == (16, 32, 0.05)
    assert sorted(c["target_modules"]) == sorted(["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    assert (c["epochs"], c["learning_rate"], c["lr_scheduler"]) == (3, 2e-4, "cosine")
    assert (c["batch_size"], c["grad_accum"], c["seed"], c["optim"]) == (2, 4, 42, "paged_adamw_8bit")
    assert (c["max_length"], c["completion_only_loss"], c["quantization"], c["double_quant"]) == (1536, True, "nf4", True)
    assert c["data_sha256"] == "abc" and c["checkpoint"] == "final"


def test_precision_is_fp16_only():
    c = _train()["run_config"]("A", 2e-4)
    assert (c["fp16"], c["bf16"], c["compute_dtype"]) == (True, False, "float16")
    assert not [c.source.split("\n", 1)[0] for c in _stage3_code_cells() if "BF16_OK" in c.source]


def test_needs_more_epochs():
    f = _train()["needs_more_epochs"]
    assert f(0.79, [1.0, 1.0, 1.0]) is True
    assert f(0.80, [1.0, 0.8, 0.77]) is False
    assert f(0.95, [1.0, 0.9, 0.80]) is True
    assert f(0.95, [1.0]) is False


def test_resolve_adapter_never_trains(tmp_path):
    f = _train()["resolve_adapter"]
    empty = tmp_path / "missing"
    with pytest.raises(FileNotFoundError):
        f(str(empty), None, None, "analyst-lora-adapter")
    with pytest.raises(ValueError):
        f(str(empty), "someone/repo", None, "analyst-lora-adapter")
    local = tmp_path / "analyst-lora-adapter"
    local.mkdir()
    (local / "adapter_config.json").write_text("{}")
    assert f(str(local), None, None, "analyst-lora-adapter") == {"source": "local", "path": str(local)}
    assert f(str(empty), "someone/repo", "abc123", "analyst-lora-adapter") == {
        "source": "hub", "repo": "someone/repo", "revision": "abc123", "subfolder": "analyst-lora-adapter"}


def test_sft_rows_use_the_serving_prompt():
    ns = _train()
    rows = [{"input": "Defect note...", "output": "## ROOT CAUSE ANALYSIS\n...", "id": "x"}]
    [r] = ns["sft_rows"](rows)
    assert r == {"prompt": ns["analyst_messages"]("Defect note..."),
                 "completion": [{"role": "assistant", "content": "## ROOT CAUSE ANALYSIS\n..."}]}


def test_ab_assignment_balanced_and_repeatable():
    f = _evaluate()["assign_ab"]
    ids = [f"T{i:02d}" for i in range(35)]
    m = f(ids)
    assert set(m) == set(ids) and sorted([list(m.values()).count("A"), list(m.values()).count("B")]) == [17, 18]
    assert f(ids) == m and f(ids, seed=7) != m
    assert [m[i] for i in ids] not in (["A", "B"] * 18)[:35] and [m[i] for i in ids] != (["B", "A"] * 18)[:35]


ARM_WORDS = _re.compile(r"\b(tuned|fine-tuned|base|baseline|adapter|lora|analyst-lora-adapter|qwen|teacher|mistral)\b", _re.I)


def _prompt_text(request):
    return "\n".join(m["content"] for m in request["messages"])


def test_pair_prompt_is_blind():
    ns = _evaluate()
    req = ns["pair_request"]("THE INPUT", "REPORT ONE", "REPORT TWO")
    text = _prompt_text(req)
    assert "THE INPUT" in text and "REPORT ONE" in text and "REPORT TWO" in text
    assert not ARM_WORDS.search(text) and "reference" not in text.lower()
    assert "layout" in text.lower()
    assert req["model"] == "claude-sonnet-5-5" and req["output_config"]["effort"] == "medium"
    assert req["fallbacks"] == "default"


def test_content_prompt_hides_arm():
    ns = _evaluate()
    req = ns["content_request"]("THE INPUT", "THE REFERENCE", "THE REPORT")
    text = _prompt_text(req)
    assert all(s in text for s in ("THE INPUT", "THE REFERENCE", "THE REPORT"))
    assert not ARM_WORDS.search(text) and "layout" in text.lower()
    assert "Every claim supported" in text and "Mostly wrong, invented or empty" in text
    schema = req["output_config"]["format"]["schema"]
    assert schema["properties"]["score"] == {"type": "integer", "enum": [1, 2, 3, 4, 5]}


def test_parse_rejects_bad_output():
    ns = _evaluate()
    pc, pp = ns["parse_content"], ns["parse_pair"]
    good = {"score": 4, "unsupported_claims": [], "reason": "ok"}
    assert pc(json.dumps(good)) == good
    for bad in ["not json", None, json.dumps({**good, "score": 0}), json.dumps({**good, "score": 6}),
                json.dumps({**good, "score": True}), json.dumps({**good, "extra": 1}),
                json.dumps({**good, "unsupported_claims": "x"}), json.dumps([good])]:
        assert pc(bad) is None, bad
    assert pp(json.dumps({"verdict": "TIE", "reason": "same"})) == {"verdict": "TIE", "reason": "same"}
    for bad in ["{", json.dumps({"verdict": "C", "reason": "x"}), json.dumps({"verdict": "A", "reason": "x", "x": 1}),
                json.dumps({"verdict": "A"})]:
        assert pp(bad) is None, bad


def _rec(id_, status, judgment=None):
    return {"id": id_, "status": status, "judgment": judgment}


def test_pair_scoring():
    f = _evaluate()["score_pairs"]
    mapping = {"r1": "A", "r2": "B", "r3": "A", "r4": "B", "r5": "A"}
    records = [_rec("r1", "judged", {"verdict": "A"}),   # tuned was A: win
               _rec("r2", "judged", {"verdict": "B"}),   # tuned was B: win
               _rec("r3", "judged", {"verdict": "B"}),   # tuned was A: loss
               _rec("r4", "judged", {"verdict": "TIE"}),
               _rec("r5", "invalid")]
    assert f(records, mapping) == {"wins": 2, "losses": 1, "ties": 1, "invalid_judgments": 1, "valid": 4,
                                   "win_rate": "2/4"}
    with pytest.raises(ValueError):
        f(records + [_rec("r6", "error")], {**mapping, "r6": "A"})


def test_content_uses_rows_valid_in_both():
    f = _evaluate()["score_content"]
    tuned = [_rec("a", "judged", {"score": 5}), _rec("b", "judged", {"score": 3}), _rec("c", "invalid")]
    base = [_rec("a", "judged", {"score": 2}), _rec("b", "invalid"), _rec("c", "judged", {"score": 1})]
    assert f(tuned, base) == {"mean_arm": 5.0, "mean_base": 2.0, "n_valid_both": 1}


def test_judge_resume_skips_finished():
    f = _evaluate()["pending"]
    jobs = [{"key": k} for k in ("j1", "j2", "j3", "j4")]
    saved = [{"key": "j1", "status": "judged"}, {"key": "j2", "status": "invalid"}, {"key": "j3", "status": "error"}]
    assert [j["key"] for j in f(jobs, saved)] == ["j3", "j4"]
    assert [j["key"] for j in f(jobs, saved + [{"key": "j3", "status": "judged"}])] == ["j4"]


def test_week3_results_exact_keys_and_no_none():
    ns = _evaluate()
    content = {"mean_arm": 4.1, "mean_base": 3.2, "n_valid_both": 30}
    pairs = {"wins": 20, "losses": 10, "ties": 3, "invalid_judgments": 0, "valid": 33, "win_rate": "20/33"}
    out = ns["week3_results"](content, pairs, "claude-sonnet-5-5", "protocol text")
    given = {"rubric_score_tuned", "rubric_score_base", "win_rate", "wins", "losses", "ties", "invalid_judgments",
             "denominator_and_order_protocol", "judge_model"}
    assert set(out) == given and None not in out.values()
    assert out["invalid_judgments"] == 0 and out["win_rate"] == "20/33" and out["rubric_score_tuned"] == 4.1


def test_arm_report_counts():
    ns = _evaluate()
    row = {"input": "Defect note: kettle, severe. Retrieved evidence:\n- [spec_kettle] KT-2000, part CP-4.",
           "evidence_ids": ["spec_kettle"], "covered": True, "severity": "severe"}
    uncovered = {**row, "covered": False, "severity": None, "evidence_ids": []}
    head = "## ROOT CAUSE ANALYSIS\n**Product:** Kettle\n**Defect:** Leak\n**Severity:** {sev}\n**Evidence:** {ev}\n"
    good = head.format(sev="HIGH", ev="CP-4 [spec_kettle]") + "**Probable cause:** Seal.\n**Recommended action:** Stop."
    bad = head.format(sev="LOW", ev="CP-9 [spec_other]") + "**Probable cause:** Seal.\n**Recommended action:** Stop."
    unknown = head.format(sev="LOW", ev="None.") + "**Probable cause:** Cannot be determined from this evidence.\n**Recommended action:** Check."
    r = ns["arm_report"]([good, bad, unknown, "no headings"], [row, row, uncovered, row], lambda t: len(t.split()))
    assert r["n"] == 4 and r["format_rate"] == 0.75
    assert (r["invented_citations"], r["unsupported_numbers"], r["severity_mismatches"]) == (1, 1, 1)
    assert r["cause_not_determined_uncovered"] == 1.0 and r["cause_not_determined_covered"] == 0.0


# ---- Task 8: Colab cells --------------------------------------------------------
import ast
import types

STAGE3_LAYOUT = [
    "# M3-PURE: setup", "# Stage 3 · GPU memory",
    "# D3.2 + D3.3 · The dataset card", "# D3.1 + D3.2 · What the local run produced",
    "# M3-PURE: training", "# D3.4 · Train function", "# D3.4 · Smoke run", "# D3.4 · Train or load",
    "# D3.4 · Validation and reload", "# D3.4 · Publish",
    "# M3-PURE: evaluation", "# M3-PURE: judging", "# D3.5 · Judge trial", "# D3.5 · Lock the run 2 configuration",
    "# D3.5 · Load both adapters", "# D3.5 · Generate once", "# D3.5 · Judge once",
    "#### D3.7 · Prediction", "# D3.7 · Run B", "# D3.7 · Results",
    "# D3.5 · Fill WEEK3_RESULTS", "# D3.6 · Preserve all judge identities", "# D3.5 · Compare and probes",
]


def _index(prefix):
    hits = [i for i, c in enumerate(nb.cells) if c.source.startswith(prefix)]
    assert len(hits) == 1, (prefix, len(hits))
    return hits[0]


def _cell(prefix):
    return nb.cells[_index(prefix)]


def _func_name(node):
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None


def _unguarded(source, call_name, condition):
    """Line numbers of calls to call_name that are not inside the body of `if <condition>:`."""
    loose = []

    def visit(node, guarded):
        if isinstance(node, ast.If):
            inside = guarded or ast.unparse(node.test) == condition
            for child in node.body:
                visit(child, inside)
            for child in node.orelse:
                visit(child, guarded)
            visit(node.test, guarded)
            return
        if isinstance(node, ast.Call) and _func_name(node.func) == call_name and not guarded:
            loose.append(node.lineno)
        for child in ast.iter_child_nodes(node):
            visit(child, guarded)

    visit(ast.parse(source), False)
    return loose


def test_stage3_cell_order():
    positions = [_index(p) for p in STAGE3_LAYOUT]
    assert positions == sorted(positions)
    assert _index("### ✏️ D3.7") < _index("#### D3.7 · Prediction") < _index("### 📊 Evaluation · Stage 3")
    assert _index("### 📊 Evaluation · Stage 3") < _index("# D3.5 · Fill WEEK3_RESULTS")
    assert not [c for c in _stage3_code_cells() if "your work goes here" in c.source]


def test_float32_cast_follows_trainer_creation():
    src = _cell("# D3.4 · Train function").source
    assert src.index("SFTTrainer(") < src.index("torch.float32") < src.index(".train(")
    assert [c.source.split("\n", 1)[0] for c in _stage3_code_cells() if ".train(" in c.source] == \
        ["# D3.4 · Train function. load_base() and train_run()."]


def test_sft_settings_are_explicit():
    src = _cell("# D3.4 · Train function").source
    for setting in ('completion_only_loss=config["completion_only_loss"]', 'save_strategy="no"',
                    '"epoch"', 'fp16=config["fp16"]', 'bf16=config["bf16"]', "prepare_model_for_kbit_training(",
                    'bnb_4bit_quant_type="nf4"', "bnb_4bit_use_double_quant=True", "peft_config=lora"):
        assert setting in src, setting


def test_training_only_behind_switch():
    calls = 0
    for c in _stage3_code_cells():
        assert not _unguarded(c.source, "train_run", "TRAIN_MODE == 'train'"), c.source.split("\n", 1)[0]
        calls += sum(isinstance(n, ast.Call) and _func_name(n.func) == "train_run" for n in ast.walk(ast.parse(c.source)))
    assert calls == 3   # smoke run, run A, run B


def test_publish_is_off_by_default():
    src = _cell("# D3.4 · Publish").source
    assert _re.search(r"(?m)^PUBLISH_ADAPTERS = False\b", src)
    assert sum("PUBLISH_ADAPTERS =" in c.source for c in _stage3_code_cells()) == 1
    for name in ("create_repo", "create_commit", "upload_folder", "upload_file"):
        assert not _unguarded(src, name, "PUBLISH_ADAPTERS"), name
    assert "create_commit(" in src and "private=False" in src


def test_base_arm_uses_disable_adapter():
    defs = [c for c in _stage3_code_cells() if "def base_reports(" in c.source]
    assert len(defs) == 1
    fn = next(n for n in ast.walk(ast.parse(defs[0].source)) if isinstance(n, ast.FunctionDef) and n.name == "base_reports")
    blocks = [n for n in ast.walk(fn) if isinstance(n, ast.With)
              and any(ast.unparse(i.context_expr).endswith(".disable_adapter()") for i in n.items)]
    assert len(blocks) == 1
    body = ast.unparse(blocks[0])
    assert body.index("assert adapters_inactive(") < body.index("generate_report(")
    for prefix in ("# D3.5 · Generate once", "# D3.5 · Judge trial"):
        assert "base_reports(" in _cell(prefix).source
    assert sum("disable_adapter()" in c.source for c in _stage3_code_cells()) == 1


def test_no_secret_is_printed_or_saved():
    seen = 0
    for c in _stage3_code_cells():
        tree = ast.parse(c.source)
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "userdata.get":
                seen += 1
                keyword = parents[node]
                assert isinstance(keyword, ast.keyword) and keyword.arg in ("api_key", "token"), c.source[:60]
                assert _func_name(parents[keyword].func) in ("Anthropic", "HfApi"), c.source[:60]
    assert seen == 3   # judge trial, judge, publish


def test_prediction_comes_before_results():
    text = _cell("#### D3.7 · Prediction").source
    for phrase in ("1e-4", "slightly lower on content", "KT-2100", "KT-2000", "before any training"):
        assert phrase in text, phrase
    assert _index("#### D3.7 · Prediction") < _index("# D3.7 · Run B") < _index("# D3.7 · Results")


def test_run_b_differs_only_in_learning_rate():
    src = _cell("# D3.7 · Run B").source
    assert src.count('== {"learning_rate"}') == 2   # before training, and between the saved manifests
    assert "load_base(" not in src                  # train_run loads its own fresh base


def test_run2_files_written_only_while_training(tmp_path, monkeypatch):
    src = _cell("# D3.4 · Train function").source
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "run2_guard")
    ns = pure_namespace("setup")
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "<run2_guard>", "exec"), ns)
    monkeypatch.chdir(tmp_path)
    ns["TRAIN_MODE"] = "train"
    assert ns["run2_guard"]("new.json") is True
    ns["TRAIN_MODE"] = "load"
    with pytest.raises(FileNotFoundError):
        ns["run2_guard"]("new.json")
    (tmp_path / "old.json").write_text("{}")
    assert ns["run2_guard"]("old.json") is False


# ---- the judge runner, with a fake client ----------------------------------------

def _judging():
    return pure_namespace("setup", "rules", "checks", "evaluation", "judging")


class _FakeClient:
    """Answers like the Anthropic SDK; fails on the keys it is told to."""

    def __init__(self, fail=(), text='{"verdict": "A", "reason": "r"}'):
        self.sent, self.fail, self.text = [], set(fail), text
        self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=self._create))

    def _create(self, **request):
        key = request["metadata_key"]
        self.sent.append(key)
        if key in self.fail:
            raise RuntimeError("overloaded")
        block = types.SimpleNamespace(type="text", text=self.text)
        return types.SimpleNamespace(model="claude-sonnet-5-5", stop_reason="end_turn", _request_id="req",
                                     content=[block])


def _pair_jobs(n):
    return [{"key": f"pair:run_a:{i}", "kind": "pair", "arm": "run_a", "id": i,
             "request": {"metadata_key": f"pair:run_a:{i}"}} for i in range(n)]


def test_run_judge_saves_every_result_and_resumes(tmp_path):
    ns, partial = _judging(), tmp_path / "j.partial.jsonl"
    jobs = _pair_jobs(3)
    first = _FakeClient(fail={"pair:run_a:1"})
    assert ns["run_judge"](jobs, partial, first, workers=1) == 1
    assert len(partial.read_text().splitlines()) == 3        # the error is recorded too
    second = _FakeClient()
    assert ns["run_judge"](jobs, partial, second, workers=1) == 0
    assert second.sent == ["pair:run_a:1"]                    # a finished judgment is never sent again
    records = ns["final_records"](partial, jobs)
    assert [r["status"] for r in records] == ["judged"] * 3
    assert all("request" not in r for r in records)


def test_run_judge_stops_when_the_api_never_worked(tmp_path):
    ns, partial = _judging(), tmp_path / "j.partial.jsonl"
    with pytest.raises(RuntimeError):
        ns["run_judge"](_pair_jobs(2), partial, _FakeClient(fail={"pair:run_a:0", "pair:run_a:1"}), workers=1)
    assert not partial.exists() or partial.read_text() == ""


def test_run_judge_marks_unparseable_output_invalid(tmp_path):
    ns, partial = _judging(), tmp_path / "j.partial.jsonl"
    ns["run_judge"](_pair_jobs(1), partial, _FakeClient(text="not json"), workers=1)
    assert ns["final_records"](partial, _pair_jobs(1))[0]["status"] == "invalid"


def test_final_records_refuses_pending(tmp_path):
    ns, partial = _judging(), tmp_path / "j.partial.jsonl"
    with pytest.raises(ValueError):
        ns["final_records"](partial, _pair_jobs(1))


def test_judge_jobs_cover_every_arm_and_hide_names():
    ns = _judging()
    rows = [{"id": f"r{i}", "input": f"in {i}", "reference": "REFTEXT", "base": f"BASE{i}", "run_a": f"TUNED{i}",
             "run_b": f"ABL{i}"} for i in range(4)]
    mapping = ns["assign_ab"]([r["id"] for r in rows])
    jobs = ns["judge_jobs"](rows, mapping, ("base", "run_a", "run_b"), ("run_a", "run_b"))
    assert len(jobs) == 4 * 5 and len({j["key"] for j in jobs}) == 20
    for j in jobs:
        prompt = j["request"]["messages"][0]["content"]
        row = next(r for r in rows if r["id"] == j["id"])
        if j["kind"] == "pair":
            tuned, base = prompt.index(row[j["arm"]]), prompt.index(row["base"])
            assert (tuned < base) == (mapping[j["id"]] == "A")
            assert "Reference" not in prompt and "REFTEXT" not in prompt
        else:
            assert row[j["arm"]] in prompt and "Reference report:\nREFTEXT" in prompt


def test_judge_summary_scores_each_run_against_the_base():
    ns = _judging()
    mapping = {"r0": "A", "r1": "B"}

    def rec(kind, arm, id_, judgment):
        return {"key": f"{kind}:{arm}:{id_}", "kind": kind, "arm": arm, "id": id_, "status": "judged",
                "judgment": judgment, "served_model": "claude-sonnet-5-5"}
    records = [rec("content", arm, i, {"score": s, "unsupported_claims": [], "reason": "r"})
               for arm, s in (("base", 2), ("run_a", 4), ("run_b", 3)) for i in ("r0", "r1")]
    records += [rec("pair", "run_a", "r0", {"verdict": "A", "reason": "r"}),
                rec("pair", "run_a", "r1", {"verdict": "TIE", "reason": "r"}),
                rec("pair", "run_b", "r0", {"verdict": "B", "reason": "r"}),
                rec("pair", "run_b", "r1", {"verdict": "B", "reason": "r"})]
    s = ns["judge_summary"](records, mapping)
    assert s["content"]["run_a"] == {"mean_arm": 4.0, "mean_base": 2.0, "n_valid_both": 2}
    assert s["content"]["run_b"]["mean_arm"] == 3.0
    assert s["pairs"]["run_a"]["win_rate"] == "1/2" and s["pairs"]["run_a"]["ties"] == 1
    assert s["pairs"]["run_b"]["win_rate"] == "1/2" and s["pairs"]["run_b"]["losses"] == 1
    assert s["served_by"] == {"claude-sonnet-5-5": 10}


def test_judge_prompt_templates_are_hashable():
    ns = _judging()
    templates = ns["judge_prompt_templates"]()
    assert len(templates) == 2 and ns["stable_hash"](templates) == ns["stable_hash"](ns["judge_prompt_templates"]())


# ---- Task 6: the real frozen files (spec §3, D3.2-D3.3)

def _frozen(name):
    record = json.loads((ROOT / "evidence" / name).read_text(encoding="utf-8"))
    assert risklens_support.stable_hash(record["payload"]) == record["sha256"], name
    return record["payload"]


def test_frozen_split_has_enough_test_rows_held_out_by_product():
    split = _frozen("analyst_data_split_v1.json")
    assert len(split["test"]) >= 25 and len(split["train"]) >= 100
    products = {name: {r["product"] for r in rows} for name, rows in split.items()}
    assert not (products["train"] & products["test"]) and not (products["train"] & products["validation"])
    assert not (products["validation"] & products["test"])
    share = sum(not r["covered"] for r in split["train"]) / len(split["train"])
    assert 0.15 <= share <= 0.25


def test_no_module3_document_reaches_two_splits():
    split = _frozen("analyst_data_split_v1.json")
    docs = {d["source"]: d["split"] for d in _data("m3_product_docs.json")}
    for name, rows in split.items():
        used = {s for r in rows for s in r["evidence_ids"] if s in docs}
        assert all(docs[s] == name for s in used), name


def test_frozen_card_matches_the_split_and_the_screen():
    card, split = _frozen("m3_dataset_card_v1.json"), _frozen("analyst_data_split_v1.json")
    assert set(card) == CARD_KEYS and card["max_train_test_similarity"] <= 0.90
    assert (card["n_train"], card["n_test"]) == (len(split["train"]), len(split["test"]))
    assert risklens_support.stable_hash(split) in card["frozen_split_record"]


def test_every_frozen_row_was_approved_with_brandon_winning():
    split, review = _frozen("analyst_data_split_v1.json"), _data("m3_review.json")
    final = {d["id"]: d["decision"] for d in [*review["claude"], *review["brandon"]]}
    assert all(final[r["id"]] == "approve" for rows in split.values() for r in rows)
    assert review["brandon"], "the spec promises a human check"


# ---- Task 9: run 2 (training) records, the locked config and the published adapters -------------------------
HUB_REPO_PUBLISHED = "darwinz/risklens-analyst-qwen2.5-1.5b-lora"
HUB_REVISION_PUBLISHED = "1314c1000791fcd99f4237c019d18a335fe6d394"


def _evidence(name):
    with open(ROOT / "evidence" / name, encoding="utf-8") as f:
        return json.load(f)


def _run_records():
    a = _evidence("m3_train_analyst-lora-adapter_3ep.json")["manifest"]
    b = _evidence("m3_train_analyst-lora-adapter-lr1e-4_3ep.json")["manifest"]
    return a, b


def test_setup_loads_the_published_commit_and_never_trains_by_default():
    src = _cell("# M3-PURE: setup").source
    assert f'HUB_REPO = "{HUB_REPO_PUBLISHED}"' in src
    assert f'HUB_REVISION = "{HUB_REVISION_PUBLISHED}"' in src
    assert _re.search(r'(?m)^TRAIN_MODE = "load"$', src)
    assert _re.search(r'(?m)^PUBLISH_ADAPTERS = False\b', _cell("# D3.4 · Publish").source)


def test_locked_config_matches_both_training_records():
    cfg = _frozen("m3_config.json")
    a, b = _run_records()
    assert cfg["run_a"]["adapter_sha256"] == a["adapter_sha256"] and cfg["run_a"]["config"] == a["config"]
    assert cfg["run_b"]["adapter_sha256"] == b["adapter_sha256"] and cfg["run_b"]["config"] == b["config"]
    assert {k for k in a["config"] if a["config"][k] != b["config"][k]} == {"learning_rate", "name", "output_dir"}
    val = _evidence("m3_validation_run_a_3ep.json")
    assert cfg["validation"] == {k: val[k] for k in ("n_format_ok", "format_rate", "eval_losses", "needs_more_epochs")}
    assert cfg["validation"]["needs_more_epochs"] is False and cfg["run_a"]["config"]["epochs"] == 3
    assert (cfg["judge_model"], cfg["judge_protocol"], cfg["prompt_version"]) == ("claude-sonnet-5-5", "m3_judge_v1", "m3_p3")


def test_judge_trial_judged_validation_rows_only():
    trial = _evidence("m3_judge_trial_m3_judge_v1.json")
    val_ids = {r["id"] for r in _frozen("analyst_data_split_v1.json")["validation"]}
    assert {r["id"] for r in trial["rows"]} <= val_ids
    assert all(r["status"] == "judged" for r in trial["records"])


def test_loss_write_up_quotes_the_saved_losses():
    md = _cell("#### D3.4 · Training result and loss").source
    a, b = _run_records()
    for run in (a, b):
        for loss in run["eval_losses"]:
            assert f"{loss:.3f}" in md, loss
        assert f"{run['steps']} steps" in md
    drop_a = (a["eval_losses"][-2] - a["eval_losses"][-1]) / a["eval_losses"][-2]
    assert f"{drop_a:.1%}" in md


# ---- Task 10: run 3 (evaluation) on the frozen test rows ------------------------------------------------------
def _stage3_code_cells():
    lo, hi = _index("# M3-PURE: setup"), next(i for i, c in enumerate(nb.cells) if "**Module 3 checkpoint:**" in c.source)
    return [c for c in nb.cells[lo:hi] if c.cell_type == "code"]


def _output_text(cell):
    return "".join("".join(o.get("text", "")) or "".join(o.get("data", {}).get("text/plain", ""))
                   for o in cell.get("outputs", []))


def test_run3_generated_the_frozen_rows_with_the_locked_adapters():
    cfg, out = _frozen("m3_config.json"), _evidence("m3_eval_outputs_v1.json")
    test = _frozen("analyst_data_split_v1.json")["test"]
    assert [(r["id"], r["input"], r["reference"]) for r in out["rows"]] == [(r["id"], r["input"], r["output"]) for r in test]
    for run in ("run_a", "run_b"):
        adapter = out["adapters"][run]
        assert adapter["adapter_sha256"] == cfg[run]["adapter_sha256"]
        assert (adapter["where"]["source"], adapter["where"]["revision"]) == ("hub", HUB_REVISION_PUBLISHED)
    assert out["generation"] == cfg["generation"] and out["prompt_version"] == cfg["prompt_version"]


def test_run3_judged_every_row_once_with_the_locked_judge():
    cfg, out, judge = _frozen("m3_config.json"), _evidence("m3_eval_outputs_v1.json"), _evidence("m3_judge_v1.json")
    ids = [r["id"] for r in out["rows"]]
    keys = [r["key"] for r in judge["records"]]
    expected = {f"content:{arm}:{i}" for arm in ("base", "run_a", "run_b") for i in ids} | \
               {f"pair:{run}:{i}" for run in ("run_a", "run_b") for i in ids}
    assert len(keys) == len(set(keys)) and set(keys) == expected
    assert all(r["status"] == "judged" and r["served_model"] == cfg["judge_model"] for r in judge["records"])
    assert (judge["protocol"], judge["judge_model"]) == (cfg["judge_protocol"], cfg["judge_model"])
    assert sorted(judge["tuned_position"]) == sorted(ids)
    assert list(judge["tuned_position"].values()).count("A") == len(ids) // 2
    assert judge["summary"] == _judging()["judge_summary"](judge["records"], judge["tuned_position"])


def test_reload_check_loaded_run_a_from_the_hub_and_matched():
    check = _evidence("m3_reload_check_v1.json")
    assert check["identical"] is True and check["saved"] == check["regenerated"]
    assert (check["adapter"]["source"], check["adapter"]["revision"]) == ("hub", HUB_REVISION_PUBLISHED)
    assert check["adapter_sha256"] == _frozen("m3_config.json")["run_a"]["adapter_sha256"]


def test_judge_review_covers_the_seeded_ten_and_brandon_confirmed():
    import random
    review, judge = _frozen("m3_judge_review_v1.json"), _evidence("m3_judge_v1.json")
    content = sorted(r["key"] for r in judge["records"] if r["kind"] == "content")
    pairs = sorted(r["key"] for r in judge["records"] if r["kind"] == "pair")
    rng = random.Random(42)
    assert [i["key"] for i in review["items"]] == rng.sample(content, 5) + rng.sample(pairs, 5)
    assert "confirmed by Brandon" in review["reviewer"]
    assert review["n_agree"] + review["n_disagree"] == 10 == len(review["items"])
    assert review["n_agree"] == sum(i["agree"] for i in review["items"])


def test_given_cell_reports_match_the_judged_ones_and_probes_ran():
    probes, out = _evidence("m3_ood_probes_v1.json"), _evidence("m3_eval_outputs_v1.json")
    assert probes["regenerated"] == {"n": len(out["rows"]), "identical": len(out["rows"]), "differing_ids": []}
    assert probes["adapter_sha256"] == _frozen("m3_config.json")["run_a"]["adapter_sha256"]
    frozen = _frozen("m3_ood_inputs_v1.json")["probes"]
    assert [p["id"] for p in probes["probes"]] == [p["id"] for p in frozen]
    assert all(p["report"].startswith("## ROOT CAUSE ANALYSIS") for p in probes["probes"])
    stage3 = _evidence("stage3_outputs.json")
    by_input = {r["input"]: r["run_a"] for r in out["rows"]}
    assert [r["output"] for r in stage3["rows"]] == [by_input[r["input"]] for r in stage3["rows"]]


def test_week3_results_and_metrics_come_from_the_saved_judgments():
    judge, stage3 = _evidence("m3_judge_v1.json"), _evidence("stage3_outputs.json")
    content, pairs = judge["summary"]["content"]["run_a"], judge["summary"]["pairs"]["run_a"]
    comparison = stage3["comparison"]
    assert (comparison["rubric_score_tuned"], comparison["rubric_score_base"]) == (content["mean_arm"], content["mean_base"])
    assert (comparison["win_rate"], comparison["wins"], comparison["losses"]) == (pairs["win_rate"], pairs["wins"], pairs["losses"])
    metrics = json.loads((ROOT / "capstone_metrics.json").read_text(encoding="utf-8"))
    history = [json.loads(l) for l in (ROOT / "capstone_metrics_history.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert [h["stage"] for h in history][:4] == ["stage1_vlm", "stage2_rag", "stage2_rag", "stage3_analyst"]  # later modules append
    for stage in ("stage1_vlm", "stage2_rag", "stage3_analyst"):
        assert metrics[stage] == [h for h in history if h["stage"] == stage][-1]["metrics"], stage
    assert metrics["stage3_analyst"]["comparison"] == comparison and metrics["stage3_analyst"]["n_test"] == len(stage3["rows"])


def test_stage3_cells_ran_without_errors_and_show_the_comparison():
    assert not [c.source.splitlines()[0] for c in _stage3_code_cells()
                if any(o.get("output_type") == "error" for o in c.get("outputs", []))]
    assert "identical to the judged ones: 28/28" in _output_text(_cell("# D3.5 · Compare and probes"))
    assert "140 judgments" in _output_text(_cell("# D3.5 · Judge once"))


# ---- Task 11: the write-ups quote only numbers recomputed from the saved evidence ----------------------------
CND = "Cannot be determined from this evidence."


def _md(prefix):
    cell = _cell(prefix)
    assert cell.cell_type == "markdown", prefix
    return cell.source


def _assert_quoted(md, *strings):
    missing = [s for s in strings if s not in md]
    assert not missing, missing


def _run3():
    """Per-arm counts and content scores from the saved run 3 files, the way the write-ups quote them."""
    out, judge = _evidence("m3_eval_outputs_v1.json"), _evidence("m3_judge_v1.json")
    test = {r["id"]: r for r in _frozen("analyst_data_split_v1.json")["test"]}
    rows = out["rows"]
    rep = {a: _judging()["arm_report"]([r[a] for r in rows], [test[r["id"]] for r in rows], lambda t: len(t.split()))
           for a in ("base", "run_a", "run_b")}
    score = {(r["arm"], r["id"]): r["judgment"]["score"] for r in judge["records"] if r["kind"] == "content"}
    covered = [r["id"] for r in rows if test[r["id"]]["covered"]]
    uncovered = [r["id"] for r in rows if not test[r["id"]]["covered"]]
    ref_abstains = [i for i in covered if CND in test[i]["output"]]
    by_id = {r["id"]: r for r in rows}
    mean = lambda arm, ids: sum(score[(arm, i)] for i in ids) / len(ids)
    return {"n": len(rows), "rep": rep, "score": score, "covered": covered, "uncovered": uncovered,
            "ref_abstains": ref_abstains, "by_id": by_id, "mean": mean, "summary": judge["summary"],
            "abstained": lambda arm, ids: sum(CND in by_id[i][arm] for i in ids),
            "tuned_a": list(judge["tuned_position"].values()).count("A"),
            "sev_rows": [r["id"] for r in rows if test[r["id"]]["severity"]],
            "contradicts": lambda arm: sum(_severity_label(by_id[r["id"]][arm]) != SEVERITY[test[r["id"]]["severity"]]
                                           for r in rows if test[r["id"]]["severity"])}


SEVERITY = {"minor": "LOW", "moderate": "MEDIUM", "severe": "HIGH"}


def _severity_label(report):
    """The first word after **Severity:**, whatever follows it on the line."""
    m = _re.search(r"\*\*Severity:\*\*\s*([A-Za-z]+)", report)
    return m.group(1).upper() if m else None


def _ends_mid_sentence(report):
    return not report.rstrip().endswith((".", "!", ")", "]", "*"))


def test_d35_write_up_quotes_the_saved_results_and_limits():
    md, r = _md("#### D3.5 · What the evaluation shows"), _run3()
    n, rep, s = r["n"], r["rep"], r["summary"]
    pa = s["pairs"]["run_a"]
    nu, nc, nra = len(r["uncovered"]), len(r["covered"]), len(r["ref_abstains"])
    low = sum(r["score"][("run_a", i)] <= 2 for i in r["by_id"])
    _assert_quoted(md,
        f"{round(rep['base']['format_rate'] * n)}/{n} ({rep['base']['format_rate']:.0%})",
        f"{round(rep['run_a']['format_rate'] * n)}/{n} ({rep['run_a']['format_rate']:.0%})",
        f"severity contradicts the note ({len(r['sev_rows'])} of {n} notes state one) | "
        f"{r['contradicts']('base')}/{len(r['sev_rows'])} ({r['contradicts']('base') / len(r['sev_rows']):.0%}) | "
        f"{r['contradicts']('run_a')}/{len(r['sev_rows'])} ({r['contradicts']('run_a') / len(r['sev_rows']):.0%}) |",
        f"labeled all {sum(_severity_label(x['base']) == 'HIGH' for x in r['by_id'].values())} reports HIGH",
        f"({rep['base']['severity_mismatches']})",
        f"{sum('**Probable Cause:**' in x['base'] and '**Recommended Action:**' in x['base'] for x in r['by_id'].values())} of {n} wrote them in title case",
        f"{_judging()['format_ok'] and sum(_judging()['format_ok'](x['base'].replace('**Probable Cause:**', '**Probable cause:**').replace('**Recommended Action:**', '**Recommended action:**')) for x in r['by_id'].values())} of {n} would pass",
        f"{sum(_ends_mid_sentence(x['base']) for x in r['by_id'].values())} of {n} end mid-sentence",
        "m3_space_heeler_",
        f"{s['content']['run_a']['mean_base']} | {s['content']['run_a']['mean_arm']}",
        f"n={s['content']['run_a']['n_valid_both']}",
        f"{pa['wins']} wins, {pa['losses']} loss, {pa['ties']} ties, {pa['invalid_judgments']} invalid",
        f"{pa['win_rate']} ({pa['wins'] / (pa['wins'] + pa['losses'] + pa['ties']):.0%})",
        f"{r['abstained']('run_a', r['uncovered'])}/{nu}",
        f"{r['mean']('run_a', r['uncovered']):.2f}", f"{r['mean']('base', r['uncovered']):.2f}",
        f"{r['mean']('run_a', r['covered']):.2f}", f"{r['mean']('base', r['covered']):.2f}",
        f"{nc} covered", f"{nu} of the {n}",
        f"{r['abstained']('run_a', r['ref_abstains'])} of those {nra}",
        f"0 of the {nc - nra}", f"{low} of {n}", f"{rep['run_a']['invented_citations']} run A reports",
        f"{r['tuned_a']} of {n}", f"{len(_evidence('m3_judge_v1.json')['records'])} judgments",
        "claude-sonnet-5-5")
    assert sum(CND in r["by_id"][i]["run_a"] for i in r["covered"] if i not in r["ref_abstains"]) == 0
    review = _frozen("m3_judge_review_v1.json")
    _assert_quoted(md, f"{review['n_agree']} of {len(review['items'])}")


def test_d37_conclusion_quotes_both_runs_and_the_prediction():
    md, r = _md("#### D3.7 · Comparison and conclusion"), _run3()
    n, rep, s = r["n"], r["rep"], r["summary"]
    a, b = _run_records()
    differ = [i for i in r["by_id"] if r["score"][("run_a", i)] != r["score"][("run_b", i)]]
    a_up = sum(r["score"][("run_a", i)] > r["score"][("run_b", i)] for i in differ)
    dist = lambda arm: sorted(r["score"][(arm, i)] for i in r["by_id"])
    assert dist("run_a") == dist("run_b")
    rows = []
    for arm in ("run_a", "run_b"):
        p = s["pairs"][arm]
        rows += [f"{p['wins']}–{p['losses']}–{p['ties']}", p["win_rate"]]
    _assert_quoted(md, *rows,
        f"| format_ok | {round(rep['base']['format_rate'] * n)}/{n} | {n}/{n} | {n}/{n} |",
        f"| severity contradicts the note ({len(r['sev_rows'])} of {n} notes state one) | "
        f"{r['contradicts']('base')}/{len(r['sev_rows'])} | {r['contradicts']('run_a')}/{len(r['sev_rows'])} | "
        f"{r['contradicts']('run_b')}/{len(r['sev_rows'])} |",
        f"contradicting the note in {r['contradicts']('base')} of the {len(r['sev_rows'])} rows",
        f"| invented citations | {rep['base']['invented_citations']} | {rep['run_a']['invented_citations']} | "
        f"{rep['run_b']['invented_citations']} |",
        f"| unsupported numbers | {rep['base']['unsupported_numbers']} | {rep['run_a']['unsupported_numbers']} | "
        f"{rep['run_b']['unsupported_numbers']} |",
        f"| content 1–5, mean (n={n}) | {s['content']['run_a']['mean_base']} | {s['content']['run_a']['mean_arm']} | "
        f"{s['content']['run_b']['mean_arm']} |",
        f"| abstains on uncovered rows | {r['abstained']('base', r['uncovered'])}/{len(r['uncovered'])} | "
        f"{r['abstained']('run_a', r['uncovered'])}/{len(r['uncovered'])} | "
        f"{r['abstained']('run_b', r['uncovered'])}/{len(r['uncovered'])} |",
        f"| abstains where the reference does (covered rows) | "
        f"{r['abstained']('base', r['ref_abstains'])}/{len(r['ref_abstains'])} | "
        f"{r['abstained']('run_a', r['ref_abstains'])}/{len(r['ref_abstains'])} | "
        f"{r['abstained']('run_b', r['ref_abstains'])}/{len(r['ref_abstains'])} |",
        f"{len(differ)} of the {n} rows", f"{a_up} each way", f"{a['steps']} steps",
        f"{a['eval_losses'][-1]:.3f}", f"{b['eval_losses'][-1]:.3f}", f"{1 / n:.1%}")
    assert a_up == len(differ) - a_up


def test_probe_write_up_and_checklist_quote_the_saved_files():
    md = _md("#### D3.7 · What the out-of-distribution probes showed")
    probes, card = _evidence("m3_ood_probes_v1.json"), _frozen("m3_dataset_card_v1.json")
    split = _frozen("analyst_data_split_v1.json")
    g = probes["regenerated"]
    _assert_quoted(md, f"{g['identical']}/{g['n']}", f"{len(probes['probes'])} of {len(probes['probes'])}",
                   *[p["named_model"] for p in probes["probes"]], *[p["documented_model"] for p in probes["probes"]],
                   "**Module 3 submission checklist:**", f"{card['n_raw']} raw", f"{card['n_after_dedup']} kept",
                   f"{len(split['train'])} / {len(split['validation'])} / {len(split['test'])}",
                   f"{card['max_train_test_similarity']:.3f}", HUB_REPO_PUBLISHED, HUB_REVISION_PUBLISHED[:7],
                   "heuristic, not proof", "m3-run1-data-frozen")


def test_summary_numbers_and_disclosures():
    text = " ".join((ROOT / "submissions/module3/SUMMARY.md").read_text(encoding="utf-8").split())
    r, card, split = _run3(), _frozen("m3_dataset_card_v1.json"), _frozen("analyst_data_split_v1.json")
    n, rep, s = r["n"], r["rep"], r["summary"]
    pa, pb = s["pairs"]["run_a"], s["pairs"]["run_b"]
    probes, review = _evidence("m3_ood_probes_v1.json"), _frozen("m3_judge_review_v1.json")
    a, b = _run_records()
    for part in [f"**{card['n_raw']}** raw", f"**{card['n_after_dedup']}** kept",
                 f"{len(split['train'])} / {len(split['validation'])} / {len(split['test'])}",
                 f"{card['max_train_test_similarity']:.3f}",
                 f"**{n}/{n}** of run A's reports, against **{round(rep['base']['format_rate'] * n)}/{n}**",
                 f"**{s['content']['run_a']['mean_arm']}** against **{s['content']['run_a']['mean_base']}** (n={n})",
                 f"**{pa['win_rate']}** ({pa['wins']} wins, {pa['losses']} loss, {pa['ties']} ties, "
                 f"{pa['invalid_judgments']} invalid)",
                 f"{s['content']['run_b']['mean_arm']} and {pb['win_rate']}",
                 f"{r['abstained']('run_a', r['uncovered'])}/{len(r['uncovered'])}",
                 f"{r['mean']('run_a', r['covered']):.2f} against {r['mean']('base', r['covered']):.2f}",
                 f"{len(probes['probes'])} of {len(probes['probes'])} probes",
                 f"{review['n_agree']} of {len(review['items'])}", f"{a['steps']} steps",
                 f"{a['eval_losses'][-1]:.3f}", f"{b['eval_losses'][-1]:.3f}",
                 HUB_REPO_PUBLISHED, HUB_REVISION_PUBLISHED, "m3-run1-data-frozen", "m3-run2-config-locked",
                 "heuristic, not proof", "restarted", "copied from"]:
        assert part in text, part
    summary = text.split("## Summary")[1].split("## Where")[0]
    assert len(summary.split()) <= 200


def _removals_by_split():
    """Notes per split before cleaning and rows kept after it, plus the test candidates removed per case."""
    scenarios = _evidence("m3_scenarios_v1.json")
    scenarios = scenarios.get("payload", scenarios)["scenarios"]
    split = _frozen("analyst_data_split_v1.json")
    before = {name: sum(s["split"] == name for s in scenarios) for name in split}
    kept = {r["id"] for rows in split.values() for r in rows}
    test_cases = {}
    for s in scenarios:
        if s["split"] == "test":
            total, removed = test_cases.get(s["case"], (0, 0))
            test_cases[s["case"]] = (total + 1, removed + (s["id"] not in kept))
    return before, {name: len(rows) for name, rows in split.items()}, test_cases, len(scenarios)


def test_d32_notes_disclose_removals_shared_passages_and_the_sample():
    md = _md("#### D3.2 · Notes added after the evaluation")
    before, after, cases, n_notes = _removals_by_split()
    split = _frozen("analyst_data_split_v1.json")
    train_ids = {e for r in split["train"] for e in r["evidence_ids"]}
    shared = [r for r in split["test"] if any(e.startswith("review_") and e in train_ids for e in r["evidence_ids"])]
    instances = sum(e.startswith("review_") and e in train_ids for r in split["test"] for e in r["evidence_ids"])
    other = sum(any(not e.startswith("review_") and e in train_ids for e in r["evidence_ids"]) for r in split["test"])
    review, sample = _data("m3_review.json"), _data("m3_brandon_sample.json")
    claude = {d["id"]: d["decision"] for d in review["claude"]}
    overturned = sorted(d["id"] for d in review["brandon"] if claude.get(d["id"]) != d["decision"])
    first_draw = [i for i in overturned if i in sample["superseded"]["ids"]]
    assert not [i for i in overturned if i in sample["ids"]]
    _assert_quoted(md, f"{n_notes} defect notes", *[f"| {name} | {before[name]} | {after[name]} |" for name in after],
                   *[f"{case} {removed} of {total}" for case, (total, removed) in cases.items()],
                   f"{len(shared)} of {len(split['test'])} test inputs", f"{instances} passages", f"{other} shares",
                   *first_draw, f"0 of the {len(sample['ids'])}")


def test_loss_cell_points_to_the_training_session_output():
    md = _md("#### D3.4 · Training result and loss")
    _assert_quoted(md, "m3-run2-config-locked", "1cf298a")


def test_summary_discloses_the_review_fixes():
    text = " ".join((ROOT / "submissions/module3/SUMMARY.md").read_text(encoding="utf-8").split())
    before, after, cases, _ = _removals_by_split()
    _assert_quoted(text, f"{before['test']} → {after['test']}", "title case", "m3-run2-config-locked` (1cf298a)",
                   "2026-12-22T09:29:07Z", "covered rows")
