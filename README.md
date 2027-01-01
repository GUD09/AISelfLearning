# Web Learning Prototype

A local-first AI and software engineering research assistant. Version 1 will support open-web research and user-approved domains without requiring a paid model API.

## Current scope

- Search the web with DuckDuckGo Lite's public HTML results page.
- Search and ingest in open mode or approved-domain mode.
- Manage the approved-domain list locally.
- Fetch a selected public HTTP(S) article and extract readable text.
- Save page metadata and extracted passages in a local SQLite database.
- Retrieve relevant passages with a transparent keyword scoring method and form a cited, extractive answer.
- Record source usefulness ratings, review notes, and let repeated ratings gently influence retrieval ranking.
- Keep one Word report per work day in `reports/dayN-report.docx`.

This version learns by adding source-backed information to a local knowledge store and making a small, confidence-weighted retrieval adjustment from repeated ratings. It does not update model weights. Future ranking changes should be evaluated against a fixed question set before adoption.

## Requirements

- Python 3.10 or newer
- Internet access from the machine running the app for web search and page fetching

No third-party packages or API keys are required for this first version.

## Run the offline checks

```powershell
python -m unittest discover -s tests -v
```

These checks cover command workflows, result parsing, HTML extraction, domain and redirect rules, database migration, retrieval and feedback-based ranking, evaluation metrics, and source removal. They do not test live search-provider availability.

## Run

```powershell
python -m weblearner search "your topic"
python -m weblearner add https://example.com/article
python -m weblearner approve-domain docs.python.org
python -m weblearner search --mode approved "python tutorial"
python -m weblearner add --mode approved https://docs.python.org/3/tutorial/
python -m weblearner ask "What does my saved material say about this topic?"
python -m weblearner sources
python -m weblearner feedback 1 5 "clear and directly relevant"
python -m weblearner feedback-summary
python -m weblearner feedback-list
python -m weblearner remove-source 1
python -m weblearner status
python -m weblearner evaluate eval/questions.jsonl --k 5
```

The database is created at `data/knowledge.sqlite3` on first use. You can set `WEBLEARNER_DB` to use another path.

For a beginner-friendly walkthrough, see [`docs/getting-started.md`](docs/getting-started.md).
The current scope and completion checklist are in [`docs/version-1-plan.md`](docs/version-1-plan.md).
Use [`docs/review-checklist.md`](docs/review-checklist.md) to guide your first review.

## Safety and limits

- Only public HTTP(S) URLs are accepted; localhost and private network addresses are blocked.
- Redirect targets are checked before following them, so a public page cannot silently redirect ingestion to a private network URL.
- Page downloads have a size limit and timeout.
- Search results and page text are untrusted data. The prototype stores them as evidence and does not execute page instructions.
- Search providers and sites can change their HTML, block automated requests, or require JavaScript. The initial HTML-only fetcher will not handle every site.
- Keyword retrieval is deliberately simple. It is a working baseline, not a trained language model.
- The approved-domain list controls pages ingested in approved mode; open mode remains available by design.
- Repeated feedback makes a small, confidence-weighted adjustment to source ranking. It does not update model weights.
- Retrieval evaluation needs a manually labeled JSONL file and saved source pages; no benchmark score is claimed until those are supplied.

## Project structure

- `weblearner/`: command-line app and ingestion/retrieval logic
- `reports/`: standalone daily Word reports
- `data/`: generated local knowledge database (ignored by Git)
