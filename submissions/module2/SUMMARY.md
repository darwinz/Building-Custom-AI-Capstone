# Module 2 · RAG Evidence Engine: completion summary

**Snapshot tag:** `m2-submission-1` (earlier tags: `m2-run1-frozen`, `m2-run2-config-locked`). Notebook: `capstone_starter.ipynb`, Stage 2, saved with the run-2 and run-3 outputs.

## Summary

The corpus has 126 records: 120 real appliance reviews, the 4 RiskLens documents and 2 fictional documents written for this capstone. The 24 gold questions (5 multi-hop) and 5 unsupported questions were frozen before any index existed. Prompts and the generator were chosen on separate development questions, then locked before the gold set was scored.

On gold, hybrid BM25 + dense retrieval raised recall@4 from **0.958** (baseline) to **1.000**, a gain of one question. It was adopted by a rule declared in advance.

Qwen2.5-7B-Instruct answers from the retrieved passages and cites them. All **5 of 5** unsupported questions got a meaningful refusal, confirmed by human review. Claude Sonnet 5.5 judged all 24 gold answers: mean faithfulness 1.000; relevance 22 yes, 2 partial.

The human review is stricter about citations: 21 of 28 claims are fully backed by the passage they cite. Against the gold references, 22 of 24 answers are right. The main weakness is therefore citing the right source, not finding it. The design note concludes that a graph layer is not justified yet.

## Where the evidence is

| Deliverable | Evidence |
|---|---|
| D2.1 corpus | `evidence/m2_reviews_v1.json` (raw reviews), `evidence/rag_gold_v1.json` (full corpus); provenance in the notebook |
| D2.2 gold set | `evidence/rag_gold_v1.json`, `evidence/m2_dev_v1.json`; tag `m2-run1-frozen` |
| D2.3 retriever | `evidence/m2_dev_retrieval.json` (development), `evidence/stage2_outputs.json` (gold) |
| D2.4 answers and refusals | `evidence/refusal_cases_v1.json`, `evidence/m2_refusal_reasons_v1.json`, `evidence/m2_dev_answers_*.json`, `evidence/m2_dev_screens_cpu/`, `evidence/m2_config.json` |
| D2.5 judge | `evidence/m2_judge_v1.json` (raw responses, settings and request IDs) |
| D2.6 evaluation and human review | `evidence/stage2_outputs.json`, `evidence/m2_review_v1.json`, `capstone_metrics.json`, `capstone_metrics_history.jsonl` |
| D2.7 upgrade | `evidence/m2_upgrade.json` |
| Design note and audits | Notebook, "C2.5 · Graph design note" and "D2.6 · Audits" |

## Known issues

- **Wrong or incomplete citations.** G03, G10 and G11 cite a passage that does not state the fact. G09, G12 and G13 cite only one of the two sources they need. The facts themselves are right.
- **Two incomplete answers.** G14 is only a citation and never names the Keurig model. G21 leaves out the $50 charge and the cheaper, smaller replacement.
- **Failed development check.** The locked configuration refused one answerable development question (D06), so its development check is recorded as failed. I locked it with that failure named as an exception, because every other configuration tried had bigger problems, such as uncited answers or broken refusals (`evidence/m2_dev_screens_cpu/README.md`). No gold question was refused.
- **Small gain, small test.** The upgrade fixed one question of 24 (G11). The multi-hop questions depend on documents written for this exercise, and for two of the five (G09, G12) the parts catalog alone states the answer.
- **Refusal tests.** Three extra adversarial cases (a false premise, an injection and an out-of-scope request) were frozen but were not run. The refusal example in the prompt ("What color is the FN-10 fan?") resembles the fifth unsupported question, about the blender's colors; it was added after that question was frozen. The other four questions were also refused, which alone meets the four-of-five bar.
- **Judge limits.** The judge is not deterministic and ran once. It ignores citations, and on G14 it scored a claim the answer never made. The human spot-check covered five decisions chosen as the riskiest, not at random, and agreed with four.
- **Rules changed along the way.** The development check gained a "must cite" rule after the first development run. The rule for answers that state nothing was added after the gold answers were seen and before the judge ran. It can only lower the relevance score, and it was never triggered.
- **AI assistance in the human review.** Claude drafted the review from the saved evidence, and I reviewed and confirmed it.
- **Order of events.** The freeze was made locally, not in Colab, and Colab verified the same files. File timestamps are self-reported. The configuration lock commit (`1c9e9da`) is dated before the gold scoring, but its tag was created about 2.5 minutes after the D2.7 file was written. The `m2-run1-frozen` tag was also created late, about 70 minutes after the freeze commit it points to (`3090b8f`); that commit comes before the retriever code.
- **Saved outputs.** Stage 2 outputs were copied from the executed Colab notebook into this one, matching cells by identical code, so some execution numbers repeat Stage 1's. The development retrieval and graph illustration cells have no saved output; the development results are in `evidence/m2_dev_retrieval.json`. The human review and ledger cells ran after a Colab restart, so their execution numbers are lower than those of the cells above them.
- **"Run all" stops on purpose** before the Stage 1 evaluation, so graded Module 1 evidence cannot be overwritten.
- **The reviews are third-party.** They are about other brands' appliances, not RiskLens products.
