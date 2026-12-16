# RAG evaluation fixture

`rag_eval.jsonl` is a small, hand-labeled synthetic fixture covering trie insertion and complexity, SQL joins and normalization, breadth-first search, and heap complexity. It is suitable for deterministic regression checks; it is not a representative estimate of performance on real student PDFs.

The reusable scorer is `app.ai.evaluation.compare.evaluate_run`. Provide one JSONL prediction per case with `case_id` and `ranked_ids`. For citation scoring, include `cited_pages`; for faithfulness scoring, include `claim_support`, a list of human- or controlled-evaluator-labeled booleans indicating whether each answer claim is supported by retrieved evidence. For the explicit negative case, include `refused` to measure no-answer accuracy. The scorer does not invent answer-quality labels.

Compare baseline and candidate prediction snapshots by calling `compare_runs(dataset_path, before_path, after_path)`. Run these against the same labeled queries and corpus. No before/after quality numbers are included until retrieval predictions and answer annotations have actually been collected.
