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


def test_setup_cell_follows_module3_checkpoint():
    idx = next(i for i, c in enumerate(nb.cells) if c.source.startswith("**Module 3 checkpoint:**"))
    assert nb.cells[idx + 1].source.startswith("# M4-PURE: setup")
