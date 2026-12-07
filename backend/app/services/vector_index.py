import re
import difflib
from typing import List, Dict, Any, Tuple, Optional
import numpy as np
import math
from collections import Counter
from sqlalchemy.orm import Session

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


# A query is "on topic" for a paper only if the paper covers this share of the
# query's IDF-weighted meaning; generic words like "deep learning" weigh little.
TOPIC_COVERAGE_MIN = 0.70

# Related papers: blend of title and abstract similarity, and a paper is kept only
# if it scores at least this share of the best match (cuts the weak long tail).
RELATED_TITLE_WEIGHT = 0.5
RELATED_RELATIVE_MIN = 0.70

# Journal front-matter ("Received 4 March 2025 Accepted ...") that falsely links unrelated papers
_PUBLISHING_BOILERPLATE = re.compile(
    r"\b(received|revised|accepted|available online|published|article history|copyright|"
    r"licen[cs]e[ds]?|creative commons|doi|vol|volume|issue|issn|journal|corresponding author|"
    r"e-?mail|keywords|january|february|march|april|may|june|july|august|september|october|"
    r"november|december|\d+)\b",
    re.IGNORECASE,
)


def strip_publishing_boilerplate(text: str) -> str:
    return _PUBLISHING_BOILERPLATE.sub(" ", text or "")


from backend.app.models.paper import Paper
from backend.app.models.chunk import PaperSectionChunk
from backend.app.services.ingestion import normalize_text

class HybridVectorIndex:
    """
    Hybrid Lexical (Token/BM25) and Semantic (TF-IDF Vector Space) Index.
    Provides seed-paper exact/fuzzy matching, related-paper ranking,
    and passage-level chunk retrieval across the entire dataset.
    """
    def __init__(self):
        # Titles and abstracts are vectorized separately and blended, so a paper's
        # stated topic isn't drowned out by boilerplate shared by every IDS paper.
        self.title_vectorizer = TfidfVectorizer(
            stop_words='english',
            ngram_range=(1, 1),  # bigrams dilute the few topic words two titles share
            sublinear_tf=True,
            max_features=None,
            max_df=0.8
        )
        self.abstract_vectorizer = TfidfVectorizer(
            stop_words='english',
            ngram_range=(1, 2),
            sublinear_tf=True,
            max_features=None,
            min_df=2,
            max_df=0.8
        )
        self.paper_ids: List[str] = []
        self.related_sim = None  # paper x paper relevance matrix
        self.papers_cache: Dict[str, Dict[str, Any]] = {}
        self.is_fitted = False
        # Topic-relevance statistics: document frequency of content words
        self.token_df: Counter = Counter()
        self.paper_tokens: Dict[str, Dict[str, set]] = {}
        self.n_docs = 0

    def build_index(self, db: Session):
        """Fit index on all indexed papers and their extracted contents."""
        papers = db.query(Paper).all()
        if not papers:
            self.is_fitted = False
            return

        titles = []
        abstracts = []
        self.paper_ids = []
        self.papers_cache = {}

        for p in papers:
            self.paper_ids.append(p.paper_id)
            self.papers_cache[p.paper_id] = {
                "paper_id": p.paper_id,
                "title": p.title,
                "normalized_title": p.normalized_title,
                "year": p.publication_year,
                "authors": p.authors,
                "abstract": p.abstract or "",
                "methodology_summary": p.methodology_summary or "",
                "file_name": p.file_name,
                "full_text_available": p.full_text_available,
                "access_status": p.access_status,
                "doi": p.doi,
                "source_url": p.publisher_source_url
            }
            titles.append(p.title or "")
            abstracts.append(strip_publishing_boilerplate(f"{p.abstract or ''} {p.methodology_summary or ''}"))

        self.token_df = Counter()
        self.paper_tokens = {}
        for p in papers:
            title_toks = content_tokens(p.title)
            doc_toks = title_toks | content_tokens(f"{p.abstract or ''} {p.methodology_summary or ''}")
            self.paper_tokens[p.paper_id] = {"title": title_toks, "doc": doc_toks}
            self.token_df.update(doc_toks)
        self.n_docs = len(papers)

        title_matrix = self.title_vectorizer.fit_transform(titles)
        abstract_matrix = self.abstract_vectorizer.fit_transform(abstracts)
        self.related_sim = (
            RELATED_TITLE_WEIGHT * cosine_similarity(title_matrix, title_matrix)
            + (1 - RELATED_TITLE_WEIGHT) * cosine_similarity(abstract_matrix, abstract_matrix)
        )
        self.is_fitted = True

    def _idf(self, token: str) -> float:
        """Rarity weight of a word in the dataset; unseen words get the maximum weight."""
        return math.log((1 + self.n_docs) / (1 + self.token_df.get(token, 0))) + 1.0

    def _coverage(self, query_tokens: set, target_tokens: set) -> float:
        """Share of the query's distinctive (IDF-weighted) meaning found in target_tokens."""
        total = sum(self._idf(t) for t in query_tokens)
        if total == 0:
            return 0.0
        return sum(self._idf(t) for t in query_tokens & target_tokens) / total

    def query_tokens(self, query: str) -> set:
        """Query content words, with typos folded onto the closest dataset word ('detecton' -> 'detection')."""
        vocab = list(self.token_df)
        fixed = set()
        for tok in content_tokens(query):
            if tok not in self.token_df and len(tok) >= 5:
                close = difflib.get_close_matches(tok, vocab, n=1, cutoff=0.85)
                if close:
                    tok = close[0]
            fixed.add(tok)
        return fixed

    def query_topic_coverage(self, query: str) -> float:
        """How much of the query's distinctive meaning exists anywhere in the dataset."""
        q = self.query_tokens(query)
        return self._coverage(q, set(self.token_df)) if q else 0.0

    def find_seed_paper(self, query_title: str) -> Dict[str, Any]:
        """
        Agent 1 Seed Paper Matching:
        1. Exact normalized title match.
        2. Fuzzy title matching.
        If ambiguity detected (multiple matches with close similarity > 0.70),
        return candidate matches for user disambiguation.
        """
        norm_query = normalize_text(query_title)
        if not norm_query:
            return {"status": "no_match", "candidates": [], "seed": None}

        # 1. Exact match
        for pid, p in self.papers_cache.items():
            if p["normalized_title"] == norm_query:
                return {
                    "status": "matched",
                    "seed": p,
                    "match_type": "exact",
                    "similarity": 1.0,
                    "candidates": []
                }

        # 2. Topic gate: the query's distinctive words must exist in the dataset at all
        query_tokens = self.query_tokens(query_title)
        if not query_tokens or self._coverage(query_tokens, set(self.token_df)) < TOPIC_COVERAGE_MIN:
            return {"status": "no_match", "candidates": [], "seed": None}

        # 3. Fuzzy title similarity, restricted to papers that cover the query's topic
        scores = []
        on_topic = []
        for pid, p in self.papers_cache.items():
            toks = self.paper_tokens.get(pid, {"title": set(), "doc": set()})
            doc_coverage = self._coverage(query_tokens, toks["doc"])
            if doc_coverage < TOPIC_COVERAGE_MIN:
                continue
            on_topic.append((pid, doc_coverage, p))

            # SequenceMatcher ratio
            ratio = difflib.SequenceMatcher(None, norm_query, p["normalized_title"]).ratio()

            # IDF-weighted share of the query found in the title
            title_coverage = self._coverage(query_tokens, toks["title"])

            # Combined heuristic score
            combined = (ratio * 0.6) + (title_coverage * 0.4)
            if combined > 0.40:
                scores.append((pid, combined, p))

        scores.sort(key=lambda x: x[1], reverse=True)

        if not scores:
            if not on_topic:
                return {"status": "no_match", "candidates": [], "seed": None}
            # Topic-style query: no title resembles it, but these papers cover the topic
            on_topic.sort(key=lambda x: x[1], reverse=True)
            return {
                "status": "ambiguous",
                "seed": None,
                "candidates": [
                    {
                        "paper_id": p["paper_id"],
                        "title": p["title"],
                        "publication_year": p["year"],
                        "similarity_score": round(float(cov), 3)
                    }
                    for _, cov, p in on_topic[:5]
                ]
            }

        top_id, top_score, top_paper = scores[0]

        # Check for ambiguity: if 2nd candidate is close to 1st candidate
        if len(scores) > 1:
            second_id, second_score, second_paper = scores[1]
            if top_score < 0.88 and (top_score - second_score < 0.15) and top_score > 0.45:
                # Ambiguous match: Return candidates
                candidates = [
                    {
                        "paper_id": s[2]["paper_id"],
                        "title": s[2]["title"],
                        "publication_year": s[2]["year"],
                        "similarity_score": round(float(s[1]), 3)
                    }
                    for s in scores[:5]
                ]
                return {
                    "status": "ambiguous",
                    "seed": None,
                    "candidates": candidates
                }

        if top_score >= 0.50:
            return {
                "status": "matched",
                "seed": top_paper,
                "match_type": "high_confidence",
                "similarity": round(float(top_score), 3),
                "candidates": []
            }

        # If lower than 0.50, treat as candidates for selection or no match
        candidates = [
            {
                "paper_id": s[2]["paper_id"],
                "title": s[2]["title"],
                "publication_year": s[2]["year"],
                "similarity_score": round(float(s[1]), 3)
            }
            for s in scores[:5]
        ]
        return {
            "status": "ambiguous",
            "seed": None,
            "candidates": candidates
        }

    def retrieve_related_papers(
        self,
        seed_paper_id: str,
        threshold: float = 0.12,
        top_k: int = 15
    ) -> List[Dict[str, Any]]:
        """
        Rank and retrieve related papers based on semantic similarity to seed paper.
        Returns only papers that meet the relevance threshold and score at least
        RELATED_RELATIVE_MIN of the best match.
        """
        if not self.is_fitted or seed_paper_id not in self.papers_cache:
            return []

        seed_idx = self.paper_ids.index(seed_paper_id)
        similarities = self.related_sim[seed_idx]
        seed_title = self.papers_cache[seed_paper_id]["normalized_title"]

        # Best score per distinct title: the seed itself and duplicate copies are skipped
        best: Dict[str, Tuple[float, str]] = {}
        for idx, score in enumerate(similarities):
            pid = self.paper_ids[idx]
            norm_title = self.papers_cache[pid]["normalized_title"]
            if pid == seed_paper_id or norm_title == seed_title:
                continue
            if norm_title not in best or score > best[norm_title][0]:
                best[norm_title] = (float(score), pid)

        if not best:
            return []
        cutoff = max(threshold, RELATED_RELATIVE_MIN * max(s for s, _ in best.values()))

        results = []
        for score, pid in best.values():
            if score >= cutoff:
                p = self.papers_cache[pid]
                results.append({
                    "paper_id": p["paper_id"],
                    "title": p["title"],
                    "authors": p["authors"],
                    "publication_year": p["year"],
                    "abstract": p["abstract"],
                    "methodology_summary": p["methodology_summary"],
                    "doi": p["doi"],
                    "source_url": p["source_url"],
                    "full_text_available": p["full_text_available"],
                    "access_status": p["access_status"],
                    "relevance_score": round(float(score), 4),
                    "evidence_references": [f"Semantic similarity {round(float(score)*100, 1)}% based on intrusion detection architecture and feature space."],
                    "full_paper_url": f"/api/papers/{p['paper_id']}/pdf"
                })

        # Sort descending by relevance score
        results.sort(key=lambda x: x["relevance_score"], reverse=True)
        return results[:top_k]

    def search_chunks_across_dataset(
        self,
        db: Session,
        query: str,
        top_k: int = 6,
        target_paper_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Retrieve passage-level evidence chunks across all indexed papers.
        """
        q = db.query(PaperSectionChunk, Paper.title).join(Paper, PaperSectionChunk.paper_id == Paper.paper_id)
        if target_paper_ids:
            q = q.filter(PaperSectionChunk.paper_id.in_(target_paper_ids))
        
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

# Global singleton instance
hybrid_index = HybridVectorIndex()
