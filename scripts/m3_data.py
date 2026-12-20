"""Run 1 (local): build the Stage 3 dataset with the notebook's own cells, before any training.

Reads the authored inputs in data/ and the Module 2 corpus in evidence/rag_gold_v1.json. Run from anywhere:
    uv run --no-project --python 3.12 --with sentence-transformers==6.2.0 --with nbformat==5.11.1 \\
        python3 -I scripts/m3_data.py <subcommand>

Subcommands:
    inputs    check the authored files, retrieve evidence, report coverage problems, write data/m3_rows.json
    trial     ask the teacher for the 10 trial reports, check them, write data/m3_trial_reports_<version>.md
    generate  ask the teacher for all 296 reports, once each; rerun after an interruption to resume

trial and generate need the teacher running at TEACHER_URL (llama-server on this machine).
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
         "# M3-PURE: setup", "# M3-PURE: rules", "# M3-PURE: inputs",
         "# M3-PURE: teacher", "# M3-PURE: checks"]
TEACHER_URL = "http://127.0.0.1:8081"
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


def qwen_counter(ns):
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(ns["BASE_ID"], revision=ns["BASE_REVISION"])
    return lambda text: len(tokenizer(text)["input_ids"])


def generate_reports(rows, path, call):
    """One teacher report per row, saved as each finishes. Rows already in the file are never asked again."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            break  # the last line was cut off by an interruption: ask for that report again
        done[record["id"]] = record
    with path.open("w", encoding="utf-8") as f:
        for record in done.values():
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        f.flush()
        for i, row in enumerate(rows, 1):
            if row["id"] not in done:
                done[row["id"]] = {"id": row["id"], **call(row)}
                f.write(json.dumps(done[row["id"]], ensure_ascii=False) + "\n")
                f.flush()
                print(f"{i}/{len(rows)} {row['id']}", flush=True)
    return [done[row["id"]] for row in rows]


def ask_teacher(ns, rows, name):
    """The file name carries the prompt's hash, so reports from two prompt versions can never mix."""
    prompt_hash = ns["stable_hash"](ns["teacher_request"](ns["teacher_messages"]("")))[:8]
    path = DATA / "work" / f"{name}_{ns['PROMPT_VERSION']}_{prompt_hash}.jsonl"
    return generate_reports(rows, path, lambda r: ns["call_teacher"](TEACHER_URL, ns["teacher_messages"](r["input"])))


def cmd_trial(ns):
    rows = read(DATA / "m3_trial_rows.json")
    records, count_qwen, parts, passed = ask_teacher(ns, rows, "trial"), qwen_counter(ns), [], 0
    for row, record in zip(rows, records):
        reasons = ns["check_report"](record["text"], row, count_qwen, record["finish_reason"])
        passed += not reasons
        print(f"{row['id']} ({row['case']}): {'pass' if not reasons else ', '.join(reasons)} · "
              f"{count_qwen(record['text'])} tokens")
        parts.append(f"# {row['id']} · {'passes the checks' if not reasons else 'FAILS: ' + ', '.join(reasons)}\n\n"
                     f"**Note:** {row['note']}\n\n**Evidence given:**\n\n{row['evidence']}\n\n"
                     f"**Teacher's report:**\n\n{record['text']}\n")
    print(f"{ns['PROMPT_VERSION']}: {passed} of {len(rows)} pass the automatic checks")
    (DATA / f"m3_trial_reports_{ns['PROMPT_VERSION']}.md").write_text("\n---\n\n".join(parts), encoding="utf-8")


def cmd_generate(ns):
    rows = read(DATA / "m3_rows.json")
    print(f"{len(ask_teacher(ns, rows, 'teacher'))} of {len(rows)} reports saved")


COMMANDS = {"inputs": cmd_inputs, "trial": cmd_trial, "generate": cmd_generate}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=COMMANDS)
    args = parser.parse_args()
    os.chdir(ROOT)
    COMMANDS[args.command](notebook_namespace())


if __name__ == "__main__":
    main()
