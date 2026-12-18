# Dev screens on CPU (not run evidence)

Run 2 (Colab T4) showed prompt p1 on Qwen2.5-1.5B-Instruct refusing correctly but citing nothing.
Before asking for another Colab run, candidate fixes were screened on a laptop (1.5B and 3B on CPU in float32;
7B on the Apple GPU in float16; greedy decoding throughout),
on the DEV questions only. Gold was never used. Each file is the full dev-answers record of one screen.
Laptop output can differ slightly from the T4 runs (float16, and 8-bit weights for the 7B), so these screens guide the choice;
they are not the evidence the final configuration is locked on.

| Screen | Model | Prompt | Exact refusals (4) | Cited answers (12) | Answerable refused | Notes |
|---|---|---|---|---|---|---|
| run 2 (Colab) | 1.5B | p1 | 4/4 | 0/12 | 0 | committed as m2_dev_answers_p1_qwen2.5-1.5b-instruct.json |
| s1 | 1.5B | p2 (names the citable IDs) | 4/4 | 1/12 | 1 (D10) | |
| s2 | 1.5B | p2 + a system message with a format example | 1/4 | 6/12, 3 copy the example | 0 | example sentence copied verbatim |
| s3 | 3B | p2 | 3/4 | 9/9 answered | 3 (D03, D05, D07) | DU2 invents "manufactured by RiskLens" with a citation |
| s4 | 3B | p1 | 4/4 | garbled brackets | 1 (D07) | citations like [I] and [I022]; D03 cites in place of the answer |
| s5 | 1.5B | p1 + two worked example turns | 2/4 | 9/12 | 1 (D10) | DU2 and DU3 invented, with citations |
| s6 | 7B | p1 | 1/4 (others add an ID after the refusal) | 11/12 | 1 (D06) | D10 cites a phrase instead of an ID |
| s7 | 7B | p2 | 0/4 (all add an ID after the refusal) | 11/11 answered | 1 (D06) | one added ID misspelled |
| s8 | 7B | p2 + "nothing else, not even a source ID" | 0/4 | 11/11 answered | 1 (D06) | still adds the ID |
| s9 | 7B | refusal rule first, citation rule "Otherwise" | 0/4 | 11/11 answered | 1 (D06) | still adds the ID |
| s10 | 7B | **p3** = s9 rules + two worked example turns | **4/4** | **12/12** | **0** | **passes**; D06 muddled and D10 vague (quality is the judge's job) |

The notebook's own cells (generator, rag_answer, dev answers) were then run with the 7B on the Apple GPU and
reproduced s10's answers exactly. p3 on Qwen2.5-7B-Instruct (8-bit on the T4) is the run-2 candidate.

screen_p3.py (s2), screen_fewshot.py (s5), screen_7b_p3.py (s8), screen_7b_p3b.py (s9) and screen_7b_p3fs.py (s10)
are the patches used; s1, s3, s4, s6 and s7 used the notebook cells unchanged
apart from the model ID and prompt version.

On the T4 (8-bit), the candidate then refused D06, so it did not pass there: see
`evidence/m2_dev_answers_p3_qwen2.5-7b-instruct.json`. It was locked with that failure disclosed.
