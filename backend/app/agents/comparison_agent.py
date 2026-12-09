"""
Agent 3 — Comparison Agent

Lines up MIN_COMPARISON_PAPERS to MAX_COMPARISON_PAPERS papers side by side (year, venue,
type, methodology, datasets, key figures, limitations, future work, each with its pages) and
builds findings from the selected papers only:
- shared and different datasets (from each paper's datasets_used list)
- shared and different method families (found in the methodology fields)
- results side by side, only for papers that share a dataset
- limitation / future-work themes that appear in more than one paper
A category with nothing to report says so; no finding is fixed text.
"""
import logging
import re
import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.models.analysis import PaperAnalysis
from backend.app.models.comparison import ComparisonRun
from backend.app.models.paper import Paper
from backend.app.schemas.comparison import (
    ComparedField,
    ComparisonResponse,
    Compatibility,
    Finding,
    FindingGroup,
    PageRef,
    PaperComparisonColumn,
    ResultRow,
    SharedDatasetResults,
)
from backend.app.services.ingestion import current_corpus_version
from backend.app.services.summary_fields import NOT_APPLICABLE_SURVEY, NOT_REPORTED, split_sentences

logger = logging.getLogger(__name__)

PREVIEW_CHARS = 320  # whole sentences up to about this long are shown before "Show more"

# Method families looked for in the methodology fields: (label, pattern)
METHOD_FAMILIES: List[Tuple[str, str]] = [
    ("CNN", r'\bCNNs?\b|convolutional neural|\bConvNets?\b'),
    ("BiLSTM", r'\bbi-?LSTMs?\b|bi-?directional (?:LSTM|long short)'),
    ("LSTM", r'(?<!bi-)\bLSTMs?\b|long short[- ]term memory'),
    ("GRU", r'\b(?:bi-?)?GRUs?\b|gated recurrent'),
    ("RNN", r'\bRNNs?\b|recurrent neural'),
    ("Transformer", r'\btransformers?\b|\bBERT\b|\bViT\b'),
    ("Attention", r'\battention\b'),
    ("Autoencoder", r'auto-?encoders?\b|\bVAE\b|\bAE\b'),
    ("GAN", r'\bGANs?\b|generative adversarial'),
    ("GNN", r'\bGNNs?\b|\bGCNs?\b|\bGATs?\b|graph (?:neural|convolutional|attention) networks?|graphsage'),
    ("Federated learning", r'federated'),
    ("Transfer learning", r'transfer learning|pre-?trained'),
    ("Reinforcement learning", r'reinforcement learning|\bDQN\b|q-learning'),
    ("Deep belief network", r'deep belief|\bDBNs?\b'),
    ("MLP / DNN", r'\bMLPs?\b|multi-?layer perceptron|\bDNNs?\b|fully connected (?:neural )?network'),
    ("Random forest", r'random forests?|\bRF\b'),
    ("Decision tree", r'decision trees?|\bC4\.5\b|\bC5(?:\.0)?\b|\bCART\b|\bID3\b'),
    ("J48", r'\bJ48\b'),
    ("XGBoost", r'xgboost'),
    ("Gradient boosting", r'gradient[- ]boost\w*|lightgbm|catboost|\bGBDT\b|\bGBM\b'),
    ("AdaBoost", r'adaboost|adaptive boosting'),
    ("SVM", r'\bSVMs?\b|support vector'),
    ("KNN", r'\bk-?NN\b|nearest neighbou?rs?'),
    ("Naive Bayes", r'na[iï]ve bayes'),
    ("Logistic regression", r'logistic regression'),
    ("Ensemble / stacking", r'\bensembles?\b|\bstacking\b|\bstacked generali[sz]ation\b|\bbagging\b|\bvoting (?:classifier|ensemble)\b'),
    ("k-means", r'\bk-?means\b'),
    ("Clustering", r'\bclustering\b|\bDBSCAN\b'),
    ("Isolation forest", r'isolation forest'),
    ("One-class model", r'one-class'),
    ("PCA", r'\bPCA\b|principal component'),
    ("Feature selection", r'feature selection|information gain|chi-?square|mutual information|recursive feature elimination|\bRFE\b'),
    ("Genetic algorithm", r'genetic algorithms?|\bGA\b'),
    ("PSO", r'particle swarm|\bPSO\b'),
    ("Blockchain", r'blockchain'),
]
_METHOD_RES = [(label, re.compile(p, re.IGNORECASE)) for label, p in METHOD_FAMILIES]

# Themes looked for in limitations and future work: (label, pattern)
THEMES: List[Tuple[str, str]] = [
    ("evaluation on few or older datasets", r'single dataset|one dataset|only (?:one|a single|two) datasets?|more datasets|other datasets|'
                                             r'additional datasets|outdated|older datasets?|new(?:er)? datasets|different datasets|real[- ]world data'),
    ("real-time use and deployment", r'real[- ]time|deploy\w*|online|production|live (?:network|traffic)|in practice'),
    ("computational cost and resources", r'computational|complexity|resource[- ]constrained|resources|latency|overhead|memory|training time|lightweight|energy'),
    ("class imbalance and rare attacks", r'imbalance\w*|minority class|rare (?:attack|class)|under-?represented|few samples'),
    ("new and unknown (zero-day) attacks", r'zero-?day|unknown attacks?|unseen attacks?|novel attacks?|new attacks?|emerging attacks?'),
    ("adversarial robustness", r'adversarial|evasion|poisoning'),
    ("explainability", r'explainab\w*|interpretab\w*|\bXAI\b|black[- ]box'),
    ("encrypted traffic", r'encrypt\w*'),
    ("scalability", r'scalab\w*|large[- ]scale|high[- ]speed|big data'),
    ("privacy", r'privacy|private data'),
    ("changing traffic (concept drift)", r'concept drift|drift|evolving|changing (?:traffic|network|patterns)'),
    ("labelled data", r'label(?:l)?ed data|labels?\b.{0,20}(?:scarce|costly|expensive)|unlabel(?:l)?ed|semi-?supervised'),
    ("false positives", r'false (?:positive|alarm)s?'),
    ("generalisation to other networks", r'generali[sz]\w*|other (?:networks|domains|environments)|cross-?domain|transferab\w*'),
    ("hyperparameter tuning", r'hyper-?parameters?|tuning'),
    ("feature engineering and selection", r'feature (?:selection|engineering|extraction)'),
]
_THEME_RES = [(label, re.compile(p, re.IGNORECASE)) for label, p in THEMES]


def _norm_dataset(name: str) -> str:
    return re.sub(r'[\s_\-]+', '', (name or '').lower())


def _short_name(paper: Paper) -> str:
    """'Smith et al. (2020)' from the author list; the title's first words when there are no authors."""
    first = re.split(r'\s*(?:,|;|\band\b|&)\s*', (paper.authors or '').strip())[0].strip()
    surname = first.split()[-1] if first else ""
    if surname and len(surname) > 1:
        many = len(re.split(r'\s*(?:,|;|\band\b|&)\s*', paper.authors.strip())) > 1
        return f"{surname}{' et al.' if many else ''} ({paper.publication_year or 'n.d.'})"
    words = (paper.title or paper.paper_id).split()
    return " ".join(words[:5]) + ("…" if len(words) > 5 else "") + f" ({paper.publication_year or 'n.d.'})"


def _preview(text: str, max_chars: int = PREVIEW_CHARS) -> str:
    """The first whole sentences of a field, up to about max_chars (never cut mid-sentence)."""
    if len(text) <= max_chars:
        return text
    out = ""
    for sent in split_sentences(text):
        if out and len(out) + 1 + len(sent) > max_chars:
            break
        out = f"{out} {sent}" if out else sent
    return out or text  # a single very long sentence is shown whole


def _status(text: str) -> str:
    if text == NOT_APPLICABLE_SURVEY or text.startswith("Not applicable"):
        return "not_applicable"
    if not text or text == NOT_REPORTED or text.startswith(("Not found", "Not reported")):
        return "not_reported"
    return "reported"


def _refs(source: Optional[Dict[str, Any]], only: Optional[Sequence[str]] = None) -> List[PageRef]:
    refs = []
    for r in (source or {}).get("refs", []):
        if only is not None and not any(r.get("section", "").startswith(o) for o in only):
            continue
        refs.append(PageRef(page_number=r["page"], section_name=r["section"]))
    return refs


def _field(text: Optional[str], source: Optional[Dict[str, Any]], refs: Optional[List[PageRef]] = None) -> ComparedField:
    text = (text or "").strip() or NOT_REPORTED
    source = source or {}
    return ComparedField(
        text=text,
        preview=_preview(text),
        status=_status(text),
        page_refs=_refs(source) if refs is None else refs,
        needs_review=bool(source.get("needs_review")),
        review_reason=source.get("review_reason", "") or "",
    )


# "99.69% accuracy on NSL-KDD" -> ("99.69%", "accuracy")
_FIGURE = re.compile(r'(\d+(?:\.\d+)?%?)\s+([A-Za-z][A-Za-z0-9\- ]*?)(?=\s+on\b|\s*\(|\s*[;,|]|\s*$)')
_KEY_FIGURES = re.compile(r'^Key figures: (.*?)\.(?=\s+[A-Z]|\s*$)', re.DOTALL)


def key_figures_text(results_text: Optional[str]) -> Optional[str]:
    """The 'Key figures: ...' part of a results field, or None."""
    m = _KEY_FIGURES.match((results_text or "").strip())
    return m.group(1).strip() if m else None


def methods_in(*texts: Optional[str]) -> List[str]:
    """Method families named in any of the texts (methodology field, title, abstract)."""
    usable = " \n ".join(t for t in texts if t and _status(t) == "reported")
    return [label for label, rx in _METHOD_RES if rx.search(usable)] if usable else []


def themes_in(text: str) -> List[str]:
    if _status(text or "") != "reported":
        return []
    return [label for label, rx in _THEME_RES if rx.search(text)]


def _names(ids: Sequence[str], names: Dict[str, str]) -> str:
    items = [names[i] for i in ids]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


class ComparisonAgent:
    def run(self, db: Session, paper_ids: List[str]) -> ComparisonResponse:
        lo, hi = settings.MIN_COMPARISON_PAPERS, settings.MAX_COMPARISON_PAPERS
        if not lo <= len(paper_ids) <= hi:
            raise ValueError(f"Pick {lo} to {hi} papers to compare (received {len(paper_ids)}).")
        if len(set(paper_ids)) != len(paper_ids):
            raise ValueError("Each paper can be picked only once.")

        by_id = {p.paper_id: p for p in db.query(Paper).filter(Paper.paper_id.in_(paper_ids)).all()}
        missing = [pid for pid in paper_ids if pid not in by_id]
        if missing:
            raise ValueError(f"Papers not found: {', '.join(missing)}")
        papers = [by_id[pid] for pid in paper_ids]  # keep the order the user picked
        analyses = {a.paper_id: a for a in db.query(PaperAnalysis).filter(PaperAnalysis.paper_id.in_(paper_ids)).all()}

        columns = [self._column(p, analyses.get(p.paper_id)) for p in papers]
        names = {c.paper_id: c.short_name for c in columns}
        compatibility = self._compatibility(columns, names)
        side_by_side = self._results_side_by_side(columns, compatibility, analyses)
        findings = [
            self._dataset_findings(columns, names),
            self._method_findings(columns, names),
            self._result_findings(side_by_side, compatibility, names),
            self._theme_findings(columns, names),
        ]

        version = current_corpus_version(db)
        comparison_id = f"cmp_{uuid.uuid4().hex[:12]}"
        response = ComparisonResponse(
            comparison_id=comparison_id,
            paper_ids=paper_ids,
            corpus_version=version.version_id if version else None,
            matrix=columns,
            findings=findings,
            results_side_by_side=side_by_side,
            compatibility=compatibility,
            comparability_notes=compatibility.notes,
        )
        try:
            db.add(ComparisonRun(
                comparison_id=comparison_id,
                selected_paper_ids=paper_ids,
                model_version="comparison-v2",
                comparison_matrix=[c.model_dump() for c in columns],
                cross_paper_synthesis={"findings": [g.model_dump() for g in findings],
                                       "results_side_by_side": [s.model_dump() for s in side_by_side]},
                comparability_notes=compatibility.notes,
                evidence_references=[{"paper_id": c.paper_id, "field": key, **r.model_dump()}
                                     for c in columns for key in ("methodology", "key_figures")
                                     for r in getattr(c, key).page_refs],
                corpus_version=response.corpus_version,
            ))
            db.commit()
        except Exception as e:  # the comparison is still returned if it can't be saved
            db.rollback()
            logger.warning(f"Failed to save ComparisonRun: {e}")
        return response

    # ------------------------------------------------------------------ columns
    def _column(self, p: Paper, a: Optional[PaperAnalysis]) -> PaperComparisonColumn:
        sources = (a.field_sources if a else None) or {}
        is_survey = (p.paper_type or "").lower() == "survey"
        results = a.findings_results if a else None
        figures = key_figures_text(results)
        if is_survey:
            key_fig = _field(NOT_APPLICABLE_SURVEY, None)
        elif figures:
            src = sources.get("results") or {}
            key_fig = _field(figures, src)
        else:
            key_fig = _field(NOT_REPORTED if _status(results or "") != "reported" else
                             "No key figures were extracted; see the paper's results.", sources.get("results"))
        methodology = a.methodology if a else None
        datasets_text = ", ".join(p.datasets_used or []) or (a.dataset if a else None)
        return PaperComparisonColumn(
            paper_id=p.paper_id,
            title=p.title,
            short_name=_short_name(p),
            publication_year=p.publication_year,
            venue=p.venue,
            paper_type=p.paper_type,
            is_survey=is_survey,
            datasets_used=list(p.datasets_used or []),
            methods=[] if is_survey else methods_in(methodology, p.title, p.abstract),
            methodology=_field(methodology, sources.get("methodology")),
            datasets=_field(NOT_APPLICABLE_SURVEY if is_survey and not p.datasets_used else datasets_text, sources.get("datasets")),
            key_figures=key_fig,
            limitations=_field(a.limitations if a else None, sources.get("limitations")),
            future_work=_field(a.future_scope if a else None, sources.get("future_work")),
        )

    # ------------------------------------------------------------------ compatibility
    def _compatibility(self, columns: List[PaperComparisonColumn], names: Dict[str, str]) -> Compatibility:
        surveys = [c.paper_id for c in columns if c.is_survey]
        experimental = [c for c in columns if not c.is_survey]
        users: Dict[str, List[str]] = {}
        display: Dict[str, str] = {}
        for c in experimental:
            for d in c.datasets_used:
                key = _norm_dataset(d)
                if key and c.paper_id not in users.setdefault(key, []):
                    users[key].append(c.paper_id)
                    display.setdefault(key, d)
        shared = {display[k]: ids for k, ids in users.items() if len(ids) >= 2}
        notes = []
        for sid in surveys:
            notes.append(f"{names[sid]} is a survey; its results are not compared with the experimental papers.")
        if len(experimental) < 2:
            notes.append("Fewer than two experimental papers are selected, so no results are compared.")
        elif not shared:
            notes.append("No dataset is shared by the selected papers, so their numbers can't be compared directly: "
                         "each was measured on different data.")
        else:
            outside = [c.paper_id for c in experimental if not any(c.paper_id in ids for ids in shared.values())]
            for d, ids in shared.items():
                notes.append(f"{_names(ids, names)} share {d}; their figures on it are shown side by side "
                             "(splits and settings may still differ).")
            if outside:
                notes.append(f"{_names(outside, names)} share{'s' if len(outside) == 1 else ''} no dataset with the others, "
                             "so their numbers are not compared.")
        return Compatibility(comparable=bool(shared), shared_datasets=shared, survey_ids=surveys, notes=notes)

    # ------------------------------------------------------------------ results
    def _results_side_by_side(self, columns, compatibility: Compatibility, analyses) -> List[SharedDatasetResults]:
        by_id = {c.paper_id: c for c in columns}
        out = []
        for dataset, ids in compatibility.shared_datasets.items():
            rows = []
            for pid in ids:
                c = by_id[pid]
                figures = key_figures_text(analyses[pid].findings_results) if pid in analyses else None
                if not figures:
                    rows.append(ResultRow(paper_id=pid, figures="No key figures were extracted.", figures_on_dataset=False))
                    continue
                parts = [f.strip() for f in figures.split(";") if f.strip()]
                rx = re.compile(re.escape(dataset).replace(r"\-", r"[\s\-]?"), re.IGNORECASE)
                on_dataset = [f for f in parts if rx.search(f)]
                rows.append(ResultRow(
                    paper_id=pid,
                    figures="; ".join(on_dataset or parts),
                    figures_on_dataset=bool(on_dataset) or len(c.datasets_used) == 1,
                    page_refs=c.key_figures.page_refs,
                ))
            out.append(SharedDatasetResults(dataset=dataset, rows=rows))
        return out

    # ------------------------------------------------------------------ findings
    def _dataset_findings(self, columns, names) -> FindingGroup:
        group = FindingGroup(key="datasets", title="Datasets")
        experimental = [c for c in columns if not c.is_survey]
        users: Dict[str, List[str]] = {}
        display: Dict[str, str] = {}
        for c in experimental:
            for d in c.datasets_used:
                key = _norm_dataset(d)
                if key and c.paper_id not in users.setdefault(key, []):
                    users[key].append(c.paper_id)
                    display.setdefault(key, d)
        for key, ids in users.items():
            if len(ids) >= 2:
                group.findings.append(Finding(text=f"{display[key]} is used by {_names(ids, names)}.", paper_ids=ids))
        for c in experimental:
            own = [display[_norm_dataset(d)] for d in c.datasets_used if len(users.get(_norm_dataset(d), [])) == 1]
            if own:
                group.findings.append(Finding(text=f"Only {names[c.paper_id]} uses {', '.join(own)}.", paper_ids=[c.paper_id]))
        for c in experimental:
            if c.datasets_used:
                continue
            detected = c.datasets.text if c.datasets.status == "reported" else ""
            text = f"{names[c.paper_id]} has no dataset in the collection's dataset list, so it is not matched with the others"
            if detected and len(detected) <= 120:
                text += f" (its summary mentions: {detected})"
            group.findings.append(Finding(text=text + ".", paper_ids=[c.paper_id]))
        if not group.findings:
            group.empty_note = "No experimental paper is selected, so there are no datasets to compare."
        return group

    def _method_findings(self, columns, names) -> FindingGroup:
        group = FindingGroup(key="methods", title="Methods")
        with_methods = [c for c in columns if c.methods]
        users: Dict[str, List[str]] = {}
        for c in with_methods:
            for m in c.methods:
                users.setdefault(m, []).append(c.paper_id)
        for m, ids in users.items():
            if len(ids) >= 2:
                group.findings.append(Finding(text=f"{m} appears in the title, abstract or methodology of {_names(ids, names)}.", paper_ids=ids))
        for c in with_methods:
            own = [m for m in c.methods if len(users[m]) == 1]
            if own:
                group.findings.append(Finding(text=f"Only {names[c.paper_id]} uses {', '.join(own)}.", paper_ids=[c.paper_id]))
        no_methods = [c.paper_id for c in columns if not c.methods and not c.is_survey]
        if no_methods and group.findings:
            group.findings.append(Finding(
                text=f"No known method family was found in the title, abstract or methodology of {_names(no_methods, names)}.", paper_ids=no_methods))
        surveys = [c.paper_id for c in columns if c.is_survey]
        if surveys and group.findings:
            group.findings.append(Finding(
                text=f"{_names(surveys, names)} {'is a survey' if len(surveys) == 1 else 'are surveys'} with no method of {'its' if len(surveys) == 1 else 'their'} own.",
                paper_ids=surveys))
        if not group.findings:
            group.empty_note = "No known method family (CNN, LSTM, random forest …) was found in the titles, abstracts or methodology fields."
        return group

    def _result_findings(self, side_by_side: List[SharedDatasetResults], compatibility: Compatibility, names) -> FindingGroup:
        group = FindingGroup(key="results", title="Results on shared datasets")
        for block in side_by_side:
            stated = [r for r in block.rows if r.figures_on_dataset and not r.figures.startswith("No key figures")]
            if stated:
                # the numbers themselves are shown once, in the results table; the finding points to it
                per_metric: Dict[str, List[str]] = {}
                for r in stated:
                    for _value, metric in _FIGURE.findall(r.figures):
                        metric = metric.strip().lower()
                        if r.paper_id not in per_metric.get(metric, []):
                            per_metric.setdefault(metric, []).append(r.paper_id)
                shared_metrics = {m: ids for m, ids in per_metric.items() if len(ids) >= 2}
                text = (f"{_names([r.paper_id for r in stated], names)} report figures on {block.dataset}; "
                        f"they are lined up in the \"Results on shared datasets\" table above")
                if shared_metrics:
                    text += " (same metric: " + "; ".join(f"{m} for {_names(ids, names)}" for m, ids in shared_metrics.items()) + ")"
                group.findings.append(Finding(text=text + ".", paper_ids=[r.paper_id for r in stated]))
                if len(stated) >= 2 and not shared_metrics:
                    group.findings.append(Finding(
                        text=f"The papers report different metrics on {block.dataset}, so no single number can be set side by side.",
                        paper_ids=[r.paper_id for r in stated]))
            unclear = [r.paper_id for r in block.rows if r not in stated]
            if unclear:
                group.findings.append(Finding(
                    text=f"{_names(unclear, names)} use{'s' if len(unclear) == 1 else ''} {block.dataset}, but no figures "
                         f"were extracted for it, so {'its' if len(unclear) == 1 else 'their'} results on it can't be lined up.",
                    paper_ids=unclear))
        if not group.findings:
            group.empty_note = ("No dataset is shared by the selected experimental papers, so their results are not compared."
                                if not compatibility.comparable else "No figures were extracted for the shared datasets.")
        return group

    def _theme_findings(self, columns, names) -> FindingGroup:
        group = FindingGroup(key="limitations_future", title="Shared limitation and future-work themes")
        seen: Dict[str, Dict[str, List[str]]] = {}
        for c in columns:
            for where, field in (("limitations", c.limitations), ("future work", c.future_work)):
                for theme in themes_in(field.text):
                    seen.setdefault(theme, {}).setdefault(c.paper_id, [])
                    if where not in seen[theme][c.paper_id]:
                        seen[theme][c.paper_id].append(where)
        for theme, per_paper in seen.items():
            if len(per_paper) < 2:
                continue
            ids = [c.paper_id for c in columns if c.paper_id in per_paper]
            detail = "; ".join(f"{names[pid]} ({' and '.join(per_paper[pid])})" for pid in ids)
            group.findings.append(Finding(text=f"{theme[0].upper() + theme[1:]} — {detail}.", paper_ids=ids))
        if not group.findings:
            missing = [c.paper_id for c in columns
                       if c.limitations.status != "reported" and c.future_work.status != "reported"]
            note = "No limitation or future-work theme appears in more than one of the selected papers."
            if missing:
                note += f" ({_names(missing, names)} state{'s' if len(missing) == 1 else ''} neither.)"
            group.empty_note = note
        return group


comparison_agent = ComparisonAgent()
