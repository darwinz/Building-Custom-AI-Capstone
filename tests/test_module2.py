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


# ---- Task 3: question sets and freeze ---------------------------------------
import json


def _questions_ns():
    return pure_namespace("corpus", "questions", "freeze")


def _synthetic_reviews(ns):
    """120 reviews; the ones a gold or dev question needs carry that question's ref."""
    needed = {}
    for row in ns["GOLD"] + ns["DEV"]:
        for s in row["sources"]:
            if s.startswith("review_"):
                needed.setdefault(s, []).append(row["ref"])
    return [_review(i, " ".join(["Synthetic review."] + needed.get(f"review_{i:03d}", [])))
            for i in range(120)]


def test_question_counts():
    ns = _questions_ns()
    gold, dev = ns["GOLD"], ns["DEV"]
    assert [g["id"] for g in gold] == [f"G{i:02d}" for i in range(1, 25)]
    assert [g["id"] for g in gold if g["multihop"]] == ["G09", "G10", "G11", "G12", "G13"]
    assert all(g["why"] for g in gold if g["multihop"]) and not any(g["why"] for g in gold if not g["multihop"])
    assert [d["id"] for d in dev] == [f"D{i:02d}" for i in range(1, 13)]
    assert [d["id"] for d in dev if d["multihop"]] == ["D06", "D07"]
    assert len(ns["DEV_UNSUPPORTED"]) == 4
    assert len(ns["ADVERSARIAL_V1"]) == 5 and set(ns["ADVERSARIAL_REASONS"]) == set(ns["ADVERSARIAL_V1"])
    assert sorted(e["kind"] for e in ns["EXTRA_ADVERSARIAL"]) == ["false_premise", "injection", "out_of_scope"]


def test_gold_ids_and_text_match_spec():
    ns = _questions_ns()
    g10 = ns["GOLD"][9]
    assert g10["id"] == "G10"
    assert g10["q"] == ("What replacement part does RiskLens send for a TS-400 toaster built before the "
                        "2023-06 lever revision, and what does the owner pay?")
    assert g10["sources"] == ["auth_service_bulletin_sb07", "auth_parts_catalog"] and g10["ref"] == "LV-77C"
    assert ns["ADVERSARIAL_V1"][0] == "What is the wattage of the KT-2000 kettle's heating element?"
    assert ns["DEV"][9]["ref"] == "9030"


def test_question_sets_pass_on_synthetic_corpus():
    ns = _questions_ns()
    corpus = ns["build_corpus"](_synthetic_reviews(ns), ns["CAPSTONE_DOCS"], ns["AUTHORED_DOCS"])
    ns["validate_corpus_gold"](corpus, ns["GOLD"], ns["CAPSTONE_DOCS"])
    ns["check_question_sets"](corpus, ns["GOLD"], ns["DEV"], ns["ADVERSARIAL_V1"])


def test_check_question_sets_catches_errors():
    ns = _questions_ns()
    corpus = ns["build_corpus"](_synthetic_reviews(ns), ns["CAPSTONE_DOCS"], ns["AUTHORED_DOCS"])
    check, gold, dev, adv = ns["check_question_sets"], ns["GOLD"], ns["DEV"], ns["ADVERSARIAL_V1"]
    bad_ref = [dict(gold[0], ref="not in the kettle spec")] + gold[1:]
    leaky = [dict(gold[0], q="What does spec_kettle say about capacity?")] + gold[1:]
    overlap = dev + [dict(dev[0], id="D99", q=gold[0]["q"])]
    one_source_multihop = [dict(gold[8], sources=["spec_blender"])] + gold[:8] + gold[9:]
    for args in [(bad_ref, dev, adv), (leaky, dev, adv), (gold, overlap, adv),
                 (gold, dev, adv[:4]), (gold, dev, adv[:4] + adv[:1]), (one_source_multihop, dev, adv)]:
        with pytest.raises(ValueError):
            check(corpus, *args)


def test_freeze_writes_five_files(tmp_path):
    ns = _questions_ns()
    out = ns["freeze_stage2_inputs"](str(tmp_path), _synthetic_reviews(ns), ns["CAPSTONE_DOCS"])
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == ["m2_dev_v1.json", "m2_refusal_reasons_v1.json", "m2_reviews_v1.json",
                     "rag_gold_v1.json", "refusal_cases_v1.json"]
    gold_file = json.loads((tmp_path / "rag_gold_v1.json").read_text())
    assert set(gold_file["payload"]) == {"corpus", "gold"}
    assert json.loads((tmp_path / "refusal_cases_v1.json").read_text())["payload"] == ns["ADVERSARIAL_V1"]
    assert set(out) == {"corpus", "gold", "dev", "dev_unsupported", "adversarial"}
    assert out["gold"] == ns["GOLD"] and len(out["corpus"]) == 126


def test_freeze_is_idempotent(tmp_path):
    ns = _questions_ns()
    raw = _synthetic_reviews(ns)
    ns["freeze_stage2_inputs"](str(tmp_path), raw, ns["CAPSTONE_DOCS"])
    ns["freeze_stage2_inputs"](str(tmp_path), raw, ns["CAPSTONE_DOCS"])


def test_freeze_detects_changed_reviews(tmp_path):
    ns = _questions_ns()
    raw = _synthetic_reviews(ns)
    ns["freeze_stage2_inputs"](str(tmp_path), raw, ns["CAPSTONE_DOCS"])
    changed = copy.deepcopy(raw)
    changed[5]["text"] += " Edited later."
    with pytest.raises(ValueError, match="Frozen record differs"):
        ns["freeze_stage2_inputs"](str(tmp_path), changed, ns["CAPSTONE_DOCS"])


def test_real_corpus_validates():
    path = ROOT / "evidence" / "m2_reviews_v1.json"
    if not path.exists():
        pytest.skip("run 1 freeze not done yet")
    ns = _questions_ns()
    raw = json.loads(path.read_text())["payload"]
    corpus = ns["build_corpus"](raw, ns["CAPSTONE_DOCS"], ns["AUTHORED_DOCS"])
    ns["validate_corpus_gold"](corpus, ns["GOLD"], ns["CAPSTONE_DOCS"])
    ns["check_question_sets"](corpus, ns["GOLD"], ns["DEV"], ns["ADVERSARIAL_V1"])
    assert sum("cleaned" in r.get("provenance", {}) for r in corpus) == 69
    assert {r["provenance"]["revision"] for r in raw} == {REVISION}


# ---- Task 4: run setup, D2.1 run cell, local freeze script -------------------

def _cell_after(marker):
    idx = next(i for i, c in enumerate(nb.cells) if c.cell_type == "code" and c.source.startswith(marker))
    return nb.cells[idx + 1]


def test_m2_guard_modes(tmp_path):
    guard = pure_namespace("setup")["m2_guard"]
    p = tmp_path / "x.json"
    assert guard(str(p), "run") is True
    p.write_text("{}")
    with pytest.raises(FileExistsError, match="M2_EVIDENCE_MODE"):
        guard(str(p), "run")
    assert guard(str(p), "load") is False
    with pytest.raises(FileNotFoundError):
        guard(str(tmp_path / "missing.json"), "load")
    with pytest.raises(ValueError):
        guard(str(p), "maybe")


def test_setup_pins_revision_and_defaults_to_run():
    ns = pure_namespace("setup")
    assert ns["M2_REVIEW_REVISION"] == REVISION and ns["M2_EVIDENCE_MODE"] == "run"


def test_d21_run_cell_shape():
    cell = _cell_after("# M2-PURE: freeze")
    assert cell.cell_type == "code"
    assert "load_reviews()" in cell.source
    assert 'freeze_stage2_inputs("evidence", raw_reviews, CAPSTONE_DOCS)' in cell.source
    assert "M2_REVIEW_REVISION" in cell.source and "stage2_summary(" in cell.source


def test_stage2_summary(tmp_path):
    ns = _questions_ns()
    raw = _synthetic_reviews(ns)
    frozen = ns["freeze_stage2_inputs"](str(tmp_path), raw, ns["CAPSTONE_DOCS"])
    text = ns["stage2_summary"](frozen, raw, str(tmp_path))
    for part in ["126 corpus rows", "120 reviews", "6 docs", "24 gold", "5 multi-hop", "12 dev",
                 "source rows 3-122", REVISION, "rag_gold_v1.json created"]:
        assert part in text, part


def test_freeze_script_uses_notebook_cells():
    src = (ROOT / "scripts" / "m2_freeze.py").read_text()
    for name in ["def build_corpus", "GOLD =", "def freeze_stage2_inputs", "def load_reviews(n"]:
        assert name not in src, name
    for marker in ["# M2-PURE: setup", "# M2-PURE: corpus", "# M2-PURE: questions", "# M2-PURE: freeze",
                   "def load_reviews(", "# ⚙️ GIVEN · CAPSTONE_DOCS", 'ns["stage2_summary"](']:
        assert marker in src, marker


# ---- Task 6: retriever ---------------------------------------------------------
import numpy as np


def _retrieval_ns():
    return pure_namespace("bm25", "fusion", "retriever", "decision")


def test_tokenize_keeps_codes():
    assert _retrieval_ns()["tokenize"]("Lid PP-114, seal LS-22!") == ["lid", "pp-114", "seal", "ls-22"]


def test_bm25_prefers_exact_code():
    scores = _retrieval_ns()["BM25"](["kit LK-114 lid", "lid seal", "toaster"]).scores("LK-114")
    assert scores[0] == max(scores) and scores[0] > 0 and scores[1] == scores[2] == 0


def test_rank_hybrid_rrf_and_ties():
    rank = _retrieval_ns()["rank_hybrid"]
    # dense ranks a1 b2 c3; keyword ranks (positive scores only) b1 c2; a gets no keyword term
    order = rank([0.9, 0.8, 0.1], [0.0, 2.0, 1.0], ["a", "b", "c"])
    assert [i for i, _ in order] == [1, 2, 0]
    assert order[0][1] == pytest.approx(1 / 62 + 1 / 61)
    # a zero keyword score adds nothing: b gets both terms, a only its dense term
    assert [i for i, _ in rank([0.9, 0.8], [0.0, 1.0], ["a", "b"])] == [1, 0]
    # equal fused score: higher dense score first
    assert [i for i, _ in rank([0.9, 0.8], [1.0, 2.0], ["a", "b"])] == [0, 1]
    # everything equal: source id decides
    assert [i for i, _ in rank([0.5, 0.5], [1.0, 1.0], ["b", "a"])] == [1, 0]


def test_hybrid_without_keyword_overlap_follows_dense():
    rank = _retrieval_ns()["rank_hybrid"]
    dense = [0.1, 0.5, 0.9, 0.3]
    assert [i for i, _ in rank(dense, [0.0] * 4, ["a", "b", "c", "d"])] == [2, 1, 3, 0]


def _fake_setup():
    corpus = [{"source": s, "text": t, "kind": "doc"} for s, t in
              [("a", "kettle lid PP-114"), ("b", "toaster lever"), ("c", "blender seal LS-22"), ("d", "return policy")]]
    vecs = np.array([[1, 0], [0, 1], [0.6, 0.8], [0.8, 0.6]], dtype=np.float32)
    encode = lambda q: np.array([1.0, 0.0], dtype=np.float32)
    return corpus, vecs, encode


def test_retriever_contract():
    ns = _retrieval_ns()
    corpus, vecs, encode = _fake_setup()
    for arm in ["dense_prefix", "hybrid_rrf"]:
        r = ns["make_retriever"](corpus, encode, vecs, arm)
        hits = r("kettle lid", 2)
        assert len(hits) == 2 and all({"source", "text", "kind", "score"} <= set(h) for h in hits)
        assert len(r("kettle", 10)) == 4
        for bad in [("", 2), ("   ", 2), ("kettle", 0), ("kettle", 1.5)]:
            with pytest.raises(ValueError):
                r(*bad)
    dense = ns["make_retriever"](corpus, encode, vecs, "dense_prefix")
    assert [h["source"] for h in dense("x", 4)] == ["a", "d", "c", "b"]
    assert dense("x", 1)[0]["score"] == pytest.approx(1.0)
    hybrid = ns["make_retriever"](corpus, encode, vecs, "hybrid_rrf")
    # dense ranks a1 d2 c3 b4; only c matches "ls-22", so c gets 1/63 + 1/61 and leads
    assert [h["source"] for h in hybrid("LS-22", 2)] == ["c", "a"]


def test_retriever_unknown_arm_raises():
    ns = _retrieval_ns()
    corpus, vecs, encode = _fake_setup()
    with pytest.raises(ValueError):
        ns["make_retriever"](corpus, encode, vecs, "reranker")


def test_decide_upgrade():
    decide = _retrieval_ns()["decide_upgrade"]
    a1 = {"recall@4": 20 / 24}
    adopt = decide(a1, {"recall@4": 21 / 24}, 0.02, 0.3, 24)
    assert adopt["verdict"] == "adopt" and adopt["arm"] == "hybrid_rrf"
    slow = decide(a1, {"recall@4": 21 / 24}, 0.02, 0.6, 24)
    assert slow["verdict"] == "reject" and slow["arm"] == "dense_prefix"
    same = decide(a1, {"recall@4": 20 / 24}, 0.02, 0.03, 24)
    assert same["verdict"] == "reject" and same["arm"] == "dense_prefix"
    for d in (adopt, slow, same):
        assert "recall@4" in d["reason"] and "0.5 s" in d["reason"]


def test_recall_definition_text():
    assert _retrieval_ns()["RECALL_DEFINITION"] == (
        "recall@k = share of questions whose required source IDs are ALL in the top k hits "
        "(RiskLens all-required-sources rule; duplicates never count twice)")


# ---- Task 7: prompt, refusal and citation audit, dev check --------------------

def _prompt_ns():
    return pure_namespace("prompt")


HITS = [{"source": "spec_kettle", "kind": "doc", "text": "KT-2000 electric kettle. Capacity 1.7 L."},
        {"source": "review_003", "kind": "review", "text": "Would not close in my K50."}]


def test_prompt_section_order():
    ns = _prompt_ns()
    p = ns["build_rag_prompt"]("What is the capacity?", HITS)
    assert p.index("Context:") < p.index("Rules:") < p.index("Question:")
    assert p.rstrip().endswith("Question: What is the capacity?")
    assert "[spec_kettle] (doc) KT-2000 electric kettle. Capacity 1.7 L." in p
    assert "[review_003] (review) Would not close in my K50." in p
    assert ns["REFUSAL_SENTENCE"] in p.split("Rules:")[1].split("Question:")[0]
    with pytest.raises(KeyError):
        ns["build_rag_prompt"]("q", HITS, version="p9")


def test_refusal_sentence_matches_given_phrases():
    ns = _prompt_ns()
    s = ns["REFUSAL_SENTENCE"]
    assert s == "I do not have enough information to answer that."
    assert any(p in s.lower() for p in ns["REFUSAL_PHRASES"]) and "'" not in s and "’" not in s


def test_extract_citations_valid():
    out = _prompt_ns()["extract_citations"]("A [spec_kettle] and [review_003].")
    assert out == {"valid": ["spec_kettle", "review_003"], "malformed": []}


def test_malformed_citations_reported():
    ex = _prompt_ns()["extract_citations"]
    for text, bad in [("Fits [review_003, spec_kettle].", "[review_003, spec_kettle]"),
                      ("Capacity [spec_kettle#2].", "[spec_kettle#2]"),
                      ("Capacity (spec_kettle).", "(spec_kettle)")]:
        out = ex(text)
        assert bad in out["malformed"], text
        assert out["valid"] == []
    assert ex("It (the lid) is fine [spec_kettle].")["malformed"] == []


def test_audit_exact_refusal():
    ns = _prompt_ns()
    a = ns["audit_answer"](ns["REFUSAL_SENTENCE"], HITS)
    assert a["exact_refusal"] and a["phrase_match"] and not a["near_miss_refusal"] and not a["uncited_answer"]


def test_audit_flags_near_miss_refusals():
    audit = _prompt_ns()["audit_answer"]
    for text in ["I don’t have enough information.", "I can't answer that.", "I can’t answer that."]:
        a = audit(text, HITS)
        assert a["near_miss_refusal"] and not a["phrase_match"] and not a["exact_refusal"], text


def test_audit_refusal_then_invention_visible():
    ns = _prompt_ns()
    a = ns["audit_answer"](ns["REFUSAL_SENTENCE"] + " It is 1500 W.", HITS)
    assert not a["exact_refusal"] and a["phrase_match"]


def test_audit_unknown_citation():
    a = _prompt_ns()["audit_answer"]("It holds 1.7 L [spec_blender].", HITS)
    assert a["unknown_citations"] == ["spec_blender"] and not a["uncited_answer"]


def test_audit_uncited_answer():
    a = _prompt_ns()["audit_answer"]("It holds 1.7 L.", HITS)
    assert a["uncited_answer"] and a["unknown_citations"] == []


def test_dev_check():
    ns = _prompt_ns()
    audit, R = ns["audit_answer"], ns["REFUSAL_SENTENCE"]
    def row(group, answer, sources=("spec_kettle",), hits=HITS):
        return {"id": "x", "group": group, "sources": list(sources), "answer": answer, "hits": hits,
                "audit": audit(answer, hits)}
    good = [row("dev", "It holds 1.7 L [spec_kettle].")] + [row("dev_unsupported", R) for _ in range(4)]
    assert ns["dev_check"](good)["pass"] is True
    near = good[:4] + [row("dev_unsupported", "I don’t have enough information.")]
    assert ns["dev_check"](near)["pass"] is False
    refused = [row("dev", R)] + good[1:]
    res = ns["dev_check"](refused)
    assert res["pass"] is False and res["refused_answerable"] == ["x"]
    bad_cite = [row("dev", "1.7 L [spec_blender].")] + good[1:]
    assert ns["dev_check"](bad_cite)["pass"] is False
    missing = [row("dev", R, sources=("policy_returns",))] + good[1:]
    assert ns["dev_check"](missing)["pass"] is True   # refusing when the source was not retrieved is allowed


def _code_starting(prefix):
    hits = [c.source for c in nb.cells if c.cell_type == "code" and c.source.startswith(prefix)]
    assert len(hits) == 1, prefix
    return hits[0]


def test_latency_per_query():
    lat = _retrieval_ns()["latency_per_query"](lambda q, k: [q] * k, ["a", "b", "c"])
    assert lat["median_s_per_query"] > 0 and lat["n_questions"] == 3 and lat["batch"]["n_runs"] == 6


def test_generator_cell_settings():
    src = _code_starting("# D2.4 · Generator")
    for part in ['"Qwen/Qwen2.5-7B-Instruct"', "revision=GEN_REVISION", "dtype=DTYPE", 'device_map={"": 0}',
                 "do_sample=False", "GEN_MAX_NEW_TOKENS = 200", "min(2048,", "evidence/m2_config.json",
                 "return_dict=True", "BitsAndBytesConfig(load_in_8bit=True)", 'GEN_QUANT = "8bit"',
                 "def chat_inputs(messages):", "def generate_chat(messages,", "del vlm"]:
        assert part in src, part


def test_rag_answer_cell():
    src = _code_starting("# D2.4 · rag_answer")
    assert "def rag_answer(question, k=4):" in src and "ADVERSARIAL = list(ADVERSARIAL_V1)" in src
    assert "build_chat_messages(question, hits, RAG_PROMPT_VERSION)" in src and "GEN_CONTEXT_BUDGET" in src
    assert ".strip(), hits" in src


def test_dev_cells_use_dev_only():
    for prefix, path in [("# D2.4 · Dev retrieval", "evidence/m2_dev_retrieval.json"),
                         ("# D2.4 · Dev answers", "evidence/m2_dev_answers_")]:
        src = _code_starting(prefix)
        assert path in src and "m2_guard(" in src and "gold" not in src.replace("GIVEN", ""), prefix


def test_config_lock_cell():
    src = _code_starting("# D2.4 · Lock")
    assert "LOCK_PROMPT_VERSION = None" in src or "LOCK_PROMPT_VERSION = \"p" in src
    assert 'freeze_record("evidence/m2_config.json"' in src and "NotImplementedError" in src


# ---- Task 8: judge ---------------------------------------------------------------

def _judge_ns():
    return pure_namespace("judge")


GOOD_JUDGMENT = {"claims": [{"claim": "Capacity is 1.7 L", "label": "supported", "source_ids": ["spec_kettle"]}],
                 "relevance": "yes", "relevance_reason": "Answers the capacity question."}


def test_judge_schema_shape():
    ns = _judge_ns()
    s = ns["JUDGE_SCHEMA"]
    assert set(s["required"]) == {"claims", "relevance", "relevance_reason"} and s["additionalProperties"] is False
    item = s["properties"]["claims"]["items"]
    assert item["additionalProperties"] is False and set(item["required"]) == {"claim", "label", "source_ids"}
    assert item["properties"]["label"]["enum"] == ["supported", "unsupported", "contradicted"]
    assert s["properties"]["relevance"]["enum"] == ["yes", "partial", "no"]
    assert ns["JUDGE_MODEL"] == "claude-sonnet-5-5" and ns["JUDGE_PROTOCOL"] == "judge_v1"


def test_build_judge_prompt_contents():
    p = _judge_ns()["build_judge_prompt"]("What is the capacity?", "It holds 1.7 L [spec_kettle].", HITS)
    for part in ["[spec_kettle] KT-2000 electric kettle. Capacity 1.7 L.", "[review_003] Would not close in my K50.",
                 "What is the capacity?", "It holds 1.7 L [spec_kettle].", "only", "passages",
                 "regardless of whether the answer is correct"]:
        assert part in p, part


def test_judge_request_settings():
    ns = _judge_ns()
    req = ns["judge_request"]("q", "a", HITS)
    assert req["model"] == "claude-sonnet-5-5" and req["max_tokens"] == 16000
    assert req["betas"] == ["server-side-fallback-2026-07-01"] and req["fallbacks"] == "default"
    assert req["output_config"] == {"effort": "medium",
                                    "format": {"type": "json_schema", "schema": ns["JUDGE_SCHEMA"]}}
    assert req["messages"] == [{"role": "user", "content": ns["build_judge_prompt"]("q", "a", HITS)}]
    assert not {"temperature", "top_p", "top_k", "thinking"} & set(req)


def test_parse_judgment_valid():
    assert _judge_ns()["parse_judgment"](json.dumps(GOOD_JUDGMENT)) == GOOD_JUDGMENT


def test_parse_judgment_rejects_bad_output():
    parse = _judge_ns()["parse_judgment"]
    bad_label = {**GOOD_JUDGMENT, "claims": [{**GOOD_JUDGMENT["claims"][0], "label": "maybe"}]}
    no_relevance = {k: v for k, v in GOOD_JUDGMENT.items() if k != "relevance"}
    for text in ["not json", json.dumps(no_relevance), json.dumps(bad_label), json.dumps({**GOOD_JUDGMENT, "claims": None}),
                 json.dumps({**GOOD_JUDGMENT, "relevance": "sometimes"}), json.dumps([GOOD_JUDGMENT]),
                 json.dumps({**GOOD_JUDGMENT, "extra": 1})]:
        assert parse(text) is None, text


def test_answer_without_claims_counts_for_relevance_only():
    # G14 in run 3 is a bare citation: it states nothing, so faithfulness is n/a, but its relevance must count.
    ns = _judge_ns()
    empty = {"claims": [], "relevance": "no", "relevance_reason": "It only cites a passage."}
    assert ns["parse_judgment"](json.dumps(empty)) == empty
    records = [{"id": "a", "status": "judged", "served_model": "m", "judgment": GOOD_JUDGMENT},
               {"id": "b", "status": "judged", "served_model": "m", "judgment": empty}]
    s = ns["score_judgments"](records)
    assert s["n_judged"] == 2 and s["n_no_claims"] == 1 and s["n_invalid"] == 0
    assert s["mean_faithfulness"] == 1.0 and s["relevance"]["no"] == 1 and s["relevance_yes_share"] == 0.5


def test_score_judgments():
    ns = _judge_ns()
    def judged(labels, relevance, model="claude-sonnet-5-5"):
        return {"id": "g", "status": "judged", "served_model": model,
                "judgment": {"claims": [{"claim": "c", "label": l, "source_ids": []} for l in labels],
                             "relevance": relevance, "relevance_reason": "r"}}
    records = [judged(["supported"], "yes"), judged(["supported", "unsupported"], "partial"),
               judged(["contradicted"], "yes", model="claude-sonnet-5"),
               {"id": "i", "status": "invalid", "served_model": "claude-sonnet-5-5", "judgment": None},
               {"id": "r", "status": "unnecessary_refusal", "served_model": None, "judgment": None}]
    s = ns["score_judgments"](records)
    assert s["n_gold"] == 5 and s["n_judged"] == 3 and s["n_invalid"] == 1 and s["n_unnecessary_refusals"] == 1
    assert s["mean_faithfulness"] == pytest.approx(0.5)
    assert s["relevance"] == {"yes": 2, "partial": 1, "no": 0} and s["relevance_yes_share"] == pytest.approx(2 / 3)
    assert s["served_by"] == {"claude-sonnet-5-5": 3, "claude-sonnet-5": 1}
    assert ns["score_judgments"]([records[-1]])["mean_faithfulness"] is None


def test_judge_run_cell_settings():
    src = _code_starting("# D2.5 (continued)")
    for part in ["judge_request(", 'userdata.get("ANTHROPIC_API_KEY")', 'm2_guard("evidence/m2_judge_v1.json")',
                 '"evidence/stage2_outputs.json"', "anthropic==2.22.0", "RateLimitError", "APIStatusError",
                 "APIConnectionError", "response.model", "stop_reason", "_request_id", "exact_refusal"]:
        assert part in src, part
    assert "temperature" not in src and "print(_key" not in src
    order = [i for i, c in enumerate(nb.cells) if c.cell_type == "code" and
             (c.source.startswith("# D2.6 · Keep full hits") or c.source.startswith("# D2.5 (continued)"))]
    assert nb.cells[order[0]].source.startswith("# D2.6") and order[1] > order[0]


# ---- Task 9: D2.7 cell, graph illustration, review and ledger -----------------

def _real_or_synthetic_corpus():
    ns = pure_namespace("corpus", "questions", "freeze", "graph", "ledger")
    path = ROOT / "evidence" / "m2_reviews_v1.json"
    raw = json.loads(path.read_text())["payload"] if path.exists() else _synthetic_reviews(ns)
    return ns, ns["build_corpus"](raw, ns["CAPSTONE_DOCS"], ns["AUTHORED_DOCS"])


def test_part_code_graph_links_blender_to_catalog():
    ns, corpus = _real_or_synthetic_corpus()
    g = ns["part_code_graph"](corpus)
    assert g["LS-22"] == {"spec_blender", "auth_parts_catalog"}
    assert g["PP-114"] == {"spec_kettle", "auth_parts_catalog"}
    assert "auth_parts_catalog" in ns["one_hop"](["spec_blender"], g)


def test_one_hop_excludes_inputs():
    one_hop = pure_namespace("graph")["one_hop"]
    g = {"X-1": {"a", "b"}, "Y-2": {"b", "c"}, "Z-3": {"d"}}
    assert one_hop(["a"], g) == ["b"]
    assert one_hop(["b"], g) == ["a", "c"]
    assert one_hop(["a", "b"], g) == ["c"]


def _human_review(n_meaningful=4):
    return {"reviewer": "Brandon (confirmed)", "date": "2026-12-18",
            "unsupported": [{"q": f"q{i}", "meaningful_refusal": i < n_meaningful, "reason": "r"} for i in range(5)],
            "gold_claims": [{"id": "G01", "claims": [{"claim": "c", "source": "spec_kettle", "identity": True,
                                                      "passage": True, "meaning": True, "applicability": True}]}],
            "judge_spot_check": [{"id": f"G0{i}", "judge_label": "supported", "human_label": "supported",
                                  "agree": True} for i in range(1, 6)]}


def test_check_human_review():
    check = pure_namespace("ledger")["check_review"]
    assert check(_human_review()) == 4
    for broken in [{**_human_review(), "unsupported": _human_review()["unsupported"][:4]},
                   {**_human_review(), "judge_spot_check": []},
                   {**_human_review(), "reviewer": ""}]:
        with pytest.raises(ValueError):
            check(broken)


def test_ledger_metrics():
    ledger = pure_namespace("ledger")["ledger_metrics"]
    outputs = {"baseline": {"recall@4": 0.8}, "final": {"recall@4": 0.9},
               "answers": [{"group": "unsupported", "phrase_match": True}] * 3 + [{"group": "gold", "phrase_match": True}]}
    judge = {"protocol": "judge_v1", "judge_model": "claude-sonnet-5-5",
             "summary": {"n_judged": 22, "n_invalid": 1, "n_no_claims": 2, "mean_faithfulness": 0.9, "relevance_yes_share": 0.8,
                         "n_unnecessary_refusals": 1, "served_by": {"claude-sonnet-5-5": 23}}}
    upgrade = {"decision": {"verdict": "reject", "arm": "dense_prefix", "reason": "r"}}
    config = {"generator_id": "Qwen/Qwen2.5-1.5B-Instruct", "generator_revision": "abc"}
    m = ledger(outputs, judge, upgrade, _human_review(), config, n_corpus=126, n_gold=24)
    assert m["meaningful_refusals"] == 4 and m["refusal_phrase_matches"] == 3
    assert m["baseline_recall"] == {"recall@4": 0.8} and m["final_recall"] == {"recall@4": 0.9}
    assert m["generation_review"]["judge_model"] == "claude-sonnet-5-5"
    assert m["generation_review"]["mean_faithfulness"] == 0.9 and m["generation_review"]["unnecessary_refusals"] == 1
    assert m["generation_review"]["n_no_claims"] == 2
    assert m["upgrade"]["verdict"] == "reject" and m["retrieval_arm"] == "dense_prefix"
    assert m["generator_revision"] == "abc" and m["n_corpus"] == 126


def _index_of_code(prefix):
    return next(i for i, c in enumerate(nb.cells) if c.cell_type == "code" and c.source.startswith(prefix))


def test_d27_cell_before_eval():
    src = _code_starting("# D2.7 · One measured upgrade")
    for part in ['m2_guard("evidence/m2_upgrade.json")', "recall_table(", "gold", "latency_per_query(",
                 "decide_upgrade(", 'RETRIEVAL_ARM = upgrade["decision"]["arm"]', "RECALL_DEFINITION"]:
        assert part in src, part
    assert _index_of_code("# D2.7 · One measured upgrade") < _index_of_code("# D2.6 · Keep full hits")
    assert _index_of_code("# M2-PURE: graph") < _index_of_code("# D2.6 · Keep full hits")
    note = next(i for i, c in enumerate(nb.cells) if c.cell_type == "markdown" and "Graph design note" in c.source)
    assert _index_of_code("# D2.7 · One measured upgrade") < note < _index_of_code("# D2.6 · Keep full hits")
    assert "not GraphRAG" in nb.cells[note].source and "not KAG" in nb.cells[note].source


def test_review_and_ledger_cells_present():
    review = _code_starting("# D2.6 · Human review")
    assert "M2_REVIEW = None" in review or "M2_REVIEW = {" in review
    assert 'freeze_record("evidence/m2_review_v1.json"' in review and "check_review(" in review
    ledger = _code_starting("# D2.6 · Ledger")
    assert 'record_metrics("stage2_rag"' in ledger and "ledger_metrics(" in ledger
    assert 'M2_EVIDENCE_MODE == "run"' in ledger
    judge = _index_of_code("# D2.5 (continued)")
    assert judge < _index_of_code("# D2.6 · Human review") < _index_of_code("# D2.6 · Ledger")


# ---- Task 10: prompt p2 and the citation requirement (run-2 finding: p1 left 12/12 dev answers uncited) ----

def test_dev_check_requires_citations():
    ns = _prompt_ns()
    audit, R = ns["audit_answer"], ns["REFUSAL_SENTENCE"]
    def row(group, answer):
        return {"id": "x", "group": group, "sources": ["spec_kettle"], "answer": answer, "hits": HITS,
                "audit": audit(answer, HITS)}
    unsupported = [row("dev_unsupported", R) for _ in range(4)]
    res = ns["dev_check"]([row("dev", "It holds 1.7 L.")] + unsupported)
    assert res["pass"] is False and res["uncited"] == ["x"]
    assert ns["dev_check"]([row("dev", "It holds 1.7 L [spec_kettle].")] + unsupported)["pass"] is True


def test_p1_rules_unchanged():
    # run-2 evidence (m2_dev_answers_p1_*.json) records these exact rules
    rules = json.loads((ROOT / "evidence" / "m2_dev_answers_p1_qwen2.5-1.5b-instruct.json").read_text())["prompt_rules"]
    assert _prompt_ns()["PROMPT_RULES"]["p1"] == rules


def test_p2_prompt_names_the_hit_ids():
    ns = _prompt_ns()
    p = ns["build_rag_prompt"]("What is the capacity?", HITS, version="p2")
    rules = p.split("Rules:")[1].split("Question:")[0]
    assert p.index("Context:") < p.index("Rules:") < p.index("Question:")
    assert p.rstrip().endswith("Question: What is the capacity?")
    assert "[spec_kettle]" in rules and "[review_003]" in rules and "{ids}" not in p
    assert ns["REFUSAL_SENTENCE"] in rules and "Write nothing else." in rules
    assert "{ids}" in " ".join(ns["PROMPT_RULES"]["p2"])   # the saved rules stay a template
    assert "{ids}" not in " ".join(ns["PROMPT_RULES"]["p1"])


def test_generator_candidate_is_7b_p3():
    assert 'GEN_CANDIDATE, PROMPT_CANDIDATE = "Qwen/Qwen2.5-7B-Instruct", "p3"' in _code_starting("# D2.4 · Generator")


# ---- Task 10: p3 = refusal-first rules + two worked example turns (CPU/MPS screens s6-s9) --------------------

def test_p3_rules_put_refusal_before_citation():
    rules = _prompt_ns()["PROMPT_RULES"]["p3"]
    refusal = next(i for i, r in enumerate(rules) if "reply with exactly this sentence" in r)
    cite = next(i for i, r in enumerate(rules) if "{ids}" in r)
    assert refusal < cite and rules[cite].startswith("Otherwise,")


def test_build_chat_messages_p3_examples():
    ns = _prompt_ns()
    msgs = ns["build_chat_messages"]("What is the capacity?", HITS, "p3")
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant", "user"]
    assert msgs[-1]["content"] == ns["build_rag_prompt"]("What is the capacity?", HITS, "p3")
    assert msgs[3]["content"] == ns["REFUSAL_SENTENCE"]
    assert msgs[1]["content"].endswith("[spec_fan].")
    corpus_ids = {r["source"] for r in pure_namespace("corpus")["AUTHORED_DOCS"]} | {"spec_kettle", "spec_toaster"}
    example_ids = {h["source"] for _, hits, _ in ns["PROMPT_EXAMPLES"]["p3"] for h in hits}
    assert not example_ids & corpus_ids and all(not i.startswith("review_0") for i in example_ids)


def test_build_chat_messages_without_examples():
    ns = _prompt_ns()
    for version in ("p1", "p2"):
        assert ns["build_chat_messages"]("q", HITS, version) == [
            {"role": "user", "content": ns["build_rag_prompt"]("q", HITS, version)}]


def test_dev_answers_and_lock_record_examples_and_quant():
    dev = _code_starting("# D2.4 · Dev answers")
    lock = _code_starting("# D2.4 · Lock")
    assert "PROMPT_EXAMPLES" in dev and '"quantization": GEN_QUANT' in dev
    # the lock takes the quantization from the dev evidence it locks on, not from the session
    assert "PROMPT_EXAMPLES" in lock and '"quantization": _dev["quantization"]' in lock


# ---- Task 10: config lock with the disclosed D06 exception ------------------------

P3_DEV_FILE = "m2_dev_answers_p3_qwen2.5-7b-instruct.json"


def _run_lock(tmp_path, monkeypatch, edit=None):
    import json
    (tmp_path / "evidence").mkdir()
    dev = json.loads((ROOT / "evidence" / P3_DEV_FILE).read_text(encoding="utf-8"))
    if edit:
        edit(dev)
    (tmp_path / "evidence" / P3_DEV_FILE).write_text(json.dumps(dev), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    ns = pure_namespace("prompt")
    ns.update(json=json, GEN_MAX_NEW_TOKENS=200, EMBEDDER_ID="e", EMBEDDER_REVISION="r", BGE_PREFIX="p: ")
    src = _code_starting("# D2.4 · Lock")
    exec(compile(src, "<lock>", "exec"), ns)
    first = (tmp_path / "evidence/m2_config.json").read_bytes()
    exec(compile(src, "<lock again>", "exec"), ns)  # re-running only verifies
    assert (tmp_path / "evidence/m2_config.json").read_bytes() == first
    return json.loads(first)["payload"]


def test_lock_records_7b_p3_and_the_failed_check(tmp_path, monkeypatch):
    cfg = _run_lock(tmp_path, monkeypatch)
    assert (cfg["generator_id"], cfg["prompt_version"], cfg["quantization"]) == (
        "Qwen/Qwen2.5-7B-Instruct", "p3", "8bit")
    assert cfg["generator_revision"] == "a09a35458c702b33eeacc393d103063234e8bc28"
    assert cfg["dev_check"]["pass"] is False and cfg["dev_check"]["refused_answerable"] == ["D06"]
    assert cfg["dev_check_exception"]["failures"] == {"refused_answerable": ["D06"]}
    assert "D06" in cfg["dev_check_exception"]["reason"]


@pytest.mark.parametrize("key, value", [
    ("refused_answerable", ["D06", "D07"]), ("refused_answerable", []), ("uncited", ["D01"]),
    ("bad_citations", ["D01"]), ("near_miss", ["DU1"]), ("unsupported_exact_refusals", "3/4")])
def test_lock_accepts_only_the_named_exception(tmp_path, monkeypatch, key, value):
    with pytest.raises(AssertionError, match="dev check"):
        _run_lock(tmp_path, monkeypatch, lambda dev: dev["check"].update({key: value}))


def test_lock_requires_the_prompt_the_dev_run_used(tmp_path, monkeypatch):
    with pytest.raises(AssertionError, match="prompt"):
        _run_lock(tmp_path, monkeypatch, lambda dev: dev["prompt_rules"].append("extra"))


# ---- Task 11 preparation: a dead key must not burn the single judge run ------------

def _run_judge_cell(tmp_path, monkeypatch, replies):
    """Run the real judge cell with a stub SDK. `replies`: "ok" or an exception class name, one per call."""
    import json
    import subprocess
    import types

    class APIStatusError(Exception):
        status_code = 401

        def __init__(self, message):
            super().__init__(message)
            self.message = message

    sdk = types.ModuleType("anthropic")
    sdk.__version__ = "stub"
    sdk.APIStatusError = APIStatusError
    sdk.AuthenticationError = type("AuthenticationError", (APIStatusError,), {})
    sdk.RateLimitError = type("RateLimitError", (APIStatusError,), {})
    sdk.APIConnectionError = type("APIConnectionError", (Exception,), {})
    queue = list(replies)

    def create(**_):
        kind = queue.pop(0)
        if kind != "ok":
            raise getattr(sdk, kind)("stub failure")
        block = types.SimpleNamespace(type="text", text=json.dumps(GOOD_JUDGMENT))
        return types.SimpleNamespace(model="claude-sonnet-5-5", stop_reason="end_turn", _request_id="r", content=[block])

    sdk.Anthropic = lambda **_: types.SimpleNamespace(
        beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
    colab = types.ModuleType("google.colab")
    colab.userdata = types.SimpleNamespace(get=lambda name: "stub")
    monkeypatch.setitem(sys.modules, "anthropic", sdk)
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: None)
    (tmp_path / "evidence").mkdir()
    hits = [{"source": "spec_kettle", "kind": "doc", "text": "Capacity 1.7 L."}]
    rows = [{"group": "gold", "question": f"q{i}", "answer": "It is 1.7 L [spec_kettle].", "hits": hits}
            for i in range(len(replies))]
    (tmp_path / "evidence/stage2_outputs.json").write_text(json.dumps({"answers": rows}), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    ns = pure_namespace("setup", "prompt", "judge")
    ns.update(json=json, M2_EVIDENCE_MODE="run", gold=[{"q": f"q{i}", "id": f"G{i}"} for i in range(len(replies))])
    exec(compile(_code_starting("# D2.5 (continued) · Judge"), "<judge run>", "exec"), ns)
    return json.loads((tmp_path / "evidence/m2_judge_v1.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("error", ["AuthenticationError", "APIStatusError", "RateLimitError", "APIConnectionError"])
def test_judge_stops_without_evidence_when_the_first_call_fails(tmp_path, monkeypatch, error):
    with pytest.raises(Exception, match="stub failure"):
        _run_judge_cell(tmp_path, monkeypatch, [error, "ok"])
    assert not (tmp_path / "evidence/m2_judge_v1.json").exists()


def test_judge_records_later_api_errors_as_invalid(tmp_path, monkeypatch):
    out = _run_judge_cell(tmp_path, monkeypatch, ["ok", "RateLimitError", "ok"])
    assert [r["status"] for r in out["records"]] == ["judged", "invalid", "judged"]


# ---- Task 12: the confirmed human review and the write-ups match the saved evidence ----

def _evidence(name):
    return json.loads((ROOT / "evidence" / name).read_text(encoding="utf-8"))


def _confirmed_review():
    source = _code_starting("# D2.6 · Human review")
    literal = source[source.index("M2_REVIEW = {"):source.index("if M2_REVIEW is None")]
    ns = {}
    exec(literal, ns)
    return ns["M2_REVIEW"]


def test_confirmed_review_matches_the_saved_answers():
    review, outputs, judge = _confirmed_review(), _evidence("stage2_outputs.json"), _evidence("m2_judge_v1.json")
    assert pure_namespace("ledger")["check_review"](review) == 5
    assert "Brandon" in review["reviewer"] and "drafted by Claude" in review["reviewer"]
    assert [r["q"] for r in review["unsupported"]] == [
        a["question"] for a in outputs["answers"] if a["group"] == "unsupported"]
    records = {r["id"]: r for r in judge["records"]}
    hits = {a["question"]: {h["source"] for h in a["hits"]} for a in outputs["answers"]}
    assert [g["id"] for g in review["gold_claims"]] == list(records)
    for g in review["gold_claims"]:
        record = records[g["id"]]
        for c in g["claims"]:
            assert f"[{c['source']}]" in record["answer"], (g["id"], c["source"])
            assert c["identity"] is (c["source"] in hits[record["question"]])
    for spot in review["judge_spot_check"]:
        j = records[spot["id"]]["judgment"]
        n = sum(c["label"] == "supported" for c in j["claims"])
        assert spot["judge_label"] == f"{n}/{len(j['claims'])} claims supported; relevance {j['relevance']}"


def _markdown(cell_id):
    return next(c.source for c in nb.cells if c.cell_type == "markdown" and c.id == cell_id)


def test_stage2_writeups_are_filled_in():
    assert not [c.id for c in nb.cells if c.cell_type == "markdown"
                and ("Filled in from the" in c.source or "Filled in after run 3" in c.source)]


def test_writeup_numbers_come_from_the_evidence():
    upgrade, judge, review = _evidence("m2_upgrade.json"), _evidence("m2_judge_v1.json"), _confirmed_review()
    before, after = upgrade["tables"]["A1_dense_prefix"]["recall@4"], upgrade["tables"]["A2_hybrid_rrf"]["recall@4"]
    assert "Adopted" in _markdown("m2-upgrade-verdict")
    assert f"{before:.3f}" in _markdown("m2-upgrade-verdict") and f"{after:.3f}" in _markdown("m2-upgrade-verdict")
    s, results = judge["summary"], _markdown("m2-judge-results")
    for part in [f"| Judged | {s['n_judged']} of {s['n_gold']} |", f"| Invalid judgments | {s['n_invalid']} |",
                 f"| Mean faithfulness | {s['mean_faithfulness']:.3f} |",
                 f"{s['relevance']['yes']} yes, {s['relevance']['partial']} partial, {s['relevance']['no']} no"]:
        assert part in results, part
    claims = [c for g in review["gold_claims"] for c in g["claims"]]
    audits = _markdown("m2-audits")
    for check in ("identity", "passage", "meaning", "applicability"):
        assert f"| {check.capitalize()} | {sum(c[check] for c in claims)} of {len(claims)} |" in audits
    assert f"**{sum(all(c[k] for k in ('identity', 'passage', 'meaning', 'applicability')) for c in claims)} of {len(claims)}**" in audits


# ---- Final review fixes ----

def test_single_run_guard_stops_a_second_gold_evaluation(tmp_path, monkeypatch):
    guard = _code_starting("# Single-run guard")
    i = _index_of_code("# Single-run guard")
    assert nb.cells[i + 1].source.startswith("# D2.6 · Keep full hits/answers")
    monkeypatch.chdir(tmp_path)
    exec(guard, {})                                            # nothing recorded yet: the evaluation may run
    (tmp_path / "evidence").mkdir()
    (tmp_path / "evidence" / "stage2_outputs.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="already been run"):
        exec(guard, {})


def test_extra_adversarial_cases_are_not_claimed_as_reported():
    extras = [x["q"] for x in _evidence("m2_refusal_reasons_v1.json")["payload"]["extras"]]
    answered = {a["question"] for a in _evidence("stage2_outputs.json")["answers"]}
    assert not answered & set(extras)
    text = next(c.source for c in nb.cells if c.source.startswith("### D2.4 · Grounded answering"))
    assert "reported separately and never count" not in " ".join(text.split())
    assert "were not run" in text and "FN-10" in text          # the worked example resembles question 5


def test_summary_numbers_and_disclosures():
    text = " ".join((ROOT / "submissions/module2/SUMMARY.md").read_text(encoding="utf-8").split())
    up, s, review = _evidence("m2_upgrade.json")["tables"], _evidence("m2_judge_v1.json")["summary"], _confirmed_review()
    claims = [c for g in review["gold_claims"] for c in g["claims"]]
    passed = sum(all(c[k] for k in ("identity", "passage", "meaning", "applicability")) for c in claims)
    for part in [f"**{up['A0_retrieve_v0']['recall@4']:.3f}** (baseline) to **{up['A2_hybrid_rrf']['recall@4']:.3f}**",
                 f"**{sum(u['meaningful_refusal'] for u in review['unsupported'])} of 5**",
                 f"mean faithfulness {s['mean_faithfulness']:.3f}; relevance {s['relevance']['yes']} yes, {s['relevance']['partial']} partial",
                 f"{passed} of {len(claims)} claims", "were not run", "FN-10", "m2-run1-frozen` tag", "copied from"]:
        assert part in text, part
    summary = text.split("## Summary")[1].split("## Where")[0]
    assert len(summary.split()) <= 200
