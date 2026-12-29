"""Step 2b (local): the paired-report review of a compressed arm against the reference, and its freeze.

The rows come from the notebook's own review_rows(): 6 test rows chosen with seed 42, plus every row where format_ok
differs between the reference and the arm. Claude drafts data/m4_review.json from the sheet; Brandon reads the sheet
and confirms or corrects the draft; `freeze` then validates it and writes evidence/m4_review_v1.json once.

    uv run --no-project --python 3.12 --with-requirements requirements-dev.txt python3 -I scripts/m4_review.py sheet folded_nf4
    uv run --no-project --python 3.12 --with-requirements requirements-dev.txt python3 -I scripts/m4_review.py freeze

The arm files are read from evidence/ (copied from the Drive mount with md5 checks first).
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import risklens_support  # noqa: E402

CELLS = ["# M4-PURE: setup", "# M4-PURE: measures"]
CHECKS = ["product_identity", "cited_sources", "severity", "uncertainty", "recommended_action"]
EVIDENCE = ROOT / "evidence"
DRAFT = ROOT / "data" / "m4_review.json"
FROZEN = EVIDENCE / "m4_review_v1.json"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def notebook_namespace():
    nb = read(ROOT / "capstone_starter.ipynb")
    code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    ns = dict(vars(risklens_support))
    ns["__name__"] = "m4_test"  # skips the Colab-only folder check in the setup cell
    for marker in CELLS:
        hits = [s for s in code if s.split("\n", 1)[0].strip() == marker]
        if len(hits) != 1:
            raise SystemExit(f"Expected one notebook cell {marker!r}, found {len(hits)}")
        exec(compile(hits[0], f"<notebook cell {marker}>", "exec"), ns)
    return ns


def arm_records(ns, arm):
    return read(ROOT / ns["arm_path"](arm))["records"]


def expected_rows(ns, arms):
    """The review rows for each arm, recomputed from the saved reports."""
    ref = arm_records(ns, "reference")
    ids = [r["id"] for r in ref]
    out = {}
    for arm in arms:
        recs = arm_records(ns, arm)
        if [r["id"] for r in recs] != ids:
            raise SystemExit(f"{arm} and the reference did not answer the same rows in the same order")
        fmt_ref = [risklens_support.format_ok(r["text"]) for r in ref]
        fmt_arm = [risklens_support.format_ok(r["text"]) for r in recs]
        out[arm] = ns["review_rows"](ids, fmt_ref, fmt_arm)
    return out


def validate_review(review, expected):
    """Raise ValueError unless every expected row of every arm has all five checks, each {"ok": bool, "note": str},
    unsupported_change is a bool for each arm, and the review names who confirmed it and when."""
    problems = []
    for key in ("confirmed_by", "confirmed_utc"):
        if not isinstance(review.get(key), str) or not review[key].strip():
            problems.append(f"{key} must be a nonempty string")
    arms = review.get("arms")
    if not isinstance(arms, dict) or set(arms) != set(expected):
        problems.append(f"arms must be exactly {sorted(expected)}")
        arms = {}
    for arm, entry in arms.items():
        if not isinstance(entry.get("unsupported_change"), bool):
            problems.append(f"{arm}: unsupported_change must be true or false")
        rows = entry.get("rows") or []
        if [r.get("id") for r in rows] != expected[arm]:
            problems.append(f"{arm}: rows must be {expected[arm]} in that order")
        for row in rows:
            checks = row.get("checks") or {}
            if set(checks) != set(CHECKS):
                problems.append(f"{arm} {row.get('id')}: checks must be exactly {CHECKS}")
                continue
            for name, value in checks.items():
                if not (isinstance(value, dict) and isinstance(value.get("ok"), bool)
                        and isinstance(value.get("note"), str) and value["note"].strip()):
                    problems.append(f"{arm} {row.get('id')} {name}: needs a bool 'ok' and a nonempty 'note'")
    if problems:
        raise ValueError("The review is not ready to freeze:\n" + "\n".join(problems))


def freeze_review(src, out, expected):
    review = read(src)
    validate_review(review, expected)
    return risklens_support.freeze_record(out, review)


def text_block(text):
    return "```text\n" + (text.strip() if text and text.strip() else "(empty report)") + "\n```"


def write_sheet(ns, arm):
    rows = expected_rows(ns, [arm])[arm]
    test = {r["id"]: r for r in read(EVIDENCE / "analyst_data_split_v1.json")["payload"]["test"]}
    ref = {r["id"]: r for r in arm_records(ns, "reference")}
    cand = {r["id"]: r for r in arm_records(ns, arm)}
    lines = [f"# Paired-report review: reference vs {arm}", "",
             f"Rows: {len(rows)} (6 chosen with seed 42, plus every row where format_ok differs). For each row, check "
             "product identity, cited sources, severity, uncertainty and the recommended action. The question for "
             "the decision: does the arm change severity or action in a way the evidence does not support?", ""]
    for rid in rows:
        fr, fa = (risklens_support.format_ok(x[rid]["text"]) for x in (ref, cand))
        lines += [f"## {rid}", "", f"format_ok: reference {fr} · {arm} {fa}", "", "### Input", "",
                  text_block(test[rid]["input"]), "", "### Reference (Module 3 run A, regenerated)", "",
                  text_block(ref[rid]["text"]), "", f"### {arm}", "", text_block(cand[rid]["text"]), "",
                  "### Teacher reference (the content proxy's target)", "", text_block(test[rid]["output"]), ""]
    path = ROOT / "data" / f"m4_review_sheet_{arm}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {path.relative_to(ROOT)}: {len(rows)} rows: {rows}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sheet = sub.add_parser("sheet", help="write data/m4_review_sheet_<arm>.md")
    sheet.add_argument("arm", choices=["folded_int8", "folded_nf4"])
    sub.add_parser("freeze", help="validate data/m4_review.json and freeze evidence/m4_review_v1.json")
    args = parser.parse_args()
    ns = notebook_namespace()
    if args.command == "sheet":
        write_sheet(ns, args.arm)
    else:
        expected = expected_rows(ns, list(read(DRAFT).get("arms", {})))
        record = freeze_review(DRAFT, FROZEN, expected)
        print(json.dumps({"created_utc": record["created_utc"], "sha256": record["sha256"]}, indent=2))


if __name__ == "__main__":
    main()
