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
