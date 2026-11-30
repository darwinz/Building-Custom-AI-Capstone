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
