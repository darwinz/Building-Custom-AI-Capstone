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


# ---- Task 2: corpus ----------------------------------------------------------
import copy

REVISION = "2b6d039ed471f2ba5fd2acb718bf33b0a7e5598e"


def _review(i, text):
    return {"source": f"review_{i:03d}", "text": text, "kind": "review",
            "provenance": {"dataset": "McAuley-Lab/Amazon-Reviews-2023", "revision": REVISION,
                           "source_row": i + 3, "parent_asin": f"B{i:09d}"}}


def test_clean_review_text_rules():
    ns = pure_namespace("corpus")
    clean = ns["clean_review_text"]
    assert clean('a &#34;b&#34;<br /><br />c') == ('a "b" c', ["html_unescape", "br_to_space", "collapse_whitespace"])
    assert clean("[[VIDEOID:abc123]] Works  great") == ("Works great", ["strip_video_marker", "collapse_whitespace"])
    assert clean("Plain text.") == ("Plain text.", [])


def test_authored_docs_labeled_and_verbatim():
    docs = pure_namespace("corpus")["AUTHORED_DOCS"]
    assert [d["source"] for d in docs] == ["auth_parts_catalog", "auth_service_bulletin_sb07"]
    assert [len(d["text"].split()) for d in docs] == [99, 93]
    for d in docs:
        assert d["kind"] == "doc"
        assert d["text"].startswith("AUTHORED TEACHING DOCUMENT")
        assert d["provenance"] == {"origin": "authored",
                                   "note": "fictional teaching document written for this capstone"}
    assert "sold as lever kit LV-77C" in docs[0]["text"]
    assert "Owners request the kit with form RL-7." in docs[1]["text"]


def test_build_corpus_order_and_official_unchanged():
    ns = pure_namespace("corpus")
    raw = [_review(i, f"Review number {i}.") for i in range(100)]
    corpus = ns["build_corpus"](raw, ns["CAPSTONE_DOCS"], ns["AUTHORED_DOCS"])
    assert len(corpus) == 106
    assert [r["kind"] for r in corpus[:100]] == ["review"] * 100
    assert corpus[100:104] == ns["CAPSTONE_DOCS"]
    assert [r["source"] for r in corpus[104:]] == ["auth_parts_catalog", "auth_service_bulletin_sb07"]


def test_build_corpus_does_not_mutate_inputs():
    ns = pure_namespace("corpus")
    raw = [_review(0, "Good<br />kettle"), _review(1, "Fine.")]
    official, authored = ns["CAPSTONE_DOCS"], ns["AUTHORED_DOCS"]
    before = copy.deepcopy((raw, official, authored))
    ns["build_corpus"](raw, official, authored)
    assert (raw, official, authored) == before


def test_build_corpus_records_cleaning():
    ns = pure_namespace("corpus")
    raw = [_review(0, "Good <br />kettle"), _review(1, "Fine.")]
    corpus = ns["build_corpus"](raw, ns["CAPSTONE_DOCS"], ns["AUTHORED_DOCS"])
    assert corpus[0]["text"] == "Good kettle"
    assert corpus[0]["provenance"]["cleaned"] == ["br_to_space", "collapse_whitespace"]
    assert corpus[0]["provenance"]["source_row"] == 3
    assert "cleaned" not in corpus[1]["provenance"]
