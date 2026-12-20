"""Run 1 (local): build the Stage 3 dataset with the notebook's own cells, before any training.

Reads the authored inputs in data/ and the Module 2 corpus in evidence/rag_gold_v1.json. Run from anywhere:
    uv run --no-project --python 3.12 --with sentence-transformers==6.2.0 --with nbformat==5.11.1 \\
        python3 -I scripts/m3_data.py <subcommand>

Subcommands:
    inputs    check the authored files, retrieve evidence, report coverage problems, write data/m3_rows.json
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import risklens_support  # noqa: E402

CELLS = ["# M2-PURE: bm25", "# M2-PURE: fusion", "# M2-PURE: retriever",
         "# M3-PURE: setup", "# M3-PURE: rules", "# M3-PURE: inputs"]
BGE_ID = "BAAI/bge-small-en-v1.5"
BGE_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
BGE_PREFIX = "Represent this sentence for searching relevant passages: "
DATA = ROOT / "data"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def notebook_namespace():
    nb = read(ROOT / "capstone_starter.ipynb")
    code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    ns = dict(vars(risklens_support))
    ns["__name__"] = "m3_test"  # skips the Colab-only folder check in the setup cell
    for marker in CELLS:
        hits = [s for s in code if s.split("\n", 1)[0].strip() == marker]
        if len(hits) != 1:
            raise SystemExit(f"Expected one notebook cell {marker!r}, found {len(hits)}")
        exec(compile(hits[0], f"<notebook cell {marker}>", "exec"), ns)
    return ns


def load_embedder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(BGE_ID, revision=BGE_REVISION, device="cpu")


def build_rows(ns, scenarios, docs, embedder):
    """Retrieve evidence for each note from its own split's pool, with the Module 2 hybrid retriever."""
    corpus = read(ROOT / "evidence/rag_gold_v1.json")["payload"]["corpus"]
    count_bge = lambda text: len(embedder.tokenizer(text, truncation=False)["input_ids"])
    encode_query = lambda q: embedder.encode(BGE_PREFIX + q, normalize_embeddings=True).astype("float32")
    rows = []
    for split in ("train", "validation", "test"):
        wanted = [s for s in scenarios if s["split"] == split]
        if wanted:
            pool = ns["split_pool"](corpus, docs, split)
            vectors = embedder.encode([d["text"] for d in pool], normalize_embeddings=True).astype("float32")
            retrieve = ns["make_retriever"](pool, encode_query, vectors, "hybrid_rrf")
            rows += [ns["build_row"](s, retrieve, count_bge) for s in wanted]
    return rows


def cmd_inputs(ns):
    docs, embedder, failed = read(DATA / "m3_product_docs.json"), load_embedder(), 0
    for source, target in (("m3_scenarios.json", "m3_rows.json"), ("m3_trial_scenarios.json", "m3_trial_rows.json")):
        scenarios = read(DATA / source)
        ns["check_inputs"](docs, scenarios)
        rows = build_rows(ns, scenarios, docs, embedder)
        problems = ns["coverage_problems"](rows, docs)
        failed += len(problems)
        shared = [r["id"] for r in rows if r["split"] == "test"
                  and {"spec_kettle", "spec_toaster", "spec_blender", "auth_parts_catalog",
                       "auth_service_bulletin_sb07"} & set(r["evidence_ids"])]
        print(f"{source}: {len(rows)} rows · trimmed {sum(r['n_trimmed'] > 0 for r in rows)} · "
              f"test rows holding a kettle, toaster or blender document {len(shared)} · "
              f"coverage problems: {len(problems)}")
        by_id = {r["id"]: r for r in rows}
        for rid in problems:
            print(f"  {rid}: needs {by_id[rid]['key_docs'] or 'an own document'}, found {by_id[rid]['evidence_ids']} "
                  f"(trimmed {by_id[rid]['n_trimmed']})")
        write(DATA / target, rows)
    if failed:
        raise SystemExit(f"{failed} covered notes lack their evidence: reword them and log it")


COMMANDS = {"inputs": cmd_inputs}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=COMMANDS)
    args = parser.parse_args()
    os.chdir(ROOT)
    COMMANDS[args.command](notebook_namespace())


if __name__ == "__main__":
    main()
