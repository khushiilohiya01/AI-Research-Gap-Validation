# AI Research Gap Validation System

A local web app for exploring a collection of intrusion-detection research papers (2016–2026).
You can search the papers, read a structured summary of each one with page references, compare 2–4 papers side by side, and check whether a proposed research gap is already covered.
Everything runs offline: there are no LLM API keys and no external services.

## Folder layout

```
backend/            FastAPI app (Python)
  app/agents/       search, summary, comparison, gap-validation and chat logic
  app/routes/       API endpoints (/api/...)
  app/services/     PDF ingestion, summary extraction, search index
  app/models/       database tables (SQLAlchemy)
  app/schemas/      API request and response shapes
  tests/            pytest tests
frontend/           React + Vite web app
data/
  manifest.csv      verified metadata for every paper (title, authors, year, type, datasets ...)
  input/            the PDFs (not in git)
scripts/            collect_papers.py (find and download papers), load_manifest.py
evaluation/         summary-quality audit and grading results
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

The PDFs in `data/input/` are copyrighted publisher files, so they are not committed. The database (`backend/research_gap.db`) and the embedding cache are not committed either. Only `data/manifest.csv` is tracked. To rebuild everything from scratch, put the PDFs in `data/input/` and run the ingestion.
