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
                    "processor_kwargs", "vlm_id", "vlm_revision", "fallback_policy", "split_sha256"}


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
