"""
Structured paper summaries, taken only from the paper's own text.

Every field records where it came from (page + section) and whether a person should
check it: a field is flagged when it was picked from loose sentences elsewhere in the
paper instead of from the section that normally holds it.
"""
import re
from typing import Any, Dict, List, Optional, Sequence

from backend.app.services.ingestion import (
    KNOWN_DATASETS,
    _ABBREVIATIONS,
    _CUES,
    _OTHER_WORK,
    _THIS_WORK as _THIS_WORK_BASE,
    clean_ligatures,
    detect_section_heading,
    strip_running_headers,
)

# Sentences about the paper itself (surveys and reviews call themselves that)
_THIS_WORK = re.compile(rf'(?:{_THIS_WORK_BASE.pattern})|\bthis (?:survey|review|systematic review|tutorial)\b', re.IGNORECASE)

NOT_REPORTED = "Not reported in the paper."
NOT_APPLICABLE_SURVEY = "Not applicable (survey)"
MAX_FIELD_CHARS = 2500
SUMMARY_VERSION = "grounded-v3"

FIELDS = [
    ("research_problem", "Research problem"),
    ("contribution", "Contribution"),
    ("methodology", "Methodology"),
    ("datasets", "Datasets"),
    ("experimental_setup", "Experimental setup"),
    ("results", "Results"),
    ("limitations", "Limitations"),
    ("future_work", "Future work"),
]
SURVEY_NOT_APPLICABLE = {"methodology", "datasets", "experimental_setup", "results"}

# Text about other people's work, never used for a paper's own fields
NOT_OWN_SECTIONS = {"Related Work", "References"}
# Only the reference list heading itself (not acknowledgements, funding, ...)
_REFERENCE_LIST_HEADING = re.compile(r'^\s*(?:\d+\.?\s*|[IVX]+\.?\s*)?(?:references|bibliography|literature cited)\s*:?\s*$', re.IGNORECASE)

_PROBLEM_CUE = re.compile(r'\b(?:problems?|challeng\w*|however|difficult\w*|lack\w*|limited|insufficient|struggl\w*|vulnerab\w*|threats?|need(?:s|ed)?|remains?|issues?|suffer\w*|fail\w*|costly|inefficien\w*|imbalanc\w*|increasing\w*|growing)\b', re.IGNORECASE)
_CONTRIBUTION_STATEMENT = re.compile(r'\b(?:main |key |major |primary )?contributions?\b', re.IGNORECASE)
_CONTRIBUTION_CUE = re.compile(
    r'\b(?:we|this (?:paper|study|work|research|article|survey|review))\s+(?:\w+\s+){0,2}'
    r'(?:propose|present|introduce|develop|design|build|implement|provide|offer|review|survey|summari[sz]e|analy[sz]e|'
    r'compare|categori[sz]e|classif(?:y|ies)|investigate|examine|evaluate|discuss|explore|address|contribute)s?\b|'
    r'\b(?:a|the)\s+(?:novel|new|proposed)\s+\w+', re.IGNORECASE)
_EXPLICIT_LIMITATION = re.compile(r'\blimitations?\b|\bdrawbacks?\b|\bshortcomings?\b', re.IGNORECASE)
_EXPLICIT_FUTURE = re.compile(r'\bfuture (?:work|research|studies|directions?|scope|investigations?)\b|\bin the future\b', re.IGNORECASE)
_METRIC = r'(?:accuracy|precision|recall|f1[\s-]?(?:score|measure)?|f[\s-]?score|f[\s-]?measure|detection rate|false (?:positive|alarm) rate|true positive rate|auc|mcc|specificity|sensitivity)'
_VALUE = r'(\d{1,3}(?:\.\d+)?\s?%|0\.\d{2,4})'
_RESULT_SENTENCE = re.compile(rf'\b{_METRIC}\b[^.%]{{0,120}}?(?<![\w.]){_VALUE}|{_VALUE}[^.]{{0,60}}?\b{_METRIC}\b', re.IGNORECASE)
_VALUE_METRIC = re.compile(rf'{_VALUE}\s*(?:\w+\s+){{0,3}}?({_METRIC})\b|\b({_METRIC})\b(?:[^.%\d]{{0,60}}?)\s{_VALUE}', re.IGNORECASE)


# ---------------------------------------------------------------- sentences with page / section
# Page furniture that sits inside the text flow, mostly on page 1
_STAMP_LINE = re.compile(
    r'arxiv:\s*\d{4}\.\d{4,5}(?:v\d+)?|\$\s?\d+\.\d\d\s*©|^\s*(?:©|copyright\b)|^\s*\d{3}-\d-\d{3,5}-\d{3,5}-\d|'
    r'\bpage \d+ of \d+\b|^\s*preprint\s*$|^\s*(?:received|accepted|published)(?: online)?:?\s+\d|'
    r'creativecommons\.org|^\s*(?:e-?)?issn\b',
    re.IGNORECASE)


def summary_pages(pages: Sequence[str]) -> List[str]:
    """Pages without running headers / footers / page numbers (page 1 too) and stamp lines."""
    cleaned, _ = strip_running_headers(list(pages), keep_first_page=False)
    return ["\n".join(l for l in p.split("\n") if not _STAMP_LINE.search(l)) for p in cleaned]


def own_sections(pages: Sequence[str]) -> List[Dict[str, Any]]:
    """
    Page segments [{section_name, page_number, text}] for summary extraction (pass pages
    through summary_pages first). Everything from the paper's last reference-list heading
    onward counts as References, so wrapped lines inside the reference list ("Approach",
    "Evaluation") can't start a new section.
    """
    last_ref = None
    for p_idx, text in enumerate(pages):
        for l_idx, line in enumerate(text.split("\n")):
            if _REFERENCE_LIST_HEADING.match(line):
                last_ref = (p_idx, l_idx)

    sections: List[Dict[str, Any]] = []
    current = "General Content"
    for p_idx, text in enumerate(pages):
        buffer: List[str] = []
        for l_idx, line in enumerate(text.split("\n")):
            in_refs = last_ref is not None and (p_idx, l_idx) >= last_ref
            heading = "References" if in_refs and (p_idx, l_idx) == last_ref else (None if in_refs else detect_section_heading(line))
            if heading:
                if buffer:
                    sections.append({"section_name": current, "page_number": p_idx + 1, "text": "\n".join(buffer).strip()})
                buffer = []
                current = heading
            else:
                buffer.append(line)
        if buffer:
            sections.append({"section_name": current, "page_number": p_idx + 1, "text": "\n".join(buffer).strip()})
    return sections


def clean_text(text: str) -> str:
    text = clean_ligatures(text or "")
    text = re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', text)  # re-join hyphenated line breaks
    text = re.sub(r'(?<=\d) ?\. ?(?=\d)', '.', text)  # "92 . 45%" -> "92.45%"
    text = re.sub(r'(?<=\d) +%', '%', text)
    return re.sub(r'\s+', ' ', text).strip()


_SPLIT = re.compile(r'(?<=[.!?])["\')\]]*\s+(?=["\'(\[]?[A-Z])')


def split_sentences(text: str) -> List[str]:
    """Sentences of cleaned text; 'et al.', 'Fig.', 'e.g.' do not end a sentence."""
    out, start = [], 0
    for m in _SPLIT.finditer(text):
        if _ABBREVIATIONS.search(text[max(start, m.start() - 12):m.start()]):
            continue
        out.append(text[start:m.start()].strip())
        start = m.end()
    out.append(text[start:].strip())
    return [s for s in out if s]


def is_prose(sentence: str) -> bool:
    """A readable sentence, not a table row, equation or reference entry."""
    words = sentence.split()
    if len(sentence) < 40 or len(sentence) > 700 or len(words) < 6:
        return False
    letters = sum(c.isalpha() for c in sentence)
    if letters / len(sentence) < 0.6:
        return False
    if re.search(r'\bdoi\b|https?://|\bvol\.\s*\d|\bpp\.\s*\d', sentence, re.IGNORECASE):
        return False
    return sentence[0].isupper() or sentence[0] in '("[' or sentence[0].isdigit()


def sentence_records(pages: Sequence[str]) -> List[Dict[str, Any]]:
    """
    The paper's own prose sentences in reading order: [{text, page, section}].
    A section runs on over page breaks; a sentence gets the page it starts on.
    """
    merged: List[Dict[str, Any]] = []
    for seg in own_sections(pages):
        if not seg["text"]:
            continue
        if merged and merged[-1]["section"] == seg["section_name"]:
            merged[-1]["parts"].append((seg["page_number"], seg["text"]))
        else:
            merged.append({"section": seg["section_name"], "parts": [(seg["page_number"], seg["text"])]})

    records = []
    for sec in merged:
        # clean each page part, remembering where each page starts in the joined text
        joined, starts = "", []
        for page, raw in sec["parts"]:
            part = clean_text(raw)
            if not part:
                continue
            starts.append((len(joined) + (1 if joined else 0), page))
            joined = f"{joined} {part}" if joined else part
        pos = 0
        for sent in split_sentences(joined):
            at = joined.find(sent, pos)
            pos = at + len(sent) if at >= 0 else pos
            page = next((pg for off, pg in reversed(starts) if off <= max(at, 0)), starts[0][1] if starts else 1)
            records.append({"text": sent, "page": page, "section": sec["section"]})
    return records


# ---------------------------------------------------------------- field building
def _field(text: str, refs: List[Dict[str, Any]], needs_review: bool = False, reason: str = "") -> Dict[str, Any]:
    return {"text": text, "refs": refs, "needs_review": needs_review, "review_reason": reason if needs_review else ""}


def _missing() -> Dict[str, Any]:
    return _field(NOT_REPORTED, [])


def _refs(sentences: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen, refs = set(), []
    for s in sentences:
        key = (s["page"], s["section"])
        if key not in seen:
            seen.add(key)
            refs.append({"page": s["page"], "section": s["section"]})
    return refs


def _join(sentences: List[Dict[str, Any]], max_chars: int = MAX_FIELD_CHARS) -> List[Dict[str, Any]]:
    """As many whole sentences as fit in max_chars (always at least one)."""
    kept, total = [], 0
    for s in sentences:
        extra = len(s["text"]) + (1 if kept else 0)
        if kept and total + extra > max_chars:
            break
        kept.append(s)
        total += extra
    return kept


def _text(sentences: List[Dict[str, Any]]) -> str:
    return " ".join(s["text"] for s in sentences)


def _from(sentences: List[Dict[str, Any]], needs_review: bool = False, reason: str = "",
          max_chars: int = MAX_FIELD_CHARS) -> Optional[Dict[str, Any]]:
    kept = _join(_unique(sentences), max_chars)
    return _field(_text(kept), _refs(kept), needs_review, reason) if kept else None


def _unique(sentences: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen, out = set(), []
    for s in sentences:
        if s["text"] not in seen:
            seen.add(s["text"])
            out.append(s)
    return out


# Other ways papers write some dataset names
_DATASET_ALIASES = {"kdd cup 99": r"kdd[\s'’-]*(?:cup[\s'’-]*)?(?:19)?99"}


def _dataset_pattern(name: str) -> re.Pattern:
    if name.lower() in _DATASET_ALIASES:
        return re.compile(rf'(?<![a-z0-9]){_DATASET_ALIASES[name.lower()]}(?![0-9])', re.IGNORECASE)
    for known, pat in KNOWN_DATASETS:
        if known.lower() == name.lower():
            return re.compile(rf'(?<![a-z0-9]){pat}(?![a-z0-9])', re.IGNORECASE)
    base = re.sub(r'\s*\([^)]*\)\s*$', '', name.strip()) or name.strip()  # "X dataset (Mendeley)" -> "X dataset"
    parts = [re.escape(p) for p in re.split(r'[\s_\-,]+', base) if p]
    return re.compile(r'(?<![a-z0-9])' + r'[\s_\-]?'.join(parts) + r'(?![a-z0-9])', re.IGNORECASE)


def _abstract_records(abstract: str, pages: Sequence[str]) -> List[Dict[str, Any]]:
    """Abstract sentences, referenced to the page the abstract is on."""
    page = 1
    probe = clean_text(abstract)[:60].lower()
    for i, text in enumerate(pages[:3]):
        if probe and probe[:40] in clean_text(text).lower():
            page = i + 1
            break
    return [{"text": s, "page": page, "section": "Abstract"} for s in split_sentences(clean_text(abstract)) if is_prose(s)]


_METRIC_NAMES = {"auc": "AUC", "mcc": "MCC", "f1": "F1-score", "f1 score": "F1-score", "f score": "F-score",
                 "f1 measure": "F1-measure", "f measure": "F-measure"}


_NOT_A_SCORE = re.compile(r'\b(?:differ\w*|by(?: nearly| about| around| approximately)?|improv\w*|increas\w*|decreas\w*|reduc\w*|gap|margin|higher|lower|more than|less than|drop\w*|gain\w*)\s*(?:of\s*)?(?:only\s*|just\s*|about\s*|nearly\s*|around\s*)?$', re.IGNORECASE)


def key_figures(sentences: List[Dict[str, Any]], datasets: List[str]) -> List[str]:
    """
    "98.2% accuracy on CIC-IDS2017" for every value + metric reported in one sentence.
    The dataset is the one named in the same sentence, or the paper's only dataset.
    """
    patterns = [(d, _dataset_pattern(d)) for d in datasets]
    known = [(name, re.compile(rf'(?<![a-z0-9]){pat}(?![a-z0-9])', re.IGNORECASE)) for name, pat in KNOWN_DATASETS]
    figures: List[str] = []
    for s in sentences:
        # only figures the paper reports for its own model (comparison sentences quote other models)
        if not _THIS_WORK.search(s["text"]) and s["section"] != "Abstract":
            continue
        if _OTHER_WORK.search(s["text"]):
            continue
        named = [d for d, rx in patterns + known if rx.search(s["text"])]
        named = list(dict.fromkeys(named))
        dataset = named[0] if len(named) == 1 else (datasets[0] if not named and len(datasets) == 1 else None)
        for m in _VALUE_METRIC.finditer(s["text"]):
            value = (m.group(1) or m.group(4) or "").replace(" ", "")
            metric = (m.group(2) or m.group(3) or "").lower().strip(" -")
            metric = _METRIC_NAMES.get(re.sub(r'[\s-]+', ' ', metric), metric)
            if not value or not metric:
                continue
            value_at = m.start(1) if m.group(1) else m.start(4)
            if _NOT_A_SCORE.search(s["text"][max(0, value_at - 30):value_at]):
                continue  # "a difference of 2%", "improved by 3%"
            fig = f"{value} {metric}" + (f" on {dataset}" if dataset else "")
            if fig not in figures:
                figures.append(fig)
    return figures[:8]


def build_summary(pages: Sequence[str], abstract: str = "", paper_type: Optional[str] = None,
                  datasets_used: Optional[List[str]] = None) -> Dict[str, Dict[str, Any]]:
    """
    Summary fields for one paper: {key: {text, refs: [{page, section}], needs_review, review_reason}}.
    Text comes only from the paper's own sections (never Related Work or References),
    as whole sentences, at most about MAX_FIELD_CHARS characters per field.
    """
    survey = (paper_type or "").lower() == "survey"
    pages = summary_pages(pages)
    records =[r for r in sentence_records(pages) if is_prose(r["text"])]
    own = [r for r in records if r["section"] not in NOT_OWN_SECTIONS]
    abstract_recs = _abstract_records(abstract, pages) if abstract else [r for r in own if r["section"] == "Abstract"]

    def in_sections(names, rx=None, this_work=False, skip_other=False):
        return [r for r in own if r["section"] in names
                and (rx is None or rx.search(r["text"]))
                and (not this_work or _THIS_WORK.search(r["text"]))
                and (not skip_other or not _OTHER_WORK.search(r["text"]))]

    method_rx = re.compile(_CUES["method"], re.IGNORECASE)
    setup_rx = re.compile(_CUES["setup"], re.IGNORECASE)
    results_rx = _RESULT_SENTENCE
    limit_rx = re.compile(_CUES["limitations"], re.IGNORECASE)
    future_rx = re.compile(_CUES["future"], re.IGNORECASE)
    closing = ["Conclusion", "Future Scope", "Limitations"]
    fields: Dict[str, Dict[str, Any]] = {}

    # Research problem: the abstract's opening (before it says what the paper does), else the introduction
    opening = []
    for r in abstract_recs:
        if _CONTRIBUTION_CUE.search(r["text"]) or method_rx.search(r["text"]):
            break
        opening.append(r)
    intro_problem = in_sections(["Introduction"], _PROBLEM_CUE)
    fields["research_problem"] = (
        _from(opening[:4])
        or _from(intro_problem[:4])
        or _from(in_sections(["Introduction", "General Content"])[:3], True, "No problem statement found; first sentences of the introduction used.")
        or _missing()
    )

    # Contribution: what the paper says it contributes / proposes
    explicit, after = [], 0
    for r in in_sections(["Introduction", "General Content", "Abstract"]):
        if _CONTRIBUTION_STATEMENT.search(r["text"]) and _THIS_WORK.search(r["text"]) or after:
            explicit.append(r)
            introduces_list = r["text"].rstrip().endswith(":") or re.search(r'\b(?:as follows|below|following)\b', r["text"], re.IGNORECASE)
            after = 4 if _CONTRIBUTION_STATEMENT.search(r["text"]) and introduces_list else max(after - 1, 0)
    abstract_claims = [r for r in abstract_recs if _CONTRIBUTION_CUE.search(r["text"]) and not _OTHER_WORK.search(r["text"])]
    intro_claims = in_sections(["Introduction"], _CONTRIBUTION_CUE, this_work=True, skip_other=True)
    fields["contribution"] = (
        _from(explicit[:6])
        or _from(abstract_claims[:3] + intro_claims[:2])
        or _from(in_sections(closing, _CONTRIBUTION_CUE, this_work=True)[:3], True, "Taken from the conclusion; no contribution statement in the abstract or introduction.")
        or _missing()
    )

    # Methodology
    if survey:
        fields["methodology"] = _field(NOT_APPLICABLE_SURVEY, [])
    else:
        method_section = in_sections(["Methodology"])
        describes_method = any(method_rx.search(r["text"]) or _THIS_WORK.search(r["text"]) for r in method_section)
        fields["methodology"] = (
            _from(method_section, not describes_method,
                  "The methodology section never describes the paper's own method; the section may be mislabelled.")
            or _from(in_sections(["General Content", "Introduction", "Experiments"], method_rx, skip_other=True)[:4], True, "No methodology section found; sentences describing the proposed method used.")
            or _from([r for r in abstract_recs if method_rx.search(r["text"])], True, "Only the abstract describes the method.")
            or _missing()
        )

    # Datasets: the manifest's verified list, with the pages that mention each dataset
    if survey:
        fields["datasets"] = _field(NOT_APPLICABLE_SURVEY, [])
    else:
        names = [d for d in (datasets_used or []) if d and d.strip()]
        reason = ""
        if not names:
            # not in the manifest: datasets the paper names in its abstract or at least twice
            text = " ".join(r["text"] for r in own + abstract_recs)
            names = [n for n, pat in KNOWN_DATASETS
                     if re.search(pat, " ".join(r["text"] for r in abstract_recs), re.IGNORECASE)
                     or len(re.findall(rf'(?<![a-z0-9]){pat}(?![a-z0-9])', text, re.IGNORECASE)) >= 2]
            reason = "Not listed in the manifest; detected from the paper's text."
        # where each dataset is mentioned: the paper's own prose first, then any of its text
        # (tables, captions, and as a last resort related work or the reference list)
        raw = [{"text": clean_text(s["text"]), "page": s["page_number"], "section": s["section_name"]} for s in own_sections(pages)]
        raw.sort(key=lambda r: r["section"] in NOT_OWN_SECTIONS)
        mentions, outside_own, missing_names = [], [], []
        for name in names:
            rx = _dataset_pattern(name)
            preferred = [r for r in own if r["section"] in ("Dataset", "Experiments", "Methodology", "Results")]
            hit = next((r for r in abstract_recs + preferred + own + raw if rx.search(r["text"])), None)
            if hit:
                mentions.append(hit)
                if hit["section"] in NOT_OWN_SECTIONS:
                    outside_own.append(f"{name} (only in {hit['section']}, p. {hit['page']})")
            else:
                missing_names.append(name)
        notes = [reason] if reason else []
        if outside_own:
            notes.append(f"Named only outside the paper's own sections: {', '.join(outside_own)}.")
        if missing_names:
            notes.append(f"Listed in the manifest but not found in the text: {', '.join(missing_names)}.")
        if not names:
            fields["datasets"] = _missing()
        else:
            fields["datasets"] = _field(", ".join(names), _refs(mentions), bool(notes), " ".join(notes))

    # Experimental setup
    if survey:
        fields["experimental_setup"] = _field(NOT_APPLICABLE_SURVEY, [])
    else:
        fields["experimental_setup"] = (
            _from(in_sections(["Experiments"]))
            or _from(in_sections(["Methodology", "Results", "Dataset", "General Content"], setup_rx, skip_other=True)[:5], True, "No experimental setup section found; sentences naming tools, splits or parameters used.")
            or _missing()
        )

    # Results: metric sentences first (value, metric and dataset kept together), in reading order
    if survey:
        fields["results"] = _field(NOT_APPLICABLE_SURVEY, [])
    else:
        dataset_names = [d for d in (datasets_used or []) if d]
        section_recs = in_sections(["Results"]) or in_sections(["Experiments"], results_rx)
        chosen, needs_review, reason = [], False, ""
        if section_recs:
            metric = [r for r in section_recs if results_rx.search(r["text"]) and not _OTHER_WORK.search(r["text"])]
            chosen = metric if len(metric) >= 2 else _unique(metric + section_recs)
            chosen = sorted(_unique(chosen), key=lambda r: own.index(r))
            if not metric:
                needs_review, reason = True, "The results section reports no metric values."
        else:
            chosen = in_sections(["Conclusion", "General Content", "Methodology", "Future Scope"], results_rx, this_work=True, skip_other=True)[:4]
            if chosen:
                needs_review, reason = True, "No results section found; sentences reporting metric values used."
            else:
                chosen = [r for r in abstract_recs if results_rx.search(r["text"])]
        figs = key_figures(chosen + [r for r in abstract_recs if results_rx.search(r["text"])], dataset_names)
        prefix = f"Key figures: {'; '.join(figs)}. " if figs else ""
        kept = _join(_unique(chosen), MAX_FIELD_CHARS - len(prefix))
        fields["results"] = _field(prefix + _text(kept), _refs(kept), needs_review, reason) if kept else _missing()

    # Limitations
    lim_section = in_sections(["Limitations"], skip_other=True)
    lim_explicit = in_sections(closing + ["Results", "Experiments"], _EXPLICIT_LIMITATION, skip_other=True)
    lim_loose = in_sections(closing, limit_rx, skip_other=True)
    # a "Challenges / Limitations" section before the paper's own method is usually background
    # about the field, not this paper's limitations
    method_start = min((own.index(r) for r in own if r["section"] in ("Methodology", "Experiments", "Results")), default=None)
    early = bool(lim_section) and method_start is not None and own.index(lim_section[0]) < method_start
    fields["limitations"] = (
        _from(lim_section, early, "Taken from a challenges/limitations section that comes before the paper's own method; "
                                  "it may describe the field rather than this paper.")
        or _from(lim_explicit[:4])
        or _from(lim_loose[:3], True, "No limitations section; sentences hinting at limitations used.")
        or _missing()
    )

    # Future work
    fut_explicit = in_sections(closing, _EXPLICIT_FUTURE, skip_other=True)
    fut_section = in_sections(["Future Scope"], future_rx, skip_other=True)
    fut_loose = in_sections(closing + ["Results"], future_rx, skip_other=True)
    fields["future_work"] = (
        _from(_unique(fut_section + fut_explicit)[:6])
        or _from(fut_loose[:3], True, "Inferred from sentences about planned work; no explicit future-work statement.")
        or (_from(in_sections(["Future Scope"])[:5], True, "First sentences of the future-directions section used.") if survey else None)
        or _missing()
    )
    return fields


def methodology_summary(fields: Dict[str, Dict[str, Any]], max_chars: int = 400) -> str:
    """A short card snippet: the first whole sentence(s) of the methodology (or contribution)."""
    for key in ("methodology", "contribution"):
        text = fields.get(key, {}).get("text", "")
        if text and text not in (NOT_REPORTED, NOT_APPLICABLE_SURVEY):
            sents = split_sentences(text)
            out = sents[0]
            for s in sents[1:]:
                if len(out) + 1 + len(s) > max_chars:
                    break
                out += " " + s
            return out
    return NOT_REPORTED
