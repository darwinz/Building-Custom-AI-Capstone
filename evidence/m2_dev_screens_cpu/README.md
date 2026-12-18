# Dev screens on CPU (not run evidence)

Run 2 (Colab T4) showed prompt p1 on Qwen2.5-1.5B-Instruct refusing correctly but citing nothing.
Before asking for another Colab run, candidate fixes were screened on a laptop CPU (float32, greedy),
on the DEV questions only. Gold was never used. Each file is the full dev-answers record of one screen.
CPU float32 output can differ slightly from the T4 float16 runs, so these screens guide the choice;
they are not the evidence the final configuration is locked on.

| Screen | Model | Prompt | Exact refusals (4) | Cited answers (12) | Answerable refused | Notes |
|---|---|---|---|---|---|---|
| run 2 (Colab) | 1.5B | p1 | 4/4 | 0/12 | 0 | committed as m2_dev_answers_p1_qwen2.5-1.5b-instruct.json |
| s1 | 1.5B | p2 (names the citable IDs) | 4/4 | 1/12 | 1 (D10) | |
| s2 | 1.5B | p2 + a system message with a format example | 1/4 | 6/12, 3 copy the example | 0 | example sentence copied verbatim |
| s3 | 3B | p2 | 3/4 | 9/9 answered | 3 (D03, D05, D07) | DU2 invents "manufactured by RiskLens" with a citation |
| s4 | 3B | p1 | 4/4 | garbled brackets | 1 (D07) | citations like [I] and [I022]; D03 cites in place of the answer |
| s5 | 1.5B | p1 + two worked example turns | 2/4 | 9/12 | 1 (D10) | DU2 and DU3 invented, with citations |

screen_p3.py (s2) and screen_fewshot.py (s5) are the patches used; s1, s3 and s4 used the notebook cells unchanged
apart from the model ID and prompt version.
