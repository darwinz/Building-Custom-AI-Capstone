"""Step 1 (local): freeze the Module 4 gate with the notebook's own setup and D4.1 cells, before any compressed scoring.

Reads GPU_PRICE_PER_H from the notebook's environment cell, then runs `# M4-PURE: setup` and the D4.1 gate cell in a
namespace built from risklens_support, with the repo root as the working directory. The gate cell calls
freeze_record("evidence/gate_v1.json", GATE): the first run writes the file, later runs verify it.

    uv run --no-project --python 3.12 --with-requirements requirements-dev.txt python3 -I scripts/m4_gate.py
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import risklens_support  # noqa: E402

NB_PATH = ROOT / "capstone_starter.ipynb"
CELLS = ["# M4-PURE: setup", "# D4.1 — complete and preserve BEFORE compressed-model scoring."]
PRICE_LINE = re.compile(r"(?m)^GPU_PRICE_PER_H = ([0-9]+(?:\.[0-9]+)?)[ \t]*$")


def code_cells(nb_path):
    nb = json.loads(Path(nb_path).read_text(encoding="utf-8"))
    return ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


def read_price(nb_path):
    """The GPU_PRICE_PER_H value from the one notebook cell that sets it."""
    hits = [float(m.group(1)) for src in code_cells(nb_path) for m in PRICE_LINE.finditer(src)]
    if len(hits) != 1:
        raise SystemExit(f"Expected one GPU_PRICE_PER_H line in the notebook, found {len(hits)}")
    return hits[0]


def main():
    code = code_cells(NB_PATH)
    ns = dict(vars(risklens_support))
    ns["__name__"] = "m4_test"  # skips the Colab-only folder check in the setup cell
    ns["GPU_PRICE_PER_H"] = read_price(NB_PATH)
    os.chdir(ROOT)
    for marker in CELLS:
        hits = [s for s in code if s.split("\n", 1)[0].strip() == marker]
        if len(hits) != 1:
            raise SystemExit(f"Expected one notebook cell {marker!r}, found {len(hits)}")
        exec(compile(hits[0], f"<notebook cell {marker}>", "exec"), ns)
    record = ns["GATE_RECORD"]
    print(json.dumps({"created_utc": record["created_utc"], "sha256": record["sha256"]}, indent=2))


if __name__ == "__main__":
    main()
