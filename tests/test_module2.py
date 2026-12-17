"""Module 2 (Stage 2 RAG evidence engine) notebook harness and tests."""
import sys
from pathlib import Path

import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import risklens_support

NB_PATH = ROOT / "capstone_starter.ipynb"
nb = nbformat.read(NB_PATH, as_version=4)

CAPSTONE_DOCS_MARKER = "# ⚙️ GIVEN · CAPSTONE_DOCS"


def _code_cells(notebook):
    return [c for c in notebook.cells if c.cell_type == "code"]


def pure_namespace(*names):
    """Exec the `# M2-PURE: <name>` code cells, in notebook order, into a namespace.

    The namespace starts from risklens_support plus the GIVEN CAPSTONE_DOCS cell, so the
    pure cells see what they see in Colab.
    """
    fresh = nbformat.read(NB_PATH, as_version=4)
    ns = dict(vars(risklens_support))
    ns["__name__"] = "m2_test"
    docs = [c for c in _code_cells(fresh) if c.source.startswith(CAPSTONE_DOCS_MARKER)]
    assert len(docs) == 1, "GIVEN CAPSTONE_DOCS cell not found exactly once"
    exec(compile(docs[0].source, "<GIVEN CAPSTONE_DOCS>", "exec"), ns)
    for name in names:
        marker = f"# M2-PURE: {name}"
        cells = [c for c in _code_cells(fresh) if c.source.split("\n", 1)[0].strip() == marker]
        if not cells:
            raise KeyError(name)
        for cell in cells:
            exec(compile(cell.source, f"<M2-PURE {name}>", "exec"), ns)
    return ns


# ---- Task 1: harness and guards --------------------------------------------

def test_stage2_headings_present():
    for h in ["✏️ D2.1", "✏️ D2.3", "D2.4 ·", "✏️ D2.5", "✏️ D2.7", "📊 Evaluation · Stage 2"]:
        assert any(h in c.source for c in nb.cells if c.cell_type == "markdown"), h


def test_pure_namespace_missing_marker():
    with pytest.raises(KeyError):
        pure_namespace("does-not-exist")


def test_runall_guard_precedes_stage1_eval():
    # Sits between the Stage 1 eval heading and the eval code cell: Module 1's tests read
    # the cell before the heading as the lock cell, so the guard cannot go there.
    idx = next(i for i, c in enumerate(nb.cells)
               if c.cell_type == "markdown" and "📊 Evaluation · Stage 1" in c.source)
    guard, eval_cell = nb.cells[idx + 1], nb.cells[idx + 2]
    assert guard.cell_type == "code"
    assert 'if M1_EVIDENCE_MODE == "load"' in guard.source
    assert "raise RuntimeError" in guard.source
    assert eval_cell.source.startswith("# D1.6 · Evidence generation")
