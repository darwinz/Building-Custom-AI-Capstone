"""Run 1 (local, CPU): freeze the Stage 2 inputs before any index, retriever or generator exists.

Executes the notebook's own cells (GIVEN CAPSTONE_DOCS and load_reviews, then the M2 setup, corpus, questions
and freeze cells), so the frozen files come from exactly the code the notebook runs. Run from anywhere:
    uv run --with datasets --with huggingface_hub --with nbformat python3 -I scripts/m2_freeze.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import risklens_support  # noqa: E402

CELLS = ["# ⚙️ GIVEN · CAPSTONE_DOCS", "def load_reviews(", "# M2-PURE: setup", "# M2-PURE: corpus",
         "# M2-PURE: questions", "# M2-PURE: freeze"]


def main():
    os.chdir(ROOT)
    nb = json.loads((ROOT / "capstone_starter.ipynb").read_text(encoding="utf-8"))
    code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    ns = dict(vars(risklens_support))
    ns["__name__"] = "m2_freeze"
    for start in CELLS:
        hits = [s for s in code if s.startswith(start)]
        if len(hits) != 1:
            raise SystemExit(f"Expected one notebook cell starting {start!r}, found {len(hits)}")
        exec(compile(hits[0], f"<notebook cell {start}>", "exec"), ns)
    raw = ns["load_reviews"]()
    revisions = {r["provenance"]["revision"] for r in raw}
    if revisions != {ns["M2_REVIEW_REVISION"]}:
        raise SystemExit(f"Dataset revision {revisions} differs from the pinned {ns['M2_REVIEW_REVISION']}; "
                         "stop and report")
    frozen = ns["freeze_stage2_inputs"]("evidence", raw, ns["CAPSTONE_DOCS"])
    print(ns["stage2_summary"](frozen, raw, "evidence"))


if __name__ == "__main__":
    main()
