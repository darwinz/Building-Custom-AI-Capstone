"""CPU dry run of the Stage 2 run-2 path (code check only; outputs are not evidence)."""
import json, os, sys, time
R = "/Volumes/Tukar/Code/ai-certifications/SarasAI-Masters-AI-Eng/Building-Custom-AI-Capstone"
sys.path.insert(0, R)
import risklens_support
os.chdir(sys.argv[1])
nb = json.load(open(f"{R}/capstone_starter.ipynb", encoding="utf-8"))
code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
def cell(start):
    hits = [s for s in code if s.startswith(start)]; assert len(hits) == 1, start; return hits[0]
import numpy as np, torch
from huggingface_hub import model_info
from transformers import AutoTokenizer, AutoModelForCausalLM
from sentence_transformers import SentenceTransformer
import faiss
ns = dict(vars(risklens_support)); ns.update(np=np, torch=torch, model_info=model_info, faiss=faiss,
    AutoTokenizer=AutoTokenizer, AutoModelForCausalLM=AutoModelForCausalLM, DTYPE=torch.float32)
ns["EMBEDDER_ID"] = "BAAI/bge-small-en-v1.5"; ns["EMBEDDER_REVISION"] = model_info(ns["EMBEDDER_ID"]).sha
ns["embedder"] = SentenceTransformer(ns["EMBEDDER_ID"], revision=ns["EMBEDDER_REVISION"], device="cpu")
ns["BGE_PREFIX"] = "Represent this sentence for searching relevant passages: "
run = lambda src, name: exec(compile(src, name, "exec"), ns)
run(cell("def build_index("), "build_index")
for start in ["# ⚙️ GIVEN · CAPSTONE_DOCS", "# M2-PURE: setup", "def load_reviews(", "# M2-PURE: corpus",
              "# M2-PURE: questions", "# M2-PURE: freeze", "# D2.1 · Load the reviews", "_ix_v0 = None",
              "baseline_index, baseline_vectors", "# M2-PURE: bm25", "# M2-PURE: fusion", "# M2-PURE: retriever",
              "# M2-PURE: decision", "# D2.3 · Build both arms", "# M2-PURE: prompt"]:
    run(cell(start), start)
gen = cell("# D2.4 · Generator").replace('"Qwen/Qwen2.5-1.5B-Instruct"', '"Qwen/Qwen2.5-7B-Instruct"').replace('device_map={"": 0}', 'device_map={"": "mps"}')
ns["DTYPE"] = torch.float16
run(gen, "generator (7B, MPS fp16)")
run(cell("# D2.4 · rag_answer"), "rag_answer")

run('\nPROMPT_RULES["p3"] = [\n    "Answer only from the context above.",\n    "Reviews describe individual customers\' experiences with other brands\' products; they are not RiskLens policy.",\n    f"If the context does not contain the answer, reply with exactly this sentence and nothing else: {REFUSAL_SENTENCE}",\n    "Otherwise, end every sentence of your answer with the ID of the passage it comes from, in square brackets, "\n    "one ID per bracket. The IDs you may cite are: {ids}.",\n]\n', "p3 rules")
run('\n_EX_HITS = [{"source": "spec_fan", "kind": "doc", "text": "FN-10 desk fan. Three speeds. Warranty 12 months."},\n            {"source": "review_900", "kind": "review", "text": "My old fan rattled at high speed, so I replaced it."}]\ndef chat_inputs(prompt):\n    msgs = []\n    for q, a in [("How many speeds does the FN-10 fan have?", "The FN-10 fan has three speeds [spec_fan]."),\n                 ("What color is the FN-10 fan?", REFUSAL_SENTENCE)]:\n        msgs += [{"role": "user", "content": build_rag_prompt(q, _EX_HITS, RAG_PROMPT_VERSION)},\n                 {"role": "assistant", "content": a}]\n    msgs.append({"role": "user", "content": prompt})\n    return gen_tokenizer.apply_chat_template(msgs, add_generation_prompt=True, tokenize=True, return_dict=True,\n                                             return_tensors="pt").to(gen_model.device)\n', "example turns")
for v in ("p3",):
    ns["RAG_PROMPT_VERSION"] = v
    t = time.time(); run(cell("# D2.4 · Dev answers"), "dev answers " + v); print(f"[dev answers {v} {time.time()-t:.1f}s]")


print("ADVERSARIAL ok:", ns["ADVERSARIAL"] == json.load(open("evidence/refusal_cases_v1.json"))["payload"])
