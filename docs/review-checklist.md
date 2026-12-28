# Review checklist

Use this checklist when reviewing the current version. You can answer in ordinary language; you do not need to use software engineering terms.

## Try it

From PowerShell in the repository folder:

1. Search for a topic:

   ```powershell
   python -m weblearner search "AI agents software engineering"
   ```

2. Add one article URL from the results, then ask a question about it:

   ```powershell
   python -m weblearner add https://example.org/article
   python -m weblearner ask "What does this article say about AI agents?"
   ```

   Replace the example URL with a real result URL.

3. Note the source ID shown in the answer and rate it:

   ```powershell
   python -m weblearner feedback SOURCE_ID 4 "Mostly useful; missed one important detail"
   python -m weblearner status
   ```

## Tell me what you think

- Was it clear how to add a page and ask a question?
- Did you want a generated answer, or are source extracts enough for the first version?
- Should saved sources be grouped into projects or topics?
- Would you rather use a small local web page instead of PowerShell commands?
- What is the most important thing Version 2 should improve?

## Current limits to keep in mind

- The answer is a set of retrieved extracts, not a conversational model answer.
- Search and extraction depend on web pages that permit access and expose readable HTML.
- Retrieval quality has not been measured yet; the evaluation command needs a manually labeled question set.
- No model weights are updated automatically.

