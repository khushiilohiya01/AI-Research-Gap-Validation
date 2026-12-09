"""
Collect open-access intrusion detection (IDS) papers, 2016-2026, using the free OpenAlex API
(no API key), with Crossref / arXiv for the bibliographic details of downloaded papers.

Two steps, so the team reviews papers before anything is downloaded:

  1) Find candidates (no downloads):
       python scripts/collect_papers.py search
     -> writes data/candidates.csv

  2) Open data/candidates.csv, put "yes" in the "keep" column for papers to add, save it.
     Then download only those:
       python scripts/collect_papers.py download
     -> PDFs go straight into data/input/
     -> each downloaded paper gets a row in data/manifest.csv (same columns as the existing rows)
     -> papers that could not be fetched are listed in data/download_failures.csv

  3) Ingest them with POST /api/ingestion/run (it takes title, authors, year, etc. from the
     manifest), then write the new paper_ids back into the manifest:
       python scripts/collect_papers.py fill-ids

Papers already in the collection (same DOI, same title or same sha256 as a manifest row or a
database row) are skipped. Only open-access PDFs are downloaded.
Needs: pip install requests pymupdf
"""
import argparse
import csv
import hashlib
import re
import sqlite3
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.app.services.ingestion import KNOWN_DATASETS, MANIFEST_FIELDS, normalize_doi  # noqa: E402

DATA = ROOT / "data"
INPUT_DIR = DATA / "input"
MANIFEST_CSV = DATA / "manifest.csv"
CANDIDATES_CSV = DATA / "candidates.csv"
FAILURES_CSV = DATA / "download_failures.csv"
DB_PATH = ROOT / "backend" / "research_gap.db"

API = "https://api.openalex.org/works"
# Optional. OpenAlex and Crossref ask for a contact address; it is only sent when it contains "@".
CONTACT_EMAIL = ""
YEARS = "2016-2026"
PER_QUERY = 200  # one OpenAlex page per search phrase (keyless requests share a small daily budget)

QUERIES = [
    "network intrusion detection deep learning",
    "network intrusion detection machine learning",
    "intrusion detection system IoT",
    "intrusion detection industrial internet of things",
    "intrusion detection software defined networking",
    "intrusion detection cloud computing",
    "intrusion detection edge computing lightweight",
    "anomaly-based network intrusion detection",
    "zero-day attack detection",
    "unknown attack detection intrusion",
    "DDoS attack detection",
    "federated learning intrusion detection",
    "explainable intrusion detection",
    "real-time intrusion detection",
    "transformer intrusion detection",
    "autoencoder intrusion detection",
    "intrusion detection CICIDS2017",
    "intrusion detection UNSW-NB15",
    "intrusion detection NSL-KDD",
    "intrusion detection survey",
]

# A paper counts as IDS only if its title or abstract has one of these
IDS_PATTERNS = re.compile(
    r"intrusion detection|intrusion prevention|\bnids\b|\bids\b|network anomaly detection|"
    r"anomaly-based detection|ddos (?:attack )?detection|dos attack detection|detect(?:ing|ion of)? (?:d)?dos|"
    r"network attack detection|attack detection in (?:iot|network|sdn|cloud)|botnet detection",
    re.IGNORECASE,
)
# Topics we do not want, unless the paper is clearly about intrusion detection in the title
EXCLUDE_PATTERNS = re.compile(
    r"phishing|spam|fraud|fake news|malware (?:classification|family|detection)|android malware|ransomware|"
    r"image (?:recognition|classification|segmentation)|medical imag|face recognition|"
    r"intrusion detection in (?:video|perimeter|physical)|video surveillance|wildlife|animal|"
    r"perimeter|fence|camera|smart grid false data|in-vehicle|can bus",
    re.IGNORECASE,
)
SURVEY_PATTERNS = re.compile(r"\b(?:survey|review|systematic (?:literature|study)|state of the art|overview|taxonomy|"
                             r"fundamentals|future directions)\b", re.IGNORECASE)
# Papers whose main contribution is a dataset (or an analysis of one)
DATASET_PATTERNS = re.compile(r"\b(?:generating|creating|building|new|novel|troubleshooting)\b.{0,40}\b(?:data ?set|testbed)\b|"
                              r"\bdata ?set\b.{0,20}\b(?:for evaluat|case study|generation)", re.IGNORECASE)

SUBTOPICS = [
    ("zero-day", r"zero[\s-]?day|unknown attack|novel attack|unseen attack|open[\s-]set"),
    ("iot/iiot", r"\biot\b|iiot|internet of things|industrial control|\bics\b|scada|cyber[\s-]physical"),
    ("sdn", r"\bsdn\b|software[\s-]defined"),
    ("cloud/edge", r"\bcloud|\bedge\b|\bfog\b|5g|vehicular|vanet"),
    ("ddos", r"\b(?:d)?dos\b|denial[\s-]of[\s-]service"),
    ("federated", r"federated"),
    ("explainable", r"explainab|interpretab|\bxai\b|\bshap\b|\blime\b"),
    ("real-time/lightweight", r"real[\s-]time|lightweight|low[\s-](?:cost|complexity|power)|resource[\s-]constrained|low[\s-]latency|tinyml"),
    ("transformer/autoencoder", r"transformer|self[\s-]attention|attention[\s-](?:mechanism|based)|autoencoder|auto[\s-]encoder|\bvae\b"),
]

CSV_FIELDS = [
    "keep", "ids_check", "paper_type", "subtopics", "title", "year", "publication_date", "authors", "venue",
    "source_type", "doi", "arxiv_id", "cited_by", "pdf_url", "landing_page", "openalex_id", "found_by_query",
    "already_have", "abstract",
]


def normalize(text):
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def contact_params():
    return {"mailto": CONTACT_EMAIL} if "@" in CONTACT_EMAIL else {}


def user_agent():
    return "research-gap-validation-tool/1.0" + (f" (mailto:{CONTACT_EMAIL})" if "@" in CONTACT_EMAIL else "")


def abstract_text(inverted):
    if not inverted:
        return ""
    words = {}
    for word, positions in inverted.items():
        for p in positions:
            words[p] = word
    return " ".join(words[i] for i in sorted(words))


def arxiv_id_of(doi, urls):
    m = re.match(r"10\.48550/arxiv\.(.+)$", doi or "", re.IGNORECASE)
    if m:
        return m.group(1)
    for u in urls:
        m = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5})", u or "")
        if m:
            return m.group(1)
    return ""


def existing_collection():
    """DOIs, titles and sha256 values already in the manifest or the database."""
    titles, dois, hashes = set(), set(), set()
    if MANIFEST_CSV.exists():
        with open(MANIFEST_CSV, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                titles.add(normalize(r["title"]))
                if r.get("doi"):
                    dois.add(normalize_doi(r["doi"]))
                m = re.search(r"arXiv:(\S+)", r.get("venue") or "")
                if m:
                    dois.add(f"10.48550/arxiv.{m.group(1).lower()}")
                if r.get("sha256"):
                    hashes.add(r["sha256"].lower())
    if DB_PATH.exists():
        con = sqlite3.connect(DB_PATH)
        for title, doi, file_hash in con.execute("SELECT title, doi, file_hash FROM papers"):
            titles.add(normalize(title))
            if doi:
                dois.add(normalize_doi(doi))
            if file_hash:
                hashes.add(file_hash)
        con.close()
    titles.discard("")
    return titles, dois, hashes


# The current collection has few papers from these years, so each also gets its own search
FOCUS_YEARS = [2016, 2017, 2018, 2019, 2020, 2021]
FOCUS_QUERY = "network intrusion detection"


def fetch(query, years=YEARS):
    """One page of works for a search phrase, matched in title and abstract only."""
    params = {
        "filter": f"title_and_abstract.search:{query},publication_year:{years},is_oa:true,"
                  f"type:article|preprint|conference-paper",
        "per-page": PER_QUERY,
        "select": "id,doi,display_name,publication_year,publication_date,authorships,primary_location,"
                  "best_oa_location,locations,type,cited_by_count,abstract_inverted_index",
        **contact_params(),
    }
    for attempt in range(3):
        try:
            r = requests.get(API, params=params, timeout=60)
            if r.status_code == 200:
                return r.json().get("results", [])
            print(f"  HTTP {r.status_code}: {r.text[:200]}")
            if r.status_code == 400:
                return []
        except requests.RequestException as e:
            print(f"  {e.__class__.__name__}")
        time.sleep(3 * (attempt + 1))
    print(f"  ! giving up on '{query}' after 3 tries")
    return []


def to_row(work, query, have):
    have_titles, have_dois, _ = have
    title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", work.get("display_name") or "")).strip()
    abstract = abstract_text(work.get("abstract_inverted_index"))
    text = f"{title} {abstract}"
    doi = normalize_doi(work.get("doi")) or ""

    if not IDS_PATTERNS.search(text):
        ids_check = "not IDS"
    elif EXCLUDE_PATTERNS.search(text) and not re.search(r"intrusion detection", title, re.IGNORECASE):
        ids_check = "check (off-topic words)"
    else:
        ids_check = "IDS"

    oa = work.get("best_oa_location") or {}
    primary = work.get("primary_location") or {}
    source = primary.get("source") or {}
    urls = [oa.get("pdf_url"), oa.get("landing_page_url"), primary.get("landing_page_url")] + [
        loc.get("landing_page_url") for loc in work.get("locations") or []]
    arxiv_id = arxiv_id_of(doi, urls)
    pdf_url = oa.get("pdf_url") or ""
    if not pdf_url and arxiv_id:
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}"
    authors = "; ".join((a.get("author") or {}).get("display_name", "") for a in work.get("authorships", []))
    already = "yes" if (doi and doi in have_dois) or (arxiv_id and f"10.48550/arxiv.{arxiv_id.lower()}" in have_dois) \
        or normalize(title) in have_titles else ""

    return {
        "keep": "",
        "ids_check": ids_check,
        "paper_type": "survey" if SURVEY_PATTERNS.search(title) else "dataset" if DATASET_PATTERNS.search(title) else "experimental",
        "subtopics": "; ".join(name for name, rx in SUBTOPICS if re.search(rx, text, re.IGNORECASE)),
        "title": title,
        "year": work.get("publication_year") or "",
        "publication_date": work.get("publication_date") or "",
        "authors": authors,
        "venue": source.get("display_name") or "",
        "source_type": source.get("type") or "",
        "doi": doi,
        "arxiv_id": arxiv_id,
        "cited_by": work.get("cited_by_count") or 0,
        "pdf_url": pdf_url,
        "landing_page": oa.get("landing_page_url") or primary.get("landing_page_url") or "",
        "openalex_id": work.get("id", ""),
        "found_by_query": query,
        "already_have": already,
        "abstract": abstract[:1500],
    }


def cmd_search():
    have = existing_collection()
    rows, seen_keys = [], set()
    searches = [(q, YEARS) for q in QUERIES] + [(FOCUS_QUERY, str(y)) for y in FOCUS_YEARS]
    for q, years in searches:
        print(f"Searching: {q} ({years})")
        added = 0
        for work in fetch(q, years):
            row = to_row(work, q, have)
            key = row["doi"] or normalize(row["title"])
            if not key or key in seen_keys or normalize(row["title"]) in seen_keys:
                continue
            seen_keys.update({key, normalize(row["title"])})
            rows.append(row)
            added += 1
        print(f"  {added} new candidates")
        time.sleep(0.5)

    # IDS papers with a PDF first, most cited first, so the best ones are at the top
    order = {"IDS": 0, "check (off-topic words)": 1, "not IDS": 2}
    rows.sort(key=lambda r: (order[r["ids_check"]], r["pdf_url"] == "", -int(r["cited_by"] or 0)))

    with open(CANDIDATES_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)

    ids = sum(r["ids_check"] == "IDS" for r in rows)
    with_pdf = sum(r["ids_check"] == "IDS" and bool(r["pdf_url"]) for r in rows)
    print(f"\nWrote {len(rows)} candidates to {CANDIDATES_CSV}")
    print(f"  {ids} look like IDS papers, {with_pdf} of them have a direct PDF link")
    print("Next: open the CSV, write 'yes' in the 'keep' column for papers to add, then run: download")


# ---------------------------------------------------------------------------
# download
# ---------------------------------------------------------------------------
def safe_filename(year, title):
    words = re.sub(r"[^A-Za-z0-9 ]", " ", title).split()
    return f"{year}_{'_'.join(words[:12])}.pdf"


def crossref_record(doi):
    try:
        r = requests.get(f"https://api.crossref.org/works/{doi}", params=contact_params(),
                         headers={"User-Agent": user_agent()}, timeout=30)
        return r.json()["message"] if r.status_code == 200 else None
    except (requests.RequestException, ValueError, KeyError):
        return None


def arxiv_record(arxiv_id):
    """First-posted date, title and authors from the arXiv API."""
    try:
        r = requests.get("https://export.arxiv.org/api/query", params={"id_list": arxiv_id}, timeout=30)
    except requests.RequestException:
        return None
    if r.status_code != 200 or "<entry>" not in r.text:
        return None
    entry = r.text.split("<entry>", 1)[1]
    published = re.search(r"<published>(\d{4})-(\d{2})", entry)
    title = re.search(r"<title>(.*?)</title>", entry, re.S)
    authors = re.findall(r"<name>(.*?)</name>", entry)
    return {
        "year": int(published.group(1)) if published else None,
        "month": int(published.group(2)) if published else None,
        "title": re.sub(r"\s+", " ", title.group(1)).strip() if title else None,
        "authors": "; ".join(a.strip() for a in authors),
    }


def first_pages_text(pdf_bytes):
    try:
        import pymupdf
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        return "\n".join(doc[i].get_text() for i in range(min(2, len(doc))))
    except Exception:
        return ""


def paper_keywords(text):
    """The paper's own keyword list ("Keywords:" / "Index Terms"), or [] if it has none."""
    m = re.search(r"(?:key\s?words|index terms)\s*[:\-—–.]?\s*(.{5,600}?)(?:\n\s*\n|\n\s*(?:1\.?|I\.)\s+[A-Z]|"
                  r"\n\s*(?:Introduction|INTRODUCTION|Abstract|ABSTRACT))", text, re.IGNORECASE | re.S)
    if not m:
        return []
    raw = re.sub(r"\s+", " ", m.group(1))
    for lig, plain in (("ﬁ", "fi"), ("ﬂ", "fl"), ("ﬀ", "ff"), ("ﬃ", "ffi"), ("ﬄ", "ffl")):
        raw = raw.replace(lig, plain)
    parts = re.split(r"\s*[;,·•]\s*|\s+—\s+", raw)
    return [p.strip(" .") for p in parts if 1 < len(p.strip(" .")) < 80][:12]


def datasets_named(text):
    return [name for name, rx in KNOWN_DATASETS if re.search(rx, text, re.IGNORECASE)]


def manifest_row(cand, content, digest, file_name):
    """A manifest row from the Crossref / arXiv record, with OpenAlex as the fallback."""
    title, authors, venue = cand["title"], cand["authors"], cand["venue"]
    date = cand["publication_date"] or ""
    year = int(cand["year"]) if cand["year"] else None
    month = int(date[5:7]) if len(date) >= 7 else None
    doi = cand["doi"]
    arxiv_id = cand.get("arxiv_id") or ""

    if doi and not doi.startswith("10.48550/"):
        rec = crossref_record(doi)
        if rec:
            title = re.sub(r"\s+", " ", (rec.get("title") or [title])[0]).strip() or title
            names = ["{} {}".format(a.get("given", ""), a.get("family", "")).strip() for a in rec.get("author", [])]
            authors = "; ".join(n for n in names if n) or authors
            venue = (rec.get("container-title") or [venue])[0] or venue
            parts = (rec.get("published") or rec.get("issued") or {}).get("date-parts", [[None]])[0]
            if parts and parts[0]:
                year = parts[0]
                month = parts[1] if len(parts) > 1 else None
    elif arxiv_id:
        doi = ""
        venue = f"arXiv preprint arXiv:{arxiv_id}"
        rec = arxiv_record(arxiv_id)
        if rec:
            title = rec["title"] or title
            authors = rec["authors"] or authors
            year, month = rec["year"] or year, rec["month"] or month

    text = first_pages_text(content)
    abstract = cand.get("abstract") or ""
    return {
        "paper_id": "",  # given by ingestion when the file is ingested
        "file_name": file_name,
        "title": title,
        "authors": authors,
        "doi": doi,
        "venue": venue,
        "publication_year": year or "",
        "publication_month": month or "",
        "paper_type": cand["paper_type"],
        "datasets_used": "" if cand["paper_type"] == "survey" else "; ".join(datasets_named(f"{abstract}\n{text}")),
        "keywords": "; ".join(paper_keywords(text)),
        "sha256": digest,
        "verified_by": "online",
    }


def cmd_download():
    if not CANDIDATES_CSV.exists():
        sys.exit("Run 'search' first.")
    with open(CANDIDATES_CSV, encoding="utf-8") as f:
        chosen = [r for r in csv.DictReader(f) if r["keep"].strip().lower() in ("yes", "y", "1")]
    if not chosen:
        sys.exit("No rows have 'yes' in the keep column.")

    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    have_titles, have_dois, known_hashes = existing_collection()
    known_hashes |= {hashlib.sha256(p.read_bytes()).hexdigest() for p in INPUT_DIR.glob("*.pdf")}
    new_rows, failures, skipped = [], [], 0
    headers = {"User-Agent": user_agent()}

    for i, r in enumerate(chosen, 1):
        print(f"[{i}/{len(chosen)}] {r['title'][:80]}")
        if (r["doi"] and r["doi"] in have_dois) or normalize(r["title"]) in have_titles:
            print("  already in the collection, skipped")
            skipped += 1
            continue
        if not r["pdf_url"]:
            failures.append({**r, "reason": "no direct PDF link - download by hand from landing_page"})
            continue
        try:
            resp = requests.get(r["pdf_url"], headers=headers, timeout=60, allow_redirects=True)
            content = resp.content
            if resp.status_code != 200 or not content.startswith(b"%PDF"):
                failures.append({**r, "reason": f"not a PDF (HTTP {resp.status_code}) - download by hand"})
                continue
        except requests.RequestException as e:
            failures.append({**r, "reason": f"download error: {e.__class__.__name__}"})
            continue

        digest = hashlib.sha256(content).hexdigest()
        if digest in known_hashes:
            print("  same file already exists, skipped")
            skipped += 1
            continue
        name = safe_filename(r["year"], r["title"])
        if (INPUT_DIR / name).exists():
            name = name[:-4] + f"_{digest[:8]}.pdf"
        row = manifest_row(r, content, digest, name)
        if normalize(row["title"]) in have_titles:  # the Crossref title matched an existing paper
            print("  already in the collection (by record title), skipped")
            skipped += 1
            continue
        (INPUT_DIR / name).write_bytes(content)
        known_hashes.add(digest)
        have_titles.add(normalize(row["title"]))
        if row["doi"]:
            have_dois.add(row["doi"])
        new_rows.append(row)
        time.sleep(1)

    if new_rows:
        with open(MANIFEST_CSV, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=MANIFEST_FIELDS).writerows(new_rows)
    if failures:
        with open(FAILURES_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS + ["reason"])
            w.writeheader()
            w.writerows(failures)

    print(f"\nDownloaded {len(new_rows)} PDFs to {INPUT_DIR} and added them to {MANIFEST_CSV}")
    print(f"{skipped} skipped as already in the collection")
    print(f"{len(failures)} need manual download - see {FAILURES_CSV}")


def cmd_fill_ids():
    """After ingestion: copy each new paper's paper_id from the database into data/manifest.csv."""
    con = sqlite3.connect(DB_PATH)
    ids = dict(con.execute("SELECT file_name, paper_id FROM papers"))
    con.close()
    with open(MANIFEST_CSV, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    filled, missing = 0, []
    for r in rows:
        if not r["paper_id"]:
            if r["file_name"] in ids:
                r["paper_id"] = ids[r["file_name"]]
                filled += 1
            else:
                missing.append(r["file_name"])
    with open(MANIFEST_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Filled {filled} paper_ids in {MANIFEST_CSV}")
    if missing:
        print(f"{len(missing)} rows are not in the database yet (run ingestion first): {missing}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["search", "download", "fill-ids"])
    args = ap.parse_args()
    {"search": cmd_search, "download": cmd_download, "fill-ids": cmd_fill_ids}[args.step]()
