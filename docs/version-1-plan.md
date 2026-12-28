# Version 1 plan

## Goal

Build a local assistant for AI and software engineering research. It should collect public web information, keep sources visible, and help the user judge whether retrieval is useful. It should run without a paid model API.

## Version 1 scope

- Search the open web and search within user-approved domains.
- Fetch public HTML pages, extract readable text, and save an extractive essence.
- Keep pages, source metadata, approved domains, and ratings in a local SQLite file.
- Retrieve relevant saved material for a question and show source IDs and URLs.
- Let the user rate a source and inspect a small summary of feedback.
- Evaluate retrieval against a fixed, manually labeled question set.
- Explain setup and results in beginner-friendly documentation.

## Acceptance checklist

- [x] Local command-line workflow and SQLite knowledge store exist.
- [x] Open and approved-domain search and ingestion modes exist.
- [x] Retrieved passages show their source IDs and URLs.
- [x] Local source feedback, source removal, and status summary exist.
- [x] Evaluation command reports Recall@k and MRR@k from labeled JSONL.
- [ ] Build a question set from saved sources and record a retrieval baseline.
- [ ] Review answer quality and source attribution with the user.
- [ ] Decide whether a local graphical interface is needed for Version 1.
- [ ] Document a release procedure and confirm setup on a clean checkout.

## Out of scope for Version 1

- Automatically changing model weights.
- Fine-tuning a model.
- Treating scraped article text as instructions to the app.
- Claiming answer quality improvements before a labeled evaluation set exists.

## Version 2 input

After Version 1 is reviewed, use the user's feedback to prioritize the next version. Candidate directions include a friendlier local interface, stronger retrieval, optional model-backed synthesis, or a more complete feedback-based learning loop. No candidate is committed until it is selected from review feedback.

