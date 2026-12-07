"""Module 1 (Stage 1 inspector) notebook harness and GIVEN-cell guard."""
import hashlib, json, sys
from pathlib import Path
import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import risklens_support

NB_PATH = ROOT / "capstone_starter.ipynb"
nb = nbformat.read(NB_PATH, as_version=4)


def pure_namespace(*names):
    """Exec the `# M1-PURE: <name>` code cells, in notebook order, into a namespace."""
    ns = dict(vars(risklens_support))
    fresh = nbformat.read(NB_PATH, as_version=4)
    for name in names:
        marker = f"# M1-PURE: {name}"
        cells = [c for c in fresh.cells
                 if c.cell_type == "code" and c.source.split("\n", 1)[0].strip() == marker]
        if not cells:
            raise KeyError(name)
        for cell in cells:
            exec(compile(cell.source, f"<M1-PURE {name}>", "exec"), ns)
    return ns


def test_given_cells_unchanged():
    recorded = json.loads((ROOT / "tests/m1_given_cells.json").read_text())["hashes"]
    current = [hashlib.sha256(c.source.encode("utf-8")).hexdigest()
               for c in nb.cells if c.cell_type == "code"]
    it = iter(current)
    for h in recorded:
        assert any(h == cur for cur in it), f"GIVEN cell edited, removed or reordered: {h}"


def test_stage1_headings_present():
    for h in ["D1.1 ·", "D1.2 ·", "D1.3 ·", "✏️ D1.4", "D1.5 ·", "✏️ D1.7", "📊 Evaluation · Stage 1"]:
        assert any(h in c.source for c in nb.cells if c.cell_type == "markdown"), h


def test_pure_namespace_missing_marker():
    with pytest.raises(KeyError):
        pure_namespace("does-not-exist")


# ---- Task 2: split builder -------------------------------------------------
from PIL import Image


def _fixture_rows():
    """120 GOOD + 20/22/21 defective, each a unique 4x4 RGB image with a source_path."""
    rows, n = [], 0

    def make(path, label):
        nonlocal n
        n += 1
        img = Image.new("RGB", (4, 4), (n % 256, (n // 256) % 256, 7))
        img.info["source_path"] = path
        rows.append((img, label))

    for i in range(120):
        make(f"/x/images/train/bottle/good/{i:03d}.png", "good")
    for typ, count in [("broken_large", 20), ("broken_small", 22), ("contamination", 21)]:
        for i in range(count):
            make(f"/x/images/test/bottle/{typ}/{i:03d}.png", "defective")
    return rows


POOLS = ["test", "dev_scoring", "dev_exemplars", "reserve", "unused"]


def _ids(ns, pool_rows):
    return [ns["image_id"](img) for img, _ in pool_rows]


def _count(rows, label):
    return sum(1 for _, lab in rows if lab == label)


def test_split_counts():
    ns = pure_namespace("split")
    s = ns["build_split"](_fixture_rows(), 42)
    assert (_count(s["test"], "good"), _count(s["test"], "defective")) == (30, 30)
    assert (_count(s["dev_scoring"], "good"), _count(s["dev_scoring"], "defective")) == (21, 21)
    assert (_count(s["dev_exemplars"], "good"), _count(s["dev_exemplars"], "defective")) == (1, 3)
    assert (_count(s["reserve"], "good"), _count(s["reserve"], "defective")) == (9, 9)
    assert len(s["unused"]) == 59 and _count(s["unused"], "good") == 59
    per_type = {}
    for img, _ in s["test"]:
        t = ns["defect_type_of"](img)
        per_type[t] = per_type.get(t, 0) + 1
    assert per_type == {"good": 30, "broken_large": 10, "broken_small": 10, "contamination": 10}
    # GOOD first, then defect types alphabetically
    types = [ns["defect_type_of"](img) for img, _ in s["test"]]
    assert types == sorted(types, key=lambda t: (t != "good", t))


def test_split_disjoint_and_validates():
    ns = pure_namespace("split")
    s = ns["build_split"](_fixture_rows(), 42)
    seen = set()
    for pool in POOLS:
        ids = _ids(ns, s[pool])
        assert not seen & set(ids)
        seen |= set(ids)
    assert len(seen) == len(_fixture_rows())
    out = ns["validate_image_split"](s["test"], s["dev_scoring"] + s["dev_exemplars"])
    assert out["test_counts"] == {"good": 30, "defective": 30}


def test_split_is_order_independent():
    ns = pure_namespace("split")
    rows = _fixture_rows()
    a = ns["build_split"](rows, 42)
    b = ns["build_split"](list(reversed(rows)), 42)
    c = ns["build_split"](rows, 42)
    for pool in POOLS:
        assert _ids(ns, a[pool]) == _ids(ns, b[pool]) == _ids(ns, c[pool])
    assert a["manifest"] == b["manifest"]


def test_split_seed_changes_membership():
    ns = pure_namespace("split")
    rows = _fixture_rows()
    assert (_ids(ns, ns["build_split"](rows, 42)["test"])
            != _ids(ns, ns["build_split"](rows, 43)["test"]))


def test_split_short_group_raises():
    ns = pure_namespace("split")
    rows = [r for r in _fixture_rows() if "contamination" not in r[0].info["source_path"]]
    cont = [r for r in _fixture_rows() if "contamination" in r[0].info["source_path"]][:15]
    with pytest.raises(ValueError):
        ns["build_split"](rows + cont, 42)


def test_split_does_not_mutate_input():
    ns = pure_namespace("split")
    rows = _fixture_rows()
    before = [(id(i), l, i.info["source_path"]) for i, l in rows]
    ns["build_split"](rows, 42)
    assert before == [(id(i), l, i.info["source_path"]) for i, l in rows]


def test_manifest_covers_every_row():
    ns = pure_namespace("split")
    rows = _fixture_rows()
    s = ns["build_split"](rows, 42)
    m = s["manifest"]
    assert len(m) == len(rows)
    assert {r["pool"] for r in m} == set(POOLS)
    assert all(set(r) == {"image_id", "source_path", "label", "defect_type", "pool"} for r in m)
    assert len({r["image_id"] for r in m}) == len(rows)
    assert sum(r["pool"] == "unused" for r in m) == 59


def test_manifest_paths_relative():
    ns = pure_namespace("split")
    a = _fixture_rows()
    b = _fixture_rows()
    for img, _ in b:
        img.info["source_path"] = img.info["source_path"].replace("/x/", "/cache/other/snapshots/abc123/")
    ma = ns["build_split"](a, 42)["manifest"]
    mb = ns["build_split"](b, 42)["manifest"]
    assert all(not r["source_path"].startswith("/") for r in ma)
    assert {r["source_path"] for r in ma if r["defect_type"] == "good"} >= {"train/good/000.png"}
    assert any(r["source_path"] == "test/broken_large/000.png" for r in ma)
    assert ma == mb


# ---- D1.3 parser ----------------------------------------------------------

def _parse():
    return pure_namespace("parser")["parse_inspection"]


def _reply(**kw):
    return json.dumps(kw)


def test_parse_valid_good():
    r = _parse()('{"verdict":"GOOD","defect_type":"x","description":"Clean rim."}')
    assert r["verdict"] == "GOOD" and r["defect_type"] is None
    assert r["description"] == "Clean rim." and r["fallback"] is False


def test_parse_valid_defective():
    p = _parse()
    r = p(_reply(verdict="DEFECTIVE", defect_type=" broken_large ", description=" Chip. "))
    assert (r["verdict"], r["defect_type"], r["description"], r["fallback"]) == \
        ("DEFECTIVE", "broken_large", "Chip.", False)
    for dt in ({}, {"defect_type": ""}, {"defect_type": "  "}, {"defect_type": 5}, {"defect_type": None}):
        r = p(_reply(verdict="DEFECTIVE", description="Chip.", **dt))
        assert r["defect_type"] == "unspecified" and r["fallback"] is False


def test_parse_fenced_and_prose():
    p = _parse()
    body = '{"verdict":"DEFECTIVE","defect_type":"contamination","description":"Stain."}'
    r = p(f"Sure!\n```json\n{body}\n```\nThanks")
    assert r["verdict"] == "DEFECTIVE" and r["defect_type"] == "contamination" and not r["fallback"]
    two = body + ' {"verdict":"GOOD","defect_type":null,"description":"Fine."}'
    assert p(two)["verdict"] == "DEFECTIVE"


def test_parse_braces_inside_strings():
    p = _parse()
    r = p('{"verdict":"DEFECTIVE","defect_type":"broken_small","description":"a {chipped} rim"}')
    assert r["description"] == "a {chipped} rim" and not r["fallback"]
    r = p('{"verdict":"GOOD","description":"quote \\" and } brace"}')
    assert r["description"] == 'quote " and } brace' and not r["fallback"]


def test_parse_verdict_normalization():
    p = _parse()
    assert p(_reply(verdict=" defective ", description="d"))["verdict"] == "DEFECTIVE"
    assert p(_reply(verdict="good", description="d"))["verdict"] == "GOOD"
    for v in ("NOT DEFECTIVE", "Good.", "BAD", "", None, ["GOOD"]):
        r = p(_reply(verdict=v, description="d"))
        assert r["fallback"] is True and r["verdict"] == "DEFECTIVE"


def test_parse_no_defects_prose():
    r = _parse()("No defects found.")
    assert r["fallback"] is True and r["verdict"] == "DEFECTIVE"
    assert r["defect_type"] == "unparsed_reply" and r["raw_reply"] == "No defects found."
    assert r["description"] == "Model reply could not be parsed; route to manual review."


def test_parse_missing_description():
    p = _parse()
    for extra in ({}, {"description": ""}, {"description": "   "}, {"description": 3}):
        assert p(_reply(verdict="GOOD", **extra))["fallback"] is True


def test_parse_non_string_and_empty():
    ns = pure_namespace("parser")
    assert ns["FALLBACK_DEFECT_TYPE"] == "unparsed_reply"
    for bad, raw in ((None, "None"), ("", "")):
        r = ns["parse_inspection"](bad)
        assert r["fallback"] is True and r["verdict"] == "DEFECTIVE"
        assert r["defect_type"] == "unparsed_reply" and r["description"] and r["raw_reply"] == raw
        assert set(r) == {"verdict", "defect_type", "description", "raw_reply", "fallback"}


def test_parse_never_raises():
    p = _parse()
    fuzz = ['{', '}{', '{"verdict":}', '}', '{{{{', '"', '\\', '{"a":"', '{"verdict":"GOOD"',
            '```', '```json\n{', '[]', '[{"verdict":"GOOD"}]', '{"verdict":"GOOD","description":"x"',
            '\x00{', '{"verdict":NaN}', '{"verdict":"GOOD","description":"' + "{" * 500,
            '{} {}', '{"verdict":{"a":1},"description":"x"}', 'null', '12',
            '{"a":' * 5000 + '1' + '}' * 5000]
    assert len(fuzz) >= 20
    class BadRepr:
        def __repr__(self):
            raise RuntimeError("boom")

    for s in fuzz + [None, 5, b"x", [], {}, object(), BadRepr()]:
        r = p(s)
        assert set(r) == {"verdict", "defect_type", "description", "raw_reply", "fallback"}
        assert isinstance(r["raw_reply"], str)
        assert r["verdict"] in ("GOOD", "DEFECTIVE")
        if r["fallback"]:
            assert r["verdict"] == "DEFECTIVE"


def test_parse_unrepresentable_reply():
    class BadRepr:
        def __repr__(self):
            raise RuntimeError("boom")

    r = _parse()(BadRepr())
    assert r["fallback"] is True and r["verdict"] == "DEFECTIVE"
    assert r["raw_reply"] == "<unrepresentable BadRepr>"


# ---- Task 4: messages, images and evidence helpers --------------------------
def _img(size, color=(1, 2, 3), mode="RGB"):
    return Image.new(mode, (size, size), color)


def _msgs():
    return pure_namespace("messages")


def test_build_messages_zero_shot():
    q = _img(8)
    out = _msgs()["build_messages"](q, "PROMPT")
    assert len(out) == 1 and out[0]["role"] == "user"
    assert out[0]["content"] == [{"type": "image", "image": q}, {"type": "text", "text": "PROMPT"}]


def test_build_messages_few_shot_order():
    ex = [(_img(8, (i, i, i)), '{"verdict": "GOOD"}') for i in range(4)]
    q = _img(8, (200, 0, 0))
    out = _msgs()["build_messages"](q, "P", ex)
    assert len(out) == 9
    assert [m["role"] for m in out] == ["user", "assistant"] * 4 + ["user"]
    for i, (img, ans) in enumerate(ex):
        assert out[2 * i]["content"] == [{"type": "image", "image": img}, {"type": "text", "text": "P"}]
        assert out[2 * i + 1]["content"] == [{"type": "text", "text": ans}]
    images = [p["image"] for m in out for p in m["content"] if p["type"] == "image"]
    assert len(images) == 5 and images[-1] is q


def test_prepare_image_no_upscale():
    prep = _msgs()["prepare_image"]
    src = _img(900)
    for size in (900, 1024, None):
        out = prep(src, size)
        assert out.size == (900, 900) and out.mode == "RGB" and out is not src
    assert prep(src, 384).size == (384, 384)
    assert prep(_img(900, 5, "L"), None).mode == "RGB"
    assert src.size == (900, 900)


def test_evidence_guard_modes(tmp_path):
    g = pure_namespace("evidence")["evidence_guard"]
    missing, present = str(tmp_path / "a.json"), tmp_path / "b.json"
    present.write_text("{}")
    assert g(missing, "run") is True
    with pytest.raises(FileExistsError):
        g(str(present), "run")
    assert g(str(present), "load") is False
    with pytest.raises(FileNotFoundError):
        g(missing, "load")
    with pytest.raises(ValueError):
        g(missing, "bogus")


def test_to_prediction():
    tp = pure_namespace("evidence")["to_prediction"]
    assert tp({"verdict": "GOOD"}) == "good"
    assert tp({"verdict": "DEFECTIVE"}) == "defective"
    for bad in ({"verdict": "MAYBE"}, {}, {"verdict": "good"}, None, "GOOD", ["GOOD"]):
        assert tp(bad) == "invalid"


def test_select_rung_tiebreaks():
    sel = pure_namespace("evidence")["select_rung"]

    def e(f1, fb=0, sec=1.0):
        return {"metrics": {"defect_f1": f1}, "fallback_count": fb, "mean_seconds": sec}

    assert sel({"a": e(0.8), "b": e(0.9)}) == "b"
    assert sel({"a": e(0.9, 3), "b": e(0.9, 1)}) == "b"
    assert sel({"a": e(0.9, 1, 5.0), "b": e(0.9, 1, 2.0)}) == "b"
    assert sel({"z": e(0.9), "a": e(0.9)}) == "a"
    with pytest.raises(ValueError):
        sel({})
    # A fitted rung (r4_scored) is ranked by its leave-one-out selection_metrics, not its in-sample metrics.
    fitted = {**e(0.95), "selection_metrics": {"defect_f1": 0.6}}
    assert sel({"r2": e(0.667), "r4": fitted}) == "r2"
    fitted = {**e(0.95), "selection_metrics": {"defect_f1": 0.8}}
    assert sel({"r2": e(0.667), "r4": fitted}) == "r4"


def _rec(truth_type, named, predicted="defective"):
    truth = "good" if truth_type == "good" else "defective"
    return {"truth": truth, "defect_type": truth_type, "prediction": predicted,
            "note": {"verdict": predicted.upper(), "defect_type": named}}


def test_type_accuracy_counts_only_caught_defects():
    ta = pure_namespace("evidence")["type_accuracy"]
    recs = [_rec("broken_large", "broken_large"), _rec("broken_small", "broken_large"),
            _rec("contamination", "contamination"), _rec("contamination", None, predicted="good"),
            _rec("good", None, predicted="good"), _rec("good", "broken_large")]
    out = ta(recs)
    # Missed defects and false alarms are verdict errors, not type errors: only the 3 caught defects count.
    assert (out["n"], out["correct"]) == (3, 2) and out["accuracy"] == pytest.approx(2 / 3)
    assert out["confusion"] == {"broken_large": {"broken_large": 1}, "broken_small": {"broken_large": 1},
                                "contamination": {"contamination": 1}}
    assert ta([_rec("good", None, predicted="good")]) == {"n": 0, "correct": 0, "accuracy": None, "confusion": {}}


def test_select_rung_breaks_f1_ties_by_type_accuracy_before_fallbacks():
    sel = pure_namespace("evidence")["select_rung"]
    collapsed = [_rec("broken_large", "broken_large"), _rec("broken_small", "broken_large")]
    typed = [_rec("broken_large", "broken_large"), _rec("broken_small", "broken_small")]

    def e(records, fb=0, sec=1.0, f1=0.9):
        return {"metrics": {"defect_f1": f1}, "fallback_count": fb, "mean_seconds": sec, "records": records}

    # Same F1: the rung whose notes name the right defect wins, even if it is slower or has a fallback.
    assert sel({"r5": e(collapsed, sec=4.0), "r6": e(typed, fb=1, sec=5.0)}) == "r6"
    # Equal type accuracy: the old tie-breaks (fallbacks, then speed) decide.
    assert sel({"r5": e(collapsed, sec=4.0), "r6": e(collapsed, sec=5.0)}) == "r5"
    # F1 still comes first.
    assert sel({"r5": e(collapsed, f1=0.95), "r6": e(typed)}) == "r5"


# ---- Task 5: GPU cells (structure only; nothing here touches a GPU) ----------
import ast


def _top_level_names(source):
    names = set()
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names |= {t.id for t in targets if isinstance(t, ast.Name)}
    return names


def test_stage1_gpu_cells_defined():
    defined = set()
    for c in nb.cells:
        if c.cell_type == "code":
            defined |= _top_level_names(c.source)
    for name in ["ask_vlm_messages", "make_inspector", "run_dev", "inspect", "ensure_locked_revision",
                 "PROMPTS", "EXEMPLAR_ANSWERS", "CHOSEN_SIZE", "CHOSEN_PROCESSOR_KWARGS"]:
        assert name in defined, name
    idx = [i for i, c in enumerate(nb.cells)
           if c.cell_type == "markdown" and "📊 Evaluation · Stage 1" in c.source]
    assert len(idx) == 1
    lock = nb.cells[idx[0] - 1]
    assert lock.cell_type == "code" and "CHOSEN_SIZE" in _top_level_names(lock.source)
    assert 'freeze_record(FINAL_CONFIG_PATH' in lock.source


def test_stage1_gpu_cells_constants():
    src = "\n".join(c.source for c in nb.cells if c.cell_type == "code")
    assert "MAX_NEW_TOKENS = 160" in src and "SIZES = [384, 640, 900]" in src
    assert not any(c.cell_type == "code" and "NotImplementedError(\"D1." in c.source
                   for c in nb.cells[:[i for i, c in enumerate(nb.cells) if "📊 Evaluation · Stage 1" in c.source][0]])
    # Sweep B must never assign to the global processor's settings.
    assert "processor.image_processor.size =" not in src


def _lock_cell():
    idx = [i for i, c in enumerate(nb.cells)
           if c.cell_type == "markdown" and "📊 Evaluation · Stage 1" in c.source][0]
    return nb.cells[idx - 1].source


def test_lock_cell_payload_keys():
    tree = ast.parse(_lock_cell())
    payloads = [n.value for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Dict)
                and any(isinstance(t, ast.Name) and t.id == "final_config" for t in n.targets)]
    assert len(payloads) == 1
    keys = {k.value for k in payloads[0].keys}
    assert keys == {"rung", "prompt", "exemplar_ids", "exemplar_answers", "max_new_tokens", "size",
                    "processor_kwargs", "vlm_id", "vlm_revision", "fallback_policy", "split_sha256", "threshold"}


def test_lock_cell_reads_saved_evidence():
    src = _lock_cell()
    assert "evidence/m1_dev_ladder.json" in src and "evidence/m1_resolution.json" in src
    assert "CHOSEN_RUNG = select_rung(_saved_ladder)" in src
    # No dependence on D1.4/D1.7 session state.
    names = {n.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    assert not names & {"ladder", "resolution", "SIZES", "LADDER_PATH", "RESOLUTION_PATH"}


def _cell(cid):
    [c] = [c for c in nb.cells if c.get("id") == cid]
    return c.source


def test_final_wave_structure():
    assert "use_cache=True" in _cell("a5ce4da7")
    assert "GOOD|DEFECTIVE" not in _cell("17c84f64")  # the prompt contract is prose, not a template to echo
    for cid, path in [("17c84f64", "LADDER_PATH"), ("b5f63c19", "RESOLUTION_PATH")]:
        assert f'"load" if os.path.exists({path}) else M1_EVIDENCE_MODE' in _cell(cid)
    contract = _cell("m1-d14-contract-011")
    assert "parse_inspection" in contract and "ladder[CHOSEN_RUNG][\"records\"]" in contract
    assert "ask_vlm" not in contract and "inspect(" not in contract  # display only, no model calls
    assert '_entry["vlm_revision"]' in _lock_cell()
    probe = _cell("m1-d12-probe-006")
    assert "dev_scoring[:6]" not in probe and "defect_type_of" in probe


def test_setup_cell_forces_fp16_on_pre_ampere():
    # Spec: a T4 runs fp16. Emulated bf16 on sm_75 disables SDPA's memory-efficient kernel (r3 OOM'd at 7.59 GiB).
    src = _cell("m1-setup-000")
    assert "torch.cuda.get_device_capability(0) < (8, 0) and DTYPE == torch.bfloat16" in src
    assert "DTYPE = torch.float16" in src and 'environment["dtype"] = str(DTYPE)' in src
    assert "revision=VLM_REVISION, dtype=DTYPE" in src
    ast.parse(src)


# ---- Spec addendum 2026-12-06: r4_scored (score-based verdict) --------------
def _scoring():
    return pure_namespace("parser", "scoring")


G, D = "good", "defective"


def test_threshold_candidates_cover_both_extremes():
    cands = _scoring()["threshold_candidates"]([2.0, -1.0, 2.0, 0.5])
    assert cands == [-2.0, -0.25, 1.25, 3.0]
    with pytest.raises(ValueError):
        _scoring()["threshold_candidates"]([])


def test_fit_threshold_separable():
    ns = _scoring()
    scores, truths = [-3.0, -2.0, 1.0, 4.0], [G, G, D, D]
    th = ns["fit_threshold"](scores, truths)
    assert th == -0.5
    m = ns["scored_metrics"](scores, truths, th)
    assert m["defect_f1"] == 1.0 and m["accuracy"] == 1.0


def test_fit_threshold_constant_scores_is_always_defective():
    ns = _scoring()
    th = ns["fit_threshold"]([5.0] * 4, [G, D, G, D])
    assert th == 4.0  # below every score: always DEFECTIVE beats always GOOD (F1 0.667 vs 0)
    assert ns["verdict_from_score"](5.0, th) == "DEFECTIVE"


def test_fit_threshold_picks_separating_midpoint_and_rejects_bad_input():
    ns = _scoring()
    # Distinct candidates always differ in their confusion counts, so a full F1+accuracy tie cannot occur;
    # the "closest to 0" key only makes the choice deterministic.
    th = ns["fit_threshold"]([-1.0, 1.0, 3.0], [G, D, D])
    assert th == 0.0
    with pytest.raises(ValueError):
        ns["fit_threshold"]([1.0], [G, D])


def test_verdict_from_score_boundary():
    v = _scoring()["verdict_from_score"]
    assert v(0.5, 0.5) == "DEFECTIVE" and v(0.49, 0.5) == "GOOD"


def test_loo_metrics_pooled():
    ns = _scoring()
    scores = [-3.0, -2.5, -2.0, 1.0, 2.0, 3.0]
    truths = [G, G, G, D, D, D]
    m = ns["loo_metrics"](scores, truths)
    assert m["n"] == 6 and m["defect_f1"] == 1.0
    m = ns["loo_metrics"]([1.0] * 6, truths)  # no signal: every held-out image is called DEFECTIVE
    assert m["defect_recall"] == 1.0 and m["defect_precision"] == 0.5
    with pytest.raises(ValueError):
        ns["loo_metrics"]([1.0], [G])


def test_loo_is_not_in_sample():
    ns = _scoring()
    # One defective image sits among the good ones: in-sample fitting can still be perfect-ish,
    # but leave-one-out must lose at least that point.
    scores = [-2.0, -1.0, 0.0, 0.5, 1.0, 2.0]
    truths = [G, G, D, G, D, D]
    fit = ns["scored_metrics"](scores, truths, ns["fit_threshold"](scores, truths))
    loo = ns["loo_metrics"](scores, truths)
    assert loo["defect_f1"] <= fit["defect_f1"]


def test_auroc():
    a = _scoring()["auroc"]
    assert a([-1.0, -2.0, 1.0, 2.0], [G, G, D, D]) == 1.0
    assert a([1.0, 2.0, -1.0, -2.0], [G, G, D, D]) == 0.0
    assert a([0.0, 0.0], [G, D]) == 0.5
    with pytest.raises(ValueError):
        a([1.0, 2.0], [D, D])


def test_scored_note_keeps_scored_verdict_on_malformed_continuation():
    ns = _scoring()
    parsed = ns["parse_inspection"]('{"verdict": "GOOD", garbage')
    assert parsed["fallback"] and parsed["verdict"] == "DEFECTIVE"
    note = ns["scored_note"](parsed, "GOOD", -1.5, 0.25)
    assert note["verdict"] == "GOOD" and note["defect_type"] is None and note["fallback"] is True
    assert note["description"] == ns["FALLBACK_DESCRIPTION"] and note["raw_reply"] == '{"verdict": "GOOD", garbage'
    assert note["score"] == -1.5 and note["threshold"] == 0.25 and note["verdict_text_conflict"] is False
    note = ns["scored_note"](parsed, "DEFECTIVE", 2.0, 0.25)
    assert note["verdict"] == "DEFECTIVE" and note["defect_type"] == ns["FALLBACK_DEFECT_TYPE"]
    with pytest.raises(ValueError):
        ns["scored_note"](parsed, "MAYBE", 0.0, 0.0)


def test_scored_note_valid_and_conflicting_continuations():
    ns = _scoring()
    ok = ns["parse_inspection"]('{"verdict": "DEFECTIVE", "defect_type": "broken_small", "description": "Chip."}')
    note = ns["scored_note"](ok, "DEFECTIVE", 1.0, 0.0)
    assert note["defect_type"] == "broken_small" and note["fallback"] is False and not note["verdict_text_conflict"]
    # Duplicate "verdict" key: json keeps the last one. The score still decides; the conflict is recorded.
    dup = ns["parse_inspection"]('{"verdict": "GOOD", "verdict": "DEFECTIVE", "defect_type": "x", "description": "d"}')
    note = ns["scored_note"](dup, "GOOD", -1.0, 0.0)
    assert note["verdict"] == "GOOD" and note["defect_type"] is None and note["verdict_text_conflict"] is True


def test_scored_rung_cells_structure():
    d13, d14, d17, lock = _cell("a5ce4da7"), _cell("17c84f64"), _cell("b5f63c19"), _lock_cell()
    for name in ["verdict_score", "ask_vlm_prefilled", "make_scored_inspector", "measure_scored"]:
        assert name in _top_level_names(d13), name
    assert d13.count("continue_final_message=True") == 1
    assert "make_scored_inspector(" in d13.split("def build_final_inspector")[1]
    assert '"load" if os.path.exists(_path) else M1_EVIDENCE_MODE' in d14
    assert 'R4_PATH = "evidence/m1_dev_ladder_r4.json"' in d14 and 'R5_PATH = "evidence/m1_dev_ladder_r5.json"' in d14
    assert 'R6_PATH = "evidence/m1_dev_ladder_r6.json"' in d14 and "(R6_RUNG, R6_PATH)" in d14
    assert "**SCORED_RUNG_OPTIONS[_rung]" in d14 and 'ladder_v1["r2_checklist"]["prompt"]' in d14
    assert "measure_scored(" in d17 and "CHOSEN_RUNG in SCORED_RUNGS" in d17
    assert "**SCORED_RUNG_OPTIONS[CHOSEN_RUNG]" in d17
    for path in ("r4", "r5", "r6"):
        assert f'"evidence/m1_dev_ladder_{path}.json"' in lock
    assert "score_mismatch" in lock and "CHOSEN_RUNG in SCORED_RUNGS" in lock
    assert '**SCORED_RUNG_OPTIONS[cfg["rung"]]' in d13
    assert "R5_RUNG" not in d13 + d14.split("R5_PATH =")[0] + d17  # options come from the one table
    for name in ["candidate_logprobs"]:
        assert name in _top_level_names(d13), name
    assert "candidate_logprobs(messages, TYPE_PREFILL, TYPE_CANDIDATES, proc)" in d13
    names = {n.id for n in ast.walk(ast.parse(lock)) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    assert not names & {"ladder", "ladder_v1", "R4_PATH", "R5_PATH", "R6_PATH"}
    [policy] = [ast.literal_eval(n.value) for n in ast.parse(d13).body
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "FALLBACK_POLICY"]
    assert "never GOOD" in policy and "keeps the scored verdict" in policy
    assert all(r in policy for r in ("r4_scored", "r5_scored_fields", "r6_scored_type"))
    assert "scored defect type" in policy


@pytest.mark.skipif(not __import__("os").environ.get("M1_HF_TESTS"),
                    reason="needs transformers + the SmolVLM2 processor download; set M1_HF_TESTS=1")
def test_prefill_tokenization_with_real_processor():
    from transformers import AutoProcessor
    ns = _scoring()
    proc = AutoProcessor.from_pretrained("HuggingFaceTB/SmolVLM2-2.2B-Instruct",
                                         revision="be92141c8d0ceb98596a923c308ac2bbb4a7c466")
    msgs = pure_namespace("messages")["build_messages"](Image.new("RGB", (900, 900), (90, 90, 90)), "Is it GOOD?")

    def ids(prefill):
        turn = {"role": "assistant", "content": [{"type": "text", "text": prefill}]}
        return proc.apply_chat_template(msgs + [turn], continue_final_message=True, tokenize=True,
                                        return_dict=True, return_tensors="pt")["input_ids"][0].tolist()
    base = ids(ns["VERDICT_PREFILL"])
    assert proc.tokenizer.decode(base[-6:]).endswith(ns["VERDICT_PREFILL"])
    for prefill, cands in ((ns["VERDICT_PREFILL"], ns["VERDICT_CANDIDATES"]),
                           (ns["TYPE_PREFILL"], ns["TYPE_CANDIDATES"])):
        base = ids(prefill)
        assert proc.tokenizer.decode(base[-12:]).endswith(prefill[-12:])
        for cand in cands.values():
            full = ids(prefill + cand)
            assert full[:len(base)] == base and len(full) > len(base)
            assert proc.tokenizer.decode(full[len(base):]) == cand


def test_continuation_prefill_r4_and_r5():
    ns = _scoring()
    cp = ns["continuation_prefill"]
    assert cp("DEFECTIVE", fields=False) == '{"verdict": "DEFECTIVE", '
    assert cp("GOOD", fields=False) == '{"verdict": "GOOD", '
    # r5 starts a GOOD reply's text fields so the model must write the description as a string.
    assert cp("GOOD", fields=True) == '{"verdict": "GOOD", "defect_type": null, "description": "'
    assert cp("DEFECTIVE", fields=True) == '{"verdict": "DEFECTIVE", '
    assert ns["SCORED_RUNGS"] == ("r4_scored", "r5_scored_fields", "r6_scored_type")
    # A completed r5 GOOD reply parses without fallback; an unfinished one keeps GOOD with the text fallback.
    done = ns["parse_inspection"](cp("GOOD", fields=True) + 'Rim and glass look intact."}')
    note = ns["scored_note"](done, "GOOD", -2.0, 3.9)
    assert note["fallback"] is False and note["description"] == "Rim and glass look intact."
    cut = ns["parse_inspection"](cp("GOOD", fields=True) + "Rim and glass look")
    note = ns["scored_note"](cut, "GOOD", -2.0, 3.9)
    assert note["verdict"] == "GOOD" and note["fallback"] is True


def test_c12_display_names_the_rung_source_file():
    src = _cell("m1-d14-contract-011")
    assert '(evidence/m1_dev_ladder.json)' not in src
    assert "R5_RUNG: R5_PATH" in src and "R4_RUNG: R4_PATH" in src and "R6_RUNG: R6_PATH" in src


# ---- Spec amendment 2026-12-07 (2): r6_scored_type -------------------------------
def test_scored_rung_options_table():
    ns = _scoring()
    assert ns["SCORED_RUNG_OPTIONS"] == {"r4_scored": {"fields": False, "types": False},
                                         "r5_scored_fields": {"fields": True, "types": False},
                                         "r6_scored_type": {"fields": True, "types": True}}
    assert ns["R6_RUNG"] == "r6_scored_type"
    assert ns["DEFECT_TYPES"] == ("broken_large", "broken_small", "contamination")
    assert ns["TYPE_PREFILL"] == '{"verdict": "DEFECTIVE", "defect_type": "'
    assert ns["TYPE_CANDIDATES"] == {t: t + '"' for t in ns["DEFECT_TYPES"]}


def test_type_from_logprobs_argmax_with_ordered_ties():
    ns = _scoring()
    tf = ns["type_from_logprobs"]
    assert tf({"broken_large": -3.0, "broken_small": -1.0, "contamination": -2.0}) == "broken_small"
    assert tf({"broken_large": -1.0, "broken_small": -1.0, "contamination": -1.0}) == "broken_large"
    assert tf({"broken_large": -5.0, "broken_small": -1.0, "contamination": -1.0}) == "broken_small"
    with pytest.raises(ValueError):
        tf({"broken_large": -1.0, "broken_small": -1.0})


def test_continuation_prefill_r6_starts_description_after_the_scored_type():
    ns = _scoring()
    cp = ns["continuation_prefill"]
    assert cp("DEFECTIVE", fields=True, defect_type="contamination") == \
        '{"verdict": "DEFECTIVE", "defect_type": "contamination", "description": "'
    assert cp("GOOD", fields=True, defect_type=None) == '{"verdict": "GOOD", "defect_type": null, "description": "'
    with pytest.raises(ValueError):
        cp("DEFECTIVE", fields=True, defect_type="scratch")
    with pytest.raises(ValueError):
        cp("GOOD", fields=True, defect_type="contamination")


def test_scored_note_keeps_scored_type_on_malformed_description():
    ns = _scoring()
    lp = {"broken_large": -2.0, "broken_small": -0.5, "contamination": -3.0}
    prefill = ns["continuation_prefill"]("DEFECTIVE", fields=True, defect_type="broken_small")
    cut = ns["parse_inspection"](prefill + "A small chip on")
    assert cut["fallback"]
    note = ns["scored_note"](cut, "DEFECTIVE", 5.0, 3.9, defect_type="broken_small", type_logprobs=lp)
    assert note["verdict"] == "DEFECTIVE" and note["defect_type"] == "broken_small" and note["fallback"] is True
    assert note["description"] == ns["FALLBACK_DESCRIPTION"] and note["type_logprobs"] == lp
    done = ns["parse_inspection"](prefill + 'A small chip on the rim edge; minor."}')
    note = ns["scored_note"](done, "DEFECTIVE", 5.0, 3.9, defect_type="broken_small", type_logprobs=lp)
    assert note["fallback"] is False and note["defect_type"] == "broken_small"
    assert note["description"] == "A small chip on the rim edge; minor."
    # r4/r5 notes carry no type_logprobs.
    assert "type_logprobs" not in ns["scored_note"](done, "DEFECTIVE", 5.0, 3.9)
    with pytest.raises(ValueError):
        ns["scored_note"](done, "GOOD", -1.0, 3.9, defect_type="broken_small")


def test_ladder_and_resolution_tables_show_type_accuracy():
    d14, d17 = _cell("17c84f64"), _cell("b5f63c19")
    assert "type_accuracy(e[\"records\"])" in d14 and "type_accuracy(e[\"records\"])" in d17
    assert "leave-one-out for r4_scored" not in d14  # header names every scored rung, not just r4
