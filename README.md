# AI Research Gap Validation System

A local web app for exploring a collection of intrusion-detection research papers (2016–2026).
You can search the papers, read a structured summary of each one with page references, compare 2–4 papers side by side, and chat with a single paper.
Checking whether a research gap has been closed by later papers is planned for Part 2 (see below).
Everything runs offline: there are no LLM API keys and no external services. The paper chatbot uses a local model through Ollama.

## Folder layout

```
backend/            FastAPI app (Python)
  app/agents/       search, summary, comparison and paper-chat logic
  app/routes/       API endpoints (/api/...)
  app/services/     PDF ingestion, summary extraction, search index, local LLM client
  app/models/       database tables (SQLAlchemy)
  app/schemas/      API request and response shapes
  tests/            pytest tests
frontend/           React + Vite web app
data/
  manifest.csv      verified metadata for every paper (title, authors, year, type, datasets ...)
  abstract_fixes.csv  abstracts fixed by hand (from the PDF or OpenAlex); ingestion applies them
  input/            the PDFs (not in git)
scripts/            collect_papers.py (find and download papers), load_manifest.py, evaluate_chatbot.py, evaluate_search.py
evaluation/         summary-quality audit, grading results, chatbot and search evaluations
```

## Install and run

You need Python 3.11+ and Node 20+.

```powershell
pip install -r backend/requirements.txt
```

```powershell
npm --prefix frontend install
```

Start the backend (port 8000). Run it from the project root:

```powershell
python -m uvicorn backend.app.main:app --port 8000
```

Start the frontend (port 5173; it forwards `/api` to the backend):

```powershell
npm --prefix frontend run dev
```

Then open http://localhost:5173.

On first start, the backend creates `backend/research_gap.db` and adds any missing columns. It then builds the search index, and the first run downloads the sentence-embedding model once.

## Chatbot

Every paper has a **Chat** button: in the search results, in the Library and in its summary window. It opens a chat page for that paper only.
The answers come from that paper's own passages (the References section is left out). Each answer cites pages like `[p. 5]`; click one to open the PDF at that page.
The backend then checks every answer: the cited pages must be among the passages it sent, and every number and dataset name must appear on a cited page. If a check fails, it asks the model once more with a stricter instruction. If the answer still fails, the page shows a warning and lists what failed. If the paper does not answer the question, the reply is "This paper does not cover that."
The passages are treated as text from the paper, not as instructions: the model is told to ignore any instructions written inside them, and the answer checks above apply either way.

The model runs on your own computer with [Ollama](https://ollama.com). No API key is needed.

1. Install Ollama from https://ollama.com/download. It starts in the background after installing.
2. Download the model (about 3 GB, one time only):

   ```powershell
   ollama pull qwen3.5:4b
   ```

3. Check that it is there:

   ```powershell
   ollama list
   ```

4. Start the backend and the frontend as shown above, then click **Chat** on any paper.

On a laptop CPU an answer takes about 30–60 seconds. If Ollama is not running, the chat page shows a banner saying so; start Ollama and click **Check again**.

Optional settings go in a `.env` file in the project root. The defaults are shown here:

```
LLM_PROVIDER=ollama
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=qwen3.5:4b
LLM_TIMEOUT_SECONDS=180
CHAT_TOP_K=4
CHAT_HISTORY_TURNS=2
CHAT_MAX_ANSWER_TOKENS=300
```

To re-run the chatbot evaluation (20 questions on 5 papers, with Ollama running), use the command below. It writes `evaluation/chatbot/results.csv`:

```powershell
python scripts/evaluate_chatbot.py
```

If Windows Smart App Control blocks a SQLAlchemy file at start-up (`DLL load failed ... Application Control policy`), set this before starting the backend or the tests:

```powershell
$env:DISABLE_SQLALCHEMY_CEXT_RUNTIME = '1'
```

## Gap validation (Part 2)

The **Validate** tab is a placeholder for now. In Part 2 it will:

1. take a research gap (a limitation or future-work point) from a paper and split it into clear conditions;
2. search only papers published after that paper, reading just their method and results sections;
3. check the evidence with an NLI model and give a verdict (addressed, partially addressed, open or inconclusive) with the evidence pages.

## Adding papers

1. Find candidates with `python scripts/collect_papers.py search`. This writes `data/candidates.csv`.
2. Mark the papers to keep with `yes` in the `keep` column, then download them with `python scripts/collect_papers.py download`. The PDFs go to `data/input/`, and each one gets a row in `data/manifest.csv`.
3. Check the new manifest rows. The manifest values win over anything read from the PDF.
4. Ingest the papers with `POST /api/ingestion/run` while the backend is running. This extracts passages, builds summaries and takes the metadata from the manifest.
5. Write the new paper ids back into the manifest with `python scripts/collect_papers.py fill-ids`.

To apply later manifest edits to papers that are already ingested, run `python scripts/load_manifest.py` and then restart the backend.

## Tests

Run from the project root, with the database and PDFs in place:

```powershell
python -m pytest backend/tests -q
```

## Not in git

The PDFs in `data/input/` are copyrighted publisher files, so they are not committed. The database (`backend/research_gap.db`) and the embedding cache are not committed either. Only `data/manifest.csv` and `data/abstract_fixes.csv` are tracked. To rebuild everything from scratch, put the PDFs in `data/input/` and run the ingestion.
