import re
import difflib
import hashlib
import logging
import unicodedata
from typing import List, Dict, Any, Tuple, Optional
import numpy as np
import math
from collections import Counter
from sqlalchemy import func
from backend.app.services.summary_fields import card_snippet
from sqlalchemy.orm import Session
from rank_bm25 import BM25Okapi

from backend.app.config import settings
from backend.app.models.paper import Paper
from backend.app.models.chunk import PaperSectionChunk
from backend.app.services.ingestion import normalize_text

logger = logging.getLogger(__name__)

# Standard English stopwords
ENGLISH_STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "aren't",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by", "can't",
    "cannot", "could", "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't", "down", "during",
    "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't", "have", "haven't", "having",
    "he", "he'd", "he'll", "he's", "her", "here", "here's", "hers", "herself", "him", "himself", "his", "how",
    "how's", "i", "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't", "it", "it's", "its", "itself",
    "let's", "me", "more", "most", "mustn't", "my", "myself", "no", "nor", "not", "of", "off", "on", "once",
    "only", "or", "other", "ought", "our", "ours", "ourselves", "out", "over", "own", "same", "shan't", "she",
    "she'd", "she'll", "she's", "should", "shouldn't", "so", "some", "such", "than", "that", "that's", "the",
    "their", "theirs", "them", "themselves", "then", "there", "there's", "these", "they", "they'd", "they'll",
    "they're", "they've", "this", "those", "through", "to", "too", "under", "until", "up", "very", "was",
    "wasn't", "we", "we'd", "we'll", "we're", "we've", "were", "weren't", "what", "what's", "when", "when's",
    "where", "where's", "which", "while", "who", "who's", "whom", "why", "why's", "with", "won't", "would",
    "wouldn't", "you", "you'd", "you'll", "you're", "you've", "your", "yours", "yourself", "yourselves"
}

class TfidfVectorizer:
    """Pure-Python / NumPy TF-IDF Vectorizer with no C/DLL dependencies."""
    def __init__(self, stop_words="english", ngram_range=(1, 2), sublinear_tf=True, max_features=5000, min_df=1, max_df=1.0):
        self.stop_words = ENGLISH_STOPWORDS if stop_words == "english" else set()
        self.ngram_range = ngram_range
        self.sublinear_tf = sublinear_tf
        self.max_features = max_features
        self.min_df = min_df  # drop terms in fewer docs than this (can't link papers)
        self.max_df = max_df  # drop terms in more than this share of docs (boilerplate)
        self.vocabulary: Dict[str, int] = {}
        self.idf_diag = None

    def _tokenize(self, text: str) -> List[str]:
        words = re.findall(r"\b[a-z0-9]+\b", text.lower())
        filtered = [w for w in words if w not in self.stop_words and len(w) > 1]
        tokens = list(filtered)
        if self.ngram_range[1] >= 2 and len(filtered) > 1:
            tokens.extend([f"{filtered[i]} {filtered[i+1]}" for i in range(len(filtered) - 1)])
        return tokens

    def fit_transform(self, corpus: List[str]):
        doc_tokens = [self._tokenize(doc) for doc in corpus]
        df_counter = Counter()
        for toks in doc_tokens:
            df_counter.update(set(toks))

        N = len(corpus)
        kept = [
            k for k, df in df_counter.most_common()
            if df >= self.min_df and df / N <= self.max_df
        ][:self.max_features]
        self.vocabulary = {term: idx for idx, term in enumerate(kept)}

        idf = np.zeros(len(self.vocabulary), dtype=np.float32)
        for term, idx in self.vocabulary.items():
            df = df_counter[term]
            idf[idx] = math.log((1 + N) / (1 + df)) + 1.0
        self.idf_diag = idf

        return self._transform_tokens(doc_tokens)

    def _transform_tokens(self, doc_tokens: List[List[str]]):
        rows = len(doc_tokens)
        cols = len(self.vocabulary)
        matrix = np.zeros((rows, cols), dtype=np.float32)
        for r, toks in enumerate(doc_tokens):
            tf = Counter(toks)
            for term, count in tf.items():
                if term in self.vocabulary:
                    idx = self.vocabulary[term]
                    val = (1.0 + math.log(count)) if self.sublinear_tf else float(count)
                    matrix[r, idx] = val * self.idf_diag[idx]
            norm = np.linalg.norm(matrix[r])
            if norm > 0:
                matrix[r] /= norm
        return matrix

    def transform(self, corpus: List[str]):
        doc_tokens = [self._tokenize(doc) for doc in corpus]
        return self._transform_tokens(doc_tokens)

def cosine_similarity(X, Y):
    """Compute cosine similarity between normalized 2D matrices."""
    return np.dot(X, Y.T)


def _stem(word: str) -> str:
    """Light plural folding so 'attacks' matches 'attack' and 'networks' matches 'network'."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("es") and word[-3] in "sxz":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def content_tokens(text: str) -> set:
    """Meaningful words of a text: lowercased, stopwords removed, plurals folded."""
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {_stem(w) for w in words if w not in ENGLISH_STOPWORDS and len(w) > 1}


def ordered_tokens(text: str) -> List[str]:
    """Content words in reading order (stopwords removed, plurals folded)."""
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [_stem(w) for w in words if w not in ENGLISH_STOPWORDS and len(w) > 1]


def bm25_terms(text: str) -> List[str]:
    """BM25 terms: content words plus adjacent word pairs ("zero day", "federated learning")."""
    words = ordered_tokens(text)
    return words + [f"{a} {b}" for a, b in zip(words, words[1:])]


# Generic research words carry very little meaning on their own. "network" is generic only
# when used alone: in pairs like "sensor network" the other word carries the weight.
GENERIC_TERM_WEIGHT = 0.1
GENERIC_TERMS = {
    "detection", "detect", "system", "model", "method", "approach", "framework", "analysis",
    "using", "based", "novel", "proposed", "deep", "machine", "learning", "network",
}
# Words found in more than this share of papers (intrusion, attack, ...) are treated the same way
COMMON_TERM_SHARE = 0.5

# A query is "on topic" only if the collection covers this share of the query's
# IDF-weighted meaning; generic words like "deep learning" weigh little.
TOPIC_COVERAGE_MIN = 0.70

# Final score = LEXICAL_WEIGHT * BM25 + (1 - LEXICAL_WEIGHT) * embedding score, both in 0..1.
LEXICAL_WEIGHT = 0.6
# Embedding similarity is measured above the collection's median for the query (so the
# similarity every IDS paper shares with an IDS query counts for nothing); this margin = 1.0.
SEMANTIC_FULL_MARGIN = 0.15
# A survey covers many topics; when the query's topic is not in its title and only one
# sentence of its abstract mentions it, the topic is a side mention and the score is scaled
SURVEY_SIDE_MENTION_FACTOR = 0.6

# Topic synonyms: a query that names one variant also finds papers that use another.
# Variants are written as BM25 terms (stopwords dropped, plurals folded: "internet of things"
# -> "internet thing"). "readable" is added to the query that is embedded.
SYNONYMS = [
    {"name": "zero-day",
     "variants": {"zero day", "zeroday", "unknown attack", "novel attack", "unseen attack", "previously unseen",
                  "unknown intrusion", "unknown threat"},
     "readable": "zero-day, unknown, novel or previously unseen attacks"},
    {"name": "explainable",
     "variants": {"explainable", "explainability", "xai", "shap", "lime", "interpretable", "interpretability"},
     "readable": "explainable AI, XAI, SHAP, LIME, interpretable"},
    {"name": "iot",
     "variants": {"iot", "iiot", "internet thing", "iomt"},
     "readable": "IoT, Internet of Things, IIoT"},
    {"name": "sdn",
     "variants": {"sdn", "software defined"},
     "readable": "SDN, software-defined networking"},
]

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

PAPER_TYPES = ("experimental", "survey", "dataset")
SORT_OPTIONS = ("relevance", "newest", "oldest")


def _fold(text: str) -> str:
    """Lowercase and strip accents, for partial author-name matching."""
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


def _searchable_text(p: Paper) -> str:
    keywords = " ".join(p.keywords or [])
    return f"{p.title or ''}. {keywords}. {p.abstract or ''}"


class HybridVectorIndex:
    """
    Paper search over title, abstract and keywords: BM25 + a small local embedding
    model (bge-small), combined into one 0..1 score. Paper embeddings are computed once
    per build. Also serves passage-level retrieval for the chatbot and gap validation.
    """

    def __init__(self):
        self.paper_ids: List[str] = []
        self.papers_cache: Dict[str, Dict[str, Any]] = {}
        self.title_terms: Dict[str, set] = {}
        self.abstract_sentence_terms: Dict[str, List[set]] = {}
        self.is_fitted = False
        self.bm25: Optional[BM25Okapi] = None
        self.doc_term_sets: List[set] = []
        self.embeddings: Optional[np.ndarray] = None
        self._model = None
        self._model_failed = False
        # Topic check: document frequency of content words
        self.token_df: Counter = Counter()
        self.n_docs = 0

    # ------------------------------------------------------------------ build
    def _embedding_model(self):
        if self._model is None and not self._model_failed:
            try:
                from sentence_transformers import SentenceTransformer
                try:
                    self._model = SentenceTransformer(EMBEDDING_MODEL, local_files_only=True)
                except Exception:
                    self._model = SentenceTransformer(EMBEDDING_MODEL)  # first run: fetch the model once
            except Exception as e:
                logger.warning(f"Embedding model unavailable, searching with BM25 only: {e}")
                self._model_failed = True
        return self._model

    def _embed_papers(self, texts: List[str]) -> Optional[np.ndarray]:
        """Embeddings for all papers, reusing the on-disk cache for unchanged texts."""
        model = self._embedding_model()
        if model is None:
            return None
        keys = [hashlib.sha1(t.encode("utf-8")).hexdigest() for t in texts]
        cache: Dict[str, np.ndarray] = {}
        path = settings.EMBEDDING_CACHE
        if path.exists():
            try:
                with np.load(path) as f:
                    cache = {k: f[k] for k in f.files}
            except Exception:
                cache = {}
        missing = [i for i, k in enumerate(keys) if k not in cache]
        if missing:
            vecs = model.encode([texts[i] for i in missing], normalize_embeddings=True, batch_size=16)
            for i, v in zip(missing, vecs):
                cache[keys[i]] = v.astype(np.float32)
            try:
                np.savez(path, **{k: cache[k] for k in keys})
            except OSError as e:
                logger.warning(f"Could not save embedding cache: {e}")
        return np.vstack([cache[k] for k in keys])

    def build_index(self, db: Session):
        """Index every paper's title, abstract and keywords."""
        papers = db.query(Paper).order_by(Paper.paper_id).all()
        if not papers:
            self.is_fitted = False
            return

        self.paper_ids, self.papers_cache = [], {}
        self.title_terms, self.abstract_sentence_terms = {}, {}
        texts, term_lists = [], []
        self.token_df = Counter()
        for p in papers:
            self.paper_ids.append(p.paper_id)
            self.papers_cache[p.paper_id] = {
                "paper_id": p.paper_id,
                "title": p.title,
                "normalized_title": p.normalized_title or normalize_text(p.title),
                "year": p.publication_year,
                "month": p.publication_month,
                "authors": p.authors,
                "venue": p.venue,
                "paper_type": p.paper_type,
                "datasets_used": list(p.datasets_used or []),
                "keywords": list(p.keywords or []),
                "abstract": p.abstract or "",
                "methodology_summary": p.methodology_summary or "",
                "snippet": card_snippet(*((p.analysis.contribution, p.abstract, p.analysis.research_problem, p.analysis.methodology)
                                           if p.analysis else (None, p.abstract))),
                "file_name": p.file_name,
                "full_text_available": p.full_text_available,
                "access_status": p.access_status,
                "doi": p.doi,
                "source_url": p.publisher_source_url,
            }
            text = _searchable_text(p)
            texts.append(text)
            # title and keywords count twice: they state the paper's own topic most directly
            term_lists.append(bm25_terms(f"{p.title or ''}. {' '.join(p.keywords or [])}. {text}"))
            self.token_df.update(content_tokens(text))
            self.title_terms[p.paper_id] = set(bm25_terms(p.title or ""))
            self.abstract_sentence_terms[p.paper_id] = [
                set(bm25_terms(s)) for s in re.split(r'(?<=[.!?])\s+', p.abstract or "") if s.strip()]

        self.n_docs = len(papers)
        self.bm25 = BM25Okapi(term_lists)
        self.doc_term_sets = [set(t) for t in term_lists]
        self.embeddings = self._embed_papers(texts)
        self.is_fitted = True

    # ------------------------------------------------------------- topic check
    def _idf(self, token: str) -> float:
        """Rarity weight of a word in the collection; unseen words get the maximum weight."""
        return math.log((1 + self.n_docs) / (1 + self.token_df.get(token, 0))) + 1.0

    def _coverage(self, query_tokens: set, target_tokens: set) -> float:
        """Share of the query's distinctive (IDF-weighted) meaning found in target_tokens."""
        total = sum(self._idf(t) for t in query_tokens)
        if total == 0:
            return 0.0
        return sum(self._idf(t) for t in query_tokens & target_tokens) / total

    def _fix_typo(self, token: str) -> str:
        """Fold a misspelled word onto the closest collection word ('detecton' -> 'detection')."""
        if token in self.token_df or len(token) < 5:
            return token
        close = difflib.get_close_matches(token, list(self.token_df), n=1, cutoff=0.85)
        return close[0] if close else token

    def query_tokens(self, query: str) -> set:
        return {self._fix_typo(t) for t in content_tokens(query)}

    def query_topic_coverage(self, query: str) -> float:
        """How much of the query's distinctive meaning exists anywhere in the collection."""
        q = self.query_tokens(query)
        return self._coverage(q, set(self.token_df)) if q else 0.0

    def is_on_topic(self, query: str) -> bool:
        return self.query_topic_coverage(query) >= TOPIC_COVERAGE_MIN

    # ------------------------------------------------------------------ scoring
    def _term_weight(self, term: str) -> float:
        if " " in term:
            return min(self._term_weight(w) for w in term.split())
        if term in GENERIC_TERMS:
            return GENERIC_TERM_WEIGHT
        df = sum(1 for terms in self.doc_term_sets if term in terms)
        return GENERIC_TERM_WEIGHT if df > COMMON_TERM_SHARE * self.n_docs else 1.0

    def _query_concepts(self, query: str) -> Tuple[List[str], List[Tuple[str, List[str]]]]:
        """
        Split the query into plain BM25 terms and synonym concepts. A query phrase from
        SYNONYMS ("zero day") becomes one concept matched by any of its variants
        ("unknown attack", "novel attack", ...); its words leave the plain term list.
        """
        words = [self._fix_typo(w) for w in ordered_tokens(query)]
        pairs = [f"{a} {b}" for a, b in zip(words, words[1:])]
        used: set = set()  # word positions taken by a concept
        concepts = []
        for group in SYNONYMS:
            for i in range(len(words)):
                span = None
                if i + 1 < len(words) and pairs[i] in group["variants"]:
                    span = {i, i + 1}
                elif words[i] in group["variants"]:
                    span = {i}
                if span and not span & used:
                    used |= span
                    concepts.append((group["name"], group["variants"]))
                    break
        kept = [w for i, w in enumerate(words) if i not in used]
        kept_pairs = [pairs[i] for i in range(len(pairs)) if i not in used and i + 1 not in used]
        return list(dict.fromkeys(kept + kept_pairs)), concepts

    def _normalized_term_scores(self, term: str) -> Tuple[np.ndarray, float]:
        """BM25 scores of one term divided by the most it can give (0..1), and that ceiling."""
        idf = self.bm25.idf.get(term)
        if idf is None:
            return np.zeros(self.n_docs), 0.0
        ceiling = max(idf, 0.0) * (self.bm25.k1 + 1)
        if ceiling == 0:
            return np.zeros(self.n_docs), 0.0
        return np.clip(np.asarray(self.bm25.get_scores([term])) / ceiling, 0.0, 1.0), ceiling

    def _lexical_scores(self, query: str) -> np.ndarray:
        """Weighted BM25, divided by the most a paper could score for this query (so 0..1)."""
        terms, concepts = self._query_concepts(query)
        scores = np.zeros(self.n_docs)
        ceiling = 0.0
        for term in terms:
            normalized, c = self._normalized_term_scores(term)
            w = self._term_weight(term)
            scores += w * c * normalized
            ceiling += w * c
        for _, variants in concepts:
            found = [self._normalized_term_scores(v) for v in variants]
            found = [(n, c) for n, c in found if c > 0]
            if not found:
                continue
            # a paper scores by its best-matching variant; the concept weighs like a typical variant
            c = float(np.mean([c for _, c in found]))
            scores += c * np.max(np.vstack([n for n, _ in found]), axis=0)
            ceiling += c
        return np.clip(scores / ceiling, 0.0, 1.0) if ceiling > 0 else scores

    def _semantic_scores(self, query: str) -> Optional[np.ndarray]:
        model = self._embedding_model() if self.embeddings is not None else None
        if model is None:
            return None
        _, concepts = self._query_concepts(query)
        expansions = [g["readable"] for g in SYNONYMS if g["name"] in {name for name, _ in concepts}]
        text = query + (f" ({'; '.join(expansions)})" if expansions else "")
        q = model.encode([EMBEDDING_QUERY_PREFIX + text], normalize_embeddings=True)[0]
        sims = self.embeddings @ q
        return np.clip((sims - np.median(sims)) / SEMANTIC_FULL_MARGIN, 0.0, 1.0)

    def score_papers(self, query: str) -> Dict[str, float]:
        """Relevance (0..1) of every paper to the query."""
        lexical = self._lexical_scores(query)
        semantic = self._semantic_scores(query)
        combined = lexical if semantic is None else LEXICAL_WEIGHT * lexical + (1 - LEXICAL_WEIGHT) * semantic
        scores = {pid: float(s) for pid, s in zip(self.paper_ids, combined)}
        for pid in self.side_mention_surveys(query):
            scores[pid] *= SURVEY_SIDE_MENTION_FACTOR
        return scores

    def _topic_terms(self, query: str) -> set:
        """The query's specific terms (generic words left out) and all synonym variants."""
        terms, concepts = self._query_concepts(query)
        topic = {t for t in terms if " " not in t and self._term_weight(t) >= 1.0}
        for _, variants in concepts:
            topic |= set(variants)
        return topic

    def side_mention_surveys(self, query: str) -> List[str]:
        """
        Surveys that only touch the query's topic: not in the title, and at most one
        abstract sentence mentions it (e.g. a general IDS survey with one line on federated learning).
        """
        topic = self._topic_terms(query)
        if not topic:
            return []
        side = []
        for pid in self.paper_ids:
            if (self.papers_cache[pid]["paper_type"] or "").lower() != "survey":
                continue
            if self.title_terms.get(pid, set()) & topic:
                continue
            mentions = sum(1 for terms in self.abstract_sentence_terms.get(pid, []) if terms & topic)
            if mentions <= 1:
                side.append(pid)
        return side

    # ------------------------------------------------------------------ search
    @staticmethod
    def _passes_filters(p: Dict[str, Any], year_from, year_to, author, dataset, paper_type) -> bool:
        if year_from is not None and (p["year"] is None or p["year"] < year_from):
            return False
        if year_to is not None and (p["year"] is None or p["year"] > year_to):
            return False
        if author and _fold(author.strip()) not in _fold(p["authors"]):
            return False
        if dataset and dataset.strip().lower() not in {d.lower() for d in p["datasets_used"]}:
            return False
        if paper_type and p["paper_type"] != paper_type:
            return False
        return True

    def _author_matches(self, query: str, candidates: List[str]) -> List[str]:
        """Papers whose author list contains every word of the query (a name search)."""
        words = re.findall(r"[a-z]+", _fold(query))
        if not words:
            return []
        hits = []
        for pid in candidates:
            names = set(re.findall(r"[a-z]+", _fold(self.papers_cache[pid]["authors"])))
            if all(w in names for w in words):
                hits.append(pid)
        return hits

    def search(self, query: str = "", year_from: Optional[int] = None, year_to: Optional[int] = None,
               author: Optional[str] = None, dataset: Optional[str] = None, paper_type: Optional[str] = None,
               sort: str = "relevance", min_score: float = 0.4, max_results: int = 20) -> Dict[str, Any]:
        """
        Filters are applied first; the remaining papers are then ranked against the query.
        - Empty query: every paper that passes the filters (browse).
        - Query equal to a paper title: that paper first, then the related papers.
        - Query that is an author's name: that author's papers.
        - Topic query: rejected unless the topic is covered at all AND the best paper scores at
          least min_score. An accepted query returns every paper scoring at least min_score and,
          if that is fewer than max_results, fills up to max_results with the next-best papers
          (listed in "lower_ids", shown as lower matches).
        Returns {"match_type": exact|topic|author|browse|none, "results": [(paper_id, score|None)],
                 "exact_ids": [paper_id, ...], "lower_ids": [paper_id, ...]}.
        """
        query = (query or "").strip()
        candidates = [pid for pid in self.paper_ids
                      if self._passes_filters(self.papers_cache[pid], year_from, year_to, author, dataset, paper_type)]

        if not query:
            return {"match_type": "browse", "results": self._sorted([(pid, None) for pid in candidates], sort),
                    "exact_ids": [], "lower_ids": []}

        norm_query = normalize_text(query)
        exact = [pid for pid in candidates if self.papers_cache[pid]["normalized_title"] == norm_query]

        if not exact:
            authors = self._author_matches(query, candidates)
            if authors and not self.is_on_topic(query):
                return {"match_type": "author", "results": self._sorted([(pid, None) for pid in authors], sort),
                        "exact_ids": [], "lower_ids": []}
            if not self.is_on_topic(query):
                return {"match_type": "none", "results": [], "exact_ids": [], "lower_ids": []}

        scores = self.score_papers(query)
        ranked = sorted(((pid, round(scores[pid], 4)) for pid in candidates if pid not in exact),
                        key=lambda r: (-scores[r[0]], r[0]))  # raw scores, so strong matches come first
        # Rejection: the query is accepted only if its best paper reaches min_score
        if not exact and (not ranked or scores[ranked[0][0]] < min_score):
            return {"match_type": "none", "results": [], "exact_ids": [], "lower_ids": []}
        # Showing results: every strong match, then lower matches only to fill up to max_results
        strong = [r for r in ranked if scores[r[0]] >= min_score]
        fill = max(0, max_results - len(exact) - len(strong))
        lower = [pid for pid, _ in ranked[len(strong):len(strong) + fill]]
        ranked = strong + ranked[len(strong):len(strong) + fill]
        ranked = self._sorted(ranked, sort)
        if exact:
            ranked = [(pid, 1.0) for pid in exact] + ranked
        return {"match_type": "exact" if exact else "topic", "results": ranked, "exact_ids": exact, "lower_ids": lower}

    def _sorted(self, results: List[Tuple[str, Optional[float]]], sort: str) -> List[Tuple[str, Optional[float]]]:
        def date(pid):
            p = self.papers_cache[pid]
            return (p["year"] or 0, p["month"] or 0)
        if sort == "newest":
            return sorted(results, key=lambda r: (date(r[0]), r[1] or 0), reverse=True)
        if sort == "oldest":
            return sorted(results, key=lambda r: (date(r[0]), -(r[1] or 0)))
        if any(score is not None for _, score in results):
            return sorted(results, key=lambda r: -(r[1] or 0))
        return sorted(results, key=lambda r: date(r[0]), reverse=True)  # no scores: newest first

    def filter_options(self) -> Dict[str, Any]:
        """Values for the search filter menus, with paper counts."""
        papers = self.papers_cache.values()
        years = Counter(p["year"] for p in papers if p["year"])
        datasets = Counter(d for p in papers for d in p["datasets_used"])
        types = Counter(p["paper_type"] for p in papers if p["paper_type"])
        return {
            "years": [{"value": y, "count": years[y]} for y in sorted(years)],
            "datasets": [{"value": d, "count": c} for d, c in sorted(datasets.items(), key=lambda x: (-x[1], x[0].lower()))],
            "paper_types": [{"value": t, "count": types.get(t, 0)} for t in PAPER_TYPES],
        }

    def search_chunks_across_dataset(
        self,
        db: Session,
        query: str,
        top_k: int = 6,
        target_paper_ids: Optional[List[str]] = None,
        sections: Optional[List[str]] = None,
        year_from: Optional[int] = None,
        year_to: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve passage-level evidence chunks across all indexed papers.

        Optional filters, all combined:
        - target_paper_ids: only these papers
        - sections: only passages from these sections (names as in PASSAGE_SECTIONS,
          case ignored), e.g. ["Methodology", "Experiments", "Results"]
        - year_from / year_to: only papers published in this range (inclusive)
        """
        q = db.query(PaperSectionChunk, Paper.title).join(Paper, PaperSectionChunk.paper_id == Paper.paper_id)
        if target_paper_ids:
            q = q.filter(PaperSectionChunk.paper_id.in_(target_paper_ids))
        if sections:
            wanted = {s.strip().lower() for s in sections if s and s.strip()}
            q = q.filter(func.lower(PaperSectionChunk.section_name).in_(wanted))
        if year_from is not None:
            q = q.filter(Paper.publication_year >= year_from)
        if year_to is not None:
            q = q.filter(Paper.publication_year <= year_to)

        chunks = q.all()
        if not chunks:
            return []

        chunk_texts = [f"{c[0].section_name}: {c[0].chunk_text}" for c in chunks]
        try:
            chunk_vectorizer = TfidfVectorizer(stop_words='english', ngram_range=(1, 2))
            chunk_vec = chunk_vectorizer.fit_transform(chunk_texts)
            q_vec = chunk_vectorizer.transform([query])
            sims = cosine_similarity(q_vec, chunk_vec).flatten()

            ranked = []
            for idx, score in enumerate(sims):
                if score > 0.05:
                    chunk, paper_title = chunks[idx]
                    ranked.append({
                        "paper_id": chunk.paper_id,
                        "paper_title": paper_title,
                        "chunk_id": chunk.chunk_id,
                        "section_name": chunk.section_name,
                        "page_number": chunk.page_number,
                        "chunk_text": chunk.chunk_text,
                        "score": float(score)
                    })
            ranked.sort(key=lambda x: x["score"], reverse=True)
            return ranked[:top_k]
        except Exception:
            # Fallback simple substring search
            words = query.lower().split()
            matched = []
            for chunk, paper_title in chunks:
                txt = chunk.chunk_text.lower()
                count = sum(1 for w in words if w in txt)
                if count > 0:
                    matched.append({
                        "paper_id": chunk.paper_id,
                        "paper_title": paper_title,
                        "chunk_id": chunk.chunk_id,
                        "section_name": chunk.section_name,
                        "page_number": chunk.page_number,
                        "chunk_text": chunk.chunk_text,
                        "score": count / len(words)
                    })
            matched.sort(key=lambda x: x["score"], reverse=True)
            return matched[:top_k]

    # ------------------------------------------------------------------ one paper's passages
    def search_paper_passages(self, db: Session, paper_id: str, query: str, top_k: int = 4,
                              exclude_sections: Tuple[str, ...] = ("References",),
                              section_boosts: Optional[Dict[str, float]] = None,
                              chunk_boosts: Optional[Dict[str, float]] = None) -> List[Dict[str, Any]]:
        """
        The passages of ONE paper that best match the query, scored like paper search:
        BM25 (0..1, divided by the best passage) blended with embedding similarity.
        Passages from exclude_sections (References by default) are never returned.
        section_boosts ({"Results": 0.3}) is added to the score of passages from those sections,
        chunk_boosts ({chunk_id: 0.3}) to the score of single passages.
        """
        excluded = {s.lower() for s in exclude_sections}
        chunks = [c for c in db.query(PaperSectionChunk).filter(PaperSectionChunk.paper_id == paper_id)
                  .order_by(PaperSectionChunk.page_number, PaperSectionChunk.chunk_id).all()
                  if (c.section_name or "").lower() not in excluded and (c.chunk_text or "").strip()]
        if not chunks:
            return []
        texts = [f"{c.section_name}: {c.chunk_text}" for c in chunks]
        bm25 = BM25Okapi([bm25_terms(t) or ["_"] for t in texts])
        lexical = np.asarray(bm25.get_scores(bm25_terms(query)), dtype=float)
        lexical = lexical / lexical.max() if lexical.max() > 0 else lexical
        combined = lexical
        semantic = self._passage_similarities(paper_id, [c.chunk_id for c in chunks], texts, query)
        if semantic is not None:
            # similarities spread to 0..1 within this paper, like the paper-level score
            spread = np.clip((semantic - np.median(semantic)) / SEMANTIC_FULL_MARGIN, 0.0, 1.0)
            combined = LEXICAL_WEIGHT * lexical + (1 - LEXICAL_WEIGHT) * spread
        if section_boosts:
            boosts = {k.lower(): v for k, v in section_boosts.items()}
            combined = combined + np.array([boosts.get((c.section_name or "").lower(), 0.0) for c in chunks])
        if chunk_boosts:
            combined = combined + np.array([chunk_boosts.get(c.chunk_id, 0.0) for c in chunks])
        order = np.argsort(-combined, kind="stable")[:top_k]
        return [{"paper_id": paper_id, "chunk_id": chunks[i].chunk_id, "section_name": chunks[i].section_name,
                 "page_number": chunks[i].page_number, "chunk_text": chunks[i].chunk_text, "score": float(combined[i])}
                for i in order if combined[i] > 0]

    def _passage_similarities(self, paper_id: str, chunk_ids: List[str], texts: List[str], query: str) -> Optional[np.ndarray]:
        model = self._embedding_model()
        if model is None:
            return None
        cache = self.__dict__.setdefault("_passage_vectors", {})
        key = (paper_id, tuple(chunk_ids))
        if key not in cache:
            if len(cache) > 32:  # a few recently chatted papers are enough
                cache.pop(next(iter(cache)))
            cache[key] = model.encode(texts, normalize_embeddings=True, batch_size=16)
        q = model.encode([EMBEDDING_QUERY_PREFIX + query], normalize_embeddings=True)[0]
        return cache[key] @ q


# Section names passages can carry (see ingestion.SECTION_HEADINGS); text before the
# first recognised heading is "General Content"
PASSAGE_SECTIONS = ["General Content", "Abstract", "Introduction", "Related Work", "Methodology", "Dataset",
                    "Experiments", "Results", "Limitations", "Future Scope", "Conclusion", "References"]

# Global singleton instance
hybrid_index = HybridVectorIndex()
