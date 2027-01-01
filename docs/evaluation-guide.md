# Retrieval evaluation guide

The `evaluate` command compares the current retrieval order against questions where you have manually identified relevant saved source URLs. It does not use an AI judge or change the app.

Copy `eval/questions.example.jsonl` to `eval/questions.jsonl`, then adjust the question and relevant URL to match sources you have saved. The example contains one JSON object:

```json
{"question":"How do Python lists work?","relevant_urls":["https://docs.python.org/3/tutorial/introduction.html"]}
```

Only include URLs already saved with `python -m weblearner add`. The example points to the Python tutorial's data-structures page; add that page before running the example evaluation. You can include more than one relevant URL for a question. URL matching ignores a trailing slash.

Run:

```powershell
python -m weblearner evaluate eval/questions.jsonl --k 5
```

- **Recall@k**: fraction of questions with at least one relevant source among the first k results.
- **MRR@k**: average reciprocal rank of the first relevant source; higher values mean relevant sources tend to appear nearer the top.

Keep the same question file while comparing retrieval revisions. Record the result and inspect the misses before changing the default ranking. A small or biased question set is only a rough signal, not proof that answers are correct.
