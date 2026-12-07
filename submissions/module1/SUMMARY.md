# Module 1 · VLM Defect Inspector: completion summary

**Snapshot tag:** `m1-submission-1` (earlier tags: `m1-run1-split-frozen`, `m1-run2-config-locked`). Notebook: `capstone_starter.ipynb`, Stage 1, saved with the run-3 outputs.

## Summary

The split was frozen first: 60 test images (30 GOOD, 30 defective) and a separate dev set, seed 42 (`evidence/split_v1.json`). D1.2 diagnoses the three `inspect_v0` bugs from real run-1 replies. The text-only prompt ladder (r1–r3, with few-shot) never answered GOOD on dev: F1 0.667, the always-DEFECTIVE classifier. So the verdict now comes from the model's likelihood of DEFECTIVE against GOOD, with a threshold fitted on dev only (r4–r6, chosen by leave-one-out F1). D1.7 chose native 900 px with the default processor, because smaller inputs lost recall. The config was locked before the single test evaluation.

On test, defect F1 rose from **0.000** (baseline) to **0.735** (precision 0.947, recall 0.600). There were 0 invalid results and 0 fallbacks. The inspector took 4.72 s/img on a Tesla T4 in fp16, about $0.46 per 1,000 images at $0.35/h. D1.5 analyzes all 13 test errors. Contamination is the main weakness: 8 of 10 were missed.

## Known issues

- **Folder confound.** GOOD images come only from MVTec `train/good` and defective ones only from `test/*`, so folder-level differences between the two (if any) are mixed into the labels.
- **Unused `test/good`.** The GIVEN `load_mvtec` skips MVTec's `test/good`, so it is not in any pool.
- **CI exception.** `scripts/check_notebooks.py` lets `capstone_starter.ipynb` carry saved outputs, which the submission requires; every other notebook must stay output-free.
- **Timestamps.** `freeze_record` and the metrics history take their times from the Colab runtime's clock (written as UTC). They are self-reported. The dated commits and tags are the independent record of the order of events.
- **Test exposure: none.** No test image was scored before the config lock (tag `m1-run2-config-locked`, commit `1116121`). The evaluation ran once (commit `389298b`). The D1.5 display cell ran afterwards in the same session; it reads the saved outputs and makes no model calls.
- **Disclosed deviations.** The dev ladder was measured in the run-1 session, after the split was frozen. The scored rungs r4–r6 were added after the first ladder collapsed (spec addenda dated 2026-12-06 and 2026-12-07).
- **Measured limits.**
  - The defect type and description are not grounded in the image: every caught defect is named `broken_large` (8 of 18 right on test).
  - Contamination is mostly missed.
  - Dev overstated test quality: leave-one-out F1 0.923 on dev against 0.735 on test.
  - s/img varies by about ±15% between sessions.
