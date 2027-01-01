# Getting started

This first version is a command-line app. A command-line app runs by typing short instructions in PowerShell. It keeps setup small while we build and measure the core learning loop.

## First session

Open PowerShell in the repository folder, `C:\AIWorkspace\AISelfLearning`.

1. Search for material about AI engineering:

   ```powershell
   python -m weblearner search "AI engineering retrieval augmented generation"
   ```

2. Copy a useful public article URL from the results and save it:

   ```powershell
   python -m weblearner add https://example.org/article
   ```

   The example URL is a placeholder. Replace it with a real article URL.

3. Ask about the saved material:

   ```powershell
   python -m weblearner ask "What is retrieval augmented generation?"
   ```

4. The answer output shows each saved source ID. Rate a source to record whether it helped:

   ```powershell
   python -m weblearner feedback 1 4 "Relevant, but it missed the evaluation details"
   python -m weblearner feedback-summary
   python -m weblearner feedback-list
   ```

To remove a saved page and its ratings from the local database, use its source ID:

```powershell
python -m weblearner remove-source 1
```

To see the local collection counts at any time:

```powershell
python -m weblearner status
```

To use approved-domain mode, approve a website first, then search or ingest in that mode:

```powershell
python -m weblearner approve-domain docs.python.org
python -m weblearner search --mode approved "Python tutorial"
python -m weblearner add --mode approved https://docs.python.org/3/tutorial/
```

## What the main terms mean

- **Knowledge store:** the local SQLite database containing saved pages and feedback.
- **Retrieval:** choosing saved sources whose words overlap with a question. It is the current answer baseline.
- **Feedback adjustment:** repeated ratings can slightly move a source up or down among text-relevant results. This changes retrieval preferences, not model weights.
- **Approved-domain mode:** search and ingest only pages from domains you added to the local allowlist.
- **Evaluation set:** a fixed list of questions and the URLs that should answer them. It helps compare retrieval changes fairly.
- **Recall@k:** for how many questions at least one relevant source appeared in the first k results.
- **MRR@k:** how close to the top the first relevant source appeared on average.
- **Model training:** changing learned model parameters. The current app does not do this; it stores and retrieves information instead.

## Where the data lives

By default, saved pages, approved domains, and feedback go into `data/knowledge.sqlite3`. That file is local to this checkout and is ignored by Git, so collected page contents are not pushed to the public repository.

