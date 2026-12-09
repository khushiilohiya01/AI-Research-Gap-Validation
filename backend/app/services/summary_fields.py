"""
Structured paper summaries, taken only from the paper's own text.

Every field records where it came from (page + section) and whether a person should
check it: a field is flagged when it was picked from loose sentences elsewhere in the
paper instead of from the section that normally holds it.
"""
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.app.services.ingestion import (
    KNOWN_DATASETS,
    _ABBREVIATIONS,
    _CUES,
    _HEADING_NUMBER,
    _OTHER_WORK,
    _THIS_WORK as _THIS_WORK_BASE,
    clean_ligatures,
    _FIGURE_CAPTION,
    _NUMBERED_LINE,
    _REFERENCE_LIST_HEADING,
    _TABLE_CAPTION,
    detect_section_heading,
    section_heading,
    split_into_sections,
    strip_running_headers,
)

# Sentences about the paper itself (surveys and reviews call themselves that)
_THIS_WORK = re.compile(rf'(?:{_THIS_WORK_BASE.pattern})|\bthis (?:survey|review|systematic review|tutorial)\b', re.IGNORECASE)

# Said when extraction found nothing; it may still be in the paper (tables, figures, odd layout)
NOT_REPORTED = "Not found in the paper."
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

_PROBLEM_CUE = re.compile(r'\b(?:problems?|challeng\w*|however|difficult\w*|lack\w*|limited|insufficient|struggl\w*|vulnerab\w*|threats?|need(?:s|ed)?|remains?|issues?|suffer\w*|fail\w*|costly|inefficien\w*|imbalanc\w*|increasing\w*|growing)\b', re.IGNORECASE)
_CONTRIBUTION_STATEMENT = re.compile(r'\b(?:main |key |major |primary )?contributions?\b', re.IGNORECASE)
_CONTRIBUTION_CUE = re.compile(
    r'\b(?:we|this (?:paper|study|work|research|article|survey|review))\s+(?:\w+\s+){0,2}'
    r'(?:propose|present|introduce|develop|design|build|implement|provide|offer|review|survey|summari[sz]e|analy[sz]e|'
    r'compare|categori[sz]e|classif(?:y|ies)|investigate|examine|evaluate|discuss|explore|address|contribute)s?\b|'
    r'\b(?:a|the)\s+(?:novel|new|proposed)\s+\w+', re.IGNORECASE)
_EXPLICIT_LIMITATION = re.compile(r'\blimitations?\b|\bdrawbacks?\b|\bshortcomings?\b', re.IGNORECASE)
_EXPLICIT_FUTURE = re.compile(r'\bfuture (?:works?|research|studies|directions?|scope|investigations?)\b|\bin the future\b', re.IGNORECASE)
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


summary_heading = section_heading  # the same heading rules as the passages


def own_sections(pages: Sequence[str]) -> List[Dict[str, Any]]:
    """
    Page segments [{section_name, page_number, text}] for summary extraction (pass pages
    through summary_pages first). Same section labels as the passages: see
    ingestion.split_into_sections.
    """
    return split_into_sections(list(pages))


def clean_text(text: str) -> str:
    text = clean_ligatures(text or "")
    text = re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', text)  # re-join hyphenated line breaks
    text = re.sub(r'(?<=\d) ?\. ?(?=\d)', '.', text)  # "92 . 45%" -> "92.45%"
    text = re.sub(r'(?<=\d) +%', '%', text)
    return re.sub(r'\s+', ' ', text).strip()


# also splits "... single stage. 93.30% 92.50% ..." so figure numbers become their own (dropped) sentence
_SPLIT = re.compile(r'(?<=[.!?])["\')\]]*\s+(?=["\'(\[]?[A-Z])|(?<=[a-z]\.)\s+(?=\d+(?:\.\d+)?%)')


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


_NUMBER_TOKEN = re.compile(r'^[(\[]?[-+±]?\d[\d.,]*%?[)\],;:]?$|^[-–—]$|^n/?a$', re.IGNORECASE)
_HEADER_WORDS = {
    "class", "classes", "rate", "tp", "fp", "tn", "fn", "tpr", "fpr", "precision", "recall", "accuracy", "acc",
    "f1", "f1-score", "f-score", "f-measure", "measure", "score", "auc", "roc", "mcc", "kappa", "avg", "average",
    "weighted", "macro", "micro", "model", "models", "method", "dataset", "time", "(s)", "(%)", "%", "normal",
    "attack", "intrusion", "benign", "support", "total", "mean", "std", "epochs", "parameter", "value",
    "specificity", "sensitivity", "error", "loss", "training", "testing", "stage", "proposed",
}
_FUNCTION_WORDS = {"the", "a", "an", "is", "are", "was", "were", "be", "been", "of", "to", "in", "on", "for", "with",
                   "and", "that", "which", "we", "our", "this", "it", "by", "as", "from", "has", "have", "can"}


def _number_share(tokens: List[str]) -> float:
    return sum(bool(_NUMBER_TOKEN.match(t)) for t in tokens) / len(tokens) if tokens else 0.0


def looks_like_table_line(line: str) -> bool:
    """A table row ("Normal 0.852 0 0.920") or column-header line ("Class TP Rate FP Rate F-Measure")."""
    tokens = line.split()
    if not tokens:
        return False
    numbers = sum(bool(_NUMBER_TOKEN.match(t)) for t in tokens)
    share = numbers / len(tokens)
    # "Normal 0.852 0 0.920" yes; "achieved 99.2% and 98.1%" (prose) no
    if (numbers >= 3 and share >= 0.5) or (numbers >= 2 and share >= 0.75):
        return True
    words = [t.lower().strip(",;:") for t in tokens]
    headers = sum(w in _HEADER_WORDS for w in words)
    return (headers >= 2 and headers / len(words) >= 0.5 and len(tokens) <= 10
            and not any(w in _FUNCTION_WORDS for w in words) and not line.rstrip().endswith((".", ",")))


def looks_like_table(sentence: str) -> bool:
    """A "sentence" that is really table text run together (rows of numbers, header words, few function words)."""
    tokens = sentence.split()
    if len(tokens) < 6:
        return False
    if _number_share(tokens) >= 0.3:
        return True
    if re.search(r'(?:\s[-+]?\d[\d.,]*%?){4,}', sentence):  # four or more numbers in a row
        return True
    words = [t.lower().strip(",;:()") for t in tokens]
    function = sum(w in _FUNCTION_WORDS for w in words) / len(words)
    headers = sum(w in _HEADER_WORDS for w in words)
    return function < 0.08 and headers >= 4


def drop_table_lines(text: str) -> str:
    return "\n".join(l for l in text.split("\n") if not looks_like_table_line(l))


def is_prose(sentence: str) -> bool:
    """A readable sentence, not a table row, equation or reference entry."""
    words = sentence.split()
    if len(sentence) < 40 or len(sentence) > 700 or len(words) < 6:
        return False
    if looks_like_table(sentence):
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
            part = clean_text(drop_table_lines(raw))
            if not part:
                continue
            starts.append((len(joined) + (1 if joined else 0), page))
            joined = f"{joined} {part}" if joined else part
        pos = 0
        for sent in split_sentences(joined):
            at = joined.find(sent, pos)
            pos = at + len(sent) if at >= 0 else pos
            page = next((pg for off, pg in reversed(starts) if off <= max(at, 0)), starts[0][1] if starts else 1)
            # a list number or section number run onto the end ("... to detect. 2.", "... classifier. 5.")
            sent = re.sub(r'(?<=[.!?])\s+(?:\(?\d{1,2}|[ivxIVX]{1,4})[.)]?$', '', sent)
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
    sentences = _unique(sentences)
    # never open a field with a sentence that points back to something not shown ("The latter ...")
    # (only when another sentence is left to show; an empty field would hide what was found)
    while len(sentences) > 1 and not stands_alone(sentences[0]["text"]):
        sentences = sentences[1:]
    kept = _join(sentences, max_chars)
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


_OTHERS_LIMITATION = re.compile(
    r'\b(?:overcom\w*|address\w*|tackl\w*|solv\w*|mitigat\w*)\b[^.]{0,40}\blimitations?\b|'
    r'\blimitations? of (?:the )?(?:current|existing|traditional|previous|conventional|prior|classical|signature)',
    re.IGNORECASE)
_OTHERS_FIGURE = re.compile(r'\btheir\b|\bet al\b|\[\d+\]', re.IGNORECASE)

# Sentences about the paper's own method ("we propose", "our model", "the proposed ...")
_OWN_METHOD = re.compile(
    r'\bwe (?:propose|present|introduce|develop|design|build|implement|use|employ|apply|train|adopt|combine|leverage)\w*\b|'
    r'\bour (?:model|method|approach|framework|system|ids|architecture|solution|technique|scheme|detector)s?\b|'
    r'\bthe proposed\b|'
    r'\bthis (?:paper|study|work|article|research) (?:proposes|presents|introduces|develops|designs|uses|employs|applies|adopts)\b',
    re.IGNORECASE)

# Datasets that are not on the known list
_NAMED_DATASET = re.compile(
    r"\b((?:[A-Z][A-Za-z0-9'’+\-]*|\d{2,4}[A-Za-z0-9\-]*)(?:[ \-](?:[A-Z0-9][A-Za-z0-9'’+\-]*)){0,3})\s+(?:data ?sets?|datasets?)\b")
_NOT_A_DATASET_NAME = {
    "the", "this", "that", "these", "those", "our", "a", "an", "each", "every", "training", "train", "test", "testing",
    "validation", "benchmark", "public", "publicly", "original", "real", "same", "whole", "entire", "proposed",
    "balanced", "imbalanced", "raw", "new", "large", "small", "full", "final", "synthetic", "different", "other",
    "such", "both", "two", "three", "four", "several", "many", "popular", "standard", "existing", "used", "in", "on",
    "for", "from", "with", "by", "table", "figure", "fig", "section", "all", "various", "multiple", "most", "some",
    "network", "intrusion", "ids", "nids", "traffic", "attack", "iot", "labelled", "labeled", "unlabeled", "given",
    "first", "second", "third", "latest", "recent", "modern", "updated", "benign", "malicious", "available",
    "ics", "scada", "industrial", "real-world", "world", "collected", "captured", "own", "custom", "complete",
}
_OWN_DATA = re.compile(
    r'\bwe (?:collected|generated|created|captured|built|constructed|recorded|gathered|simulated|produced)\b[^.]{0,160}?\b(?:data|dataset|traffic|traces?|packets|logs?|captures?)\b|'
    r'\b(?:traffic|data|packets|logs?|traces?) (?:was |were |is |are )?(?:captured|collected|recorded|generated|gathered|obtained) (?:from|in|on|using|at|over)\b|'
    r'\b(?:data ?set|dataset) (?:of|consisting of|containing|comprising|collected from)\b|'
    r'\bdata ?sets? (?:used (?:to|for|in)|with [^.]{0,40}traffic)\b|'
    r'\bwe (?:use|used|evaluate\w*|test\w*)\b[^.]{0,80}\bdata ?sets?\b',
    re.IGNORECASE)

# Looser limitation and future-work sentences (used with a "check" flag)
_MORE_LIMITATION = re.compile(
    r'\bhowever\b[^.]{0,150}\bonly\b|'
    r'\bonly (?:been )?(?:evaluated|tested|considered|validated|used|focus\w*|applied|examined)\b|'
    r'\b(?:was|were|has|have|is|are) not (?:yet )?(?:been )?(?:evaluated|tested|considered|addressed|explored|investigated|validated|studied|examined)\b|'
    r'\b(?:limited|restricted) to\b|\bdoes not (?:yet )?(?:consider|address|handle|support|account)\b|\bremains? (?:an )?open\b',
    re.IGNORECASE)
_OUTCOME = re.compile(
    r'\b(?:results? (?:show|shows|showed|indicate|demonstrate|reveal|confirm)|(?:it is|it was|we) (?:observed|found|noted|seen)|'
    r'outperform\w*|(?:is|are|was|were|been|be) improved|improves|(?:higher|lower|better|superior) (?:accuracy|performance|'
    r'detection|precision|recall|results?|rate|than))\b', re.IGNORECASE)
_STRONG_FUTURE = re.compile(r'\bfurther (?:\w+ ){0,3}(?:is|are|will be) (?:required|needed|necessary|essential)\b|\bwe plan to\b|\bin (?:the )?future\b|\bfuture (?:works?|research|studies)\b|\bwill be extended\b|\bfuture (?:extensions?|versions?|directions?)\b|\bnext step (?:could|would|will|is to)\b|\brequires? further (?:investigation|research|study|studies|work)\b', re.IGNORECASE)
_MORE_FUTURE = re.compile(
    r'\bwe plan to\b|\bin future\b|\bin the future\b|\bwill be (?:extended|explored|investigated|studied|addressed)\b|'
    r'\b(?:can|could|may) be extended\b|\bwe (?:will|intend to|aim to|hope to|would like to|plan)\b|'
    r'\bfurther (?:work|research|investigation|study|studies)\b|\bfuture (?:versions?|extensions?)\b|\bnext steps?\b',
    re.IGNORECASE)


_PROTOCOL_WORDS = {
    "modbus", "modbus/tcp", "rtu", "tcp", "udp", "ip", "ipv4", "ipv6", "icmp", "arp", "http", "https", "http/2", "dns",
    "mqtt", "coap", "amqp", "xmpp", "s7", "s7comm", "s7comm-plus", "dnp3", "iec", "104", "61850", "60870-5-104", "goose",
    "mms", "bacnet", "opc", "ua", "opc-ua", "profinet", "profibus", "ethercat", "ethernet/ip", "cip", "can", "canbus",
    "zigbee", "z-wave", "ble", "bluetooth", "lora", "lorawan", "6lowpan", "rpl", "ftp", "sftp", "ssh", "smtp", "pop3",
    "imap", "snmp", "tls", "ssl", "quic", "ospf", "bgp", "rip", "dhcp", "ntp", "sip", "rtp", "smb", "rdp", "telnet",
    "ldap", "kerberos", "netflow", "sflow", "ipfix", "wi-fi", "wifi", "802.11", "lte", "5g", "nb-iot", "openflow",
}


_OWN_WORK_CUE = re.compile(
    r'\b(?:we|our|us)\b|\bthe proposed\b|\bin (?:this|the present) (?:paper|study|work|article|research)\b|'
    r'\bthis (?:paper|study|work|article|research)\b', re.IGNORECASE)
# Textbook definitions and cited background: "The Gini index is a ...", "This algorithm was designed for ..."
_DEFINITION = re.compile(
    r'^(?:the\s+|a\s+|an\s+)?[\w\-()/ ]{1,50}?\s+(?:is|are)\s+(?:a|an|one of|the|defined|known|considered|called|'
    r'used (?:to|for|in)|suitable|very|widely|commonly|based on|an? (?:\w+ ){0,3}(?:method|algorithm|technique|model|approach))\b|'
    r'\b(?:algorithm|method|technique|model|classifier|tree|index|network)s? (?:was|were|is|are) (?:originally )?(?:designed|developed|introduced|invented|proposed) (?:for|by|in)\b|'
    r'\[\d+(?:[,–-]\s*\d+)*\]|\bet al\b',
    re.IGNORECASE)


def is_own_work(sentence: str) -> bool:
    return bool(_OWN_WORK_CUE.search(sentence)) and not _OTHER_WORK.search(sentence)


# Other work named in words ("existing methods", "previous studies"), without counting citation marks
_OTHER_WORK_WORDS = re.compile(
    r'\b(?:traditional|conventional|existing|previous|prior|earlier|other|classical|signature-based) (?:\w+ ){0,2}'
    r'(?:ids|systems?|methods?|approaches|models?|techniques|works?|studies|solutions)\b|\bet al\b', re.IGNORECASE)


def about_other_work(sentence: str) -> bool:
    """
    A sentence about other people's work. A citation alone does not make it so when the sentence
    is about the paper's own work ("we plan to investigate ladder VAE [28]") or names a tool it
    used ("the traffic is captured using TCPDUMP [90]").
    """
    if _OTHER_WORK_WORDS.search(sentence):
        return True
    if re.search(r'\[\d+(?:\s*[,–-]\s*\d+)*\]', sentence):
        return not (_OWN_WORK_CUE.search(sentence) or _SETUP.search(sentence))
    return False


def is_background(sentence: str) -> bool:
    """A general definition or cited description, not this paper's own method."""
    return not is_own_work(sentence) and bool(_DEFINITION.search(sentence))


# ---------------------------------------------------------------- key figures from tables
# Tables of other papers' scores (literature comparisons)
_LITERATURE_TABLE = re.compile(r'\b(?:literature|related\s+works?|existing\s+(?:works|studies|approaches)|previous\s+(?:works|studies)|state[\s-]of[\s-]the[\s-]art|surveyed)\b', re.IGNORECASE)
# Tables that describe data or settings rather than scores
_NOT_A_SCORE_TABLE = re.compile(
    r'\b(?:datasets?|distribution|description|statistics|hyper-?parameters?|parameters?|settings?|configuration|'
    r'notations?|symbols|abbreviations|samples|records|instances|class(?:es)? (?:counts?|labels?)|labels|'
    r'confusion|list of features|feature (?:list|names|description))\b', re.IGNORECASE)
# ... unless the caption says it reports scores
_SCORE_CAPTION = re.compile(r'\b(?:results?|performance|evaluation|criteria|comparison|metrics?|scores?)\b', re.IGNORECASE)
# (name, pattern, higher is better); longer names first so "accuracy of detection" is a detection rate
_TABLE_METRICS = [
    ("detection rate", r'detection\s+rate|accuracy\s+of\s+detection|\bDR\b', True),
    ("FAR", r'false\s+(?:alarm|alert)\s+rate|\bFAR\b', False),
    ("FPR", r'false\s+positive\s+rate|\bFPR\b', False),
    ("F1-score", r'\bf1(?:[\s\-]?score)?\b|f[\s\-]?measure|f[\s\-]?score', True),
    ("AUC", r'\bAUC\b|\bROC[\s\-]AUC\b|area\s+under', True),
    ("precision", r'\bprecision\b', True),
    ("recall", r'\brecall\b|\bsensitivity\b|\bTPR\b|true\s+positive\s+rate', True),
    ("specificity", r'\bspecificity\b', True),
    ("MCC", r'\bMCC\b|matthews', True),
    ("accuracy", r'\baccuracy\b|\bacc\b', True),
]
_TABLE_METRIC_RES = [(n, re.compile(p, re.IGNORECASE), hi) for n, p, hi in _TABLE_METRICS]
_CELL_NUMBER = re.compile(r'^[-+]?\d+(?:[.,]\d+)?\s*%?$')
_NOT_SCORE_ROW = re.compile(r'\btime\b|\bseconds?\b|\bms\b|\berror\b|\bloss\b|\bsize\b|\bepochs?\b|\bnumber\b|#', re.IGNORECASE)


def _metric_of(text: str) -> Optional[Tuple[str, bool]]:
    for name, rx, hi in _TABLE_METRIC_RES:
        if rx.search(text):
            return name, hi
    return None


def _on_percent_scale(metric: str, raw: str, value: float) -> Optional[float]:
    """The value as a percentage (0.9988 -> 99.88), so tables in either scale compare; None if impossible."""
    if metric == "MCC":
        return value if -1 <= value <= 1 else None
    if value < 0 or value > 100:
        return None
    return value * 100 if value <= 1 and "%" not in raw and "." in raw else value


def _plausible(metric: str, norm: float) -> bool:
    """A best value that can be a reported score: low error rates, high detection scores."""
    if metric in ("FAR", "FPR"):
        return 0 <= norm <= 20
    if metric == "MCC":
        return 0.5 <= norm <= 1
    return 60 <= norm <= 100


def _fmt(metric: str, raw: str, value: float) -> str:
    raw = raw.replace(",", ".").replace(" ", "")
    if raw.endswith("%") or metric in ("MCC",) or value <= 1:
        return raw
    return raw + "%"


def table_key_figures(pages: Sequence[str]) -> List[Dict[str, Any]]:
    """
    The best value per metric found in the paper's score tables:
    [{metric, value, table, page}], e.g. {"accuracy", "99.88%", "Table V", 4}.
    A table runs from its caption to the next caption, figure or section heading. Rows are
    read as "<label> <numbers>" (numbers may sit on their own lines, one cell per line), with
    the label's metric, or the caption's metric when the label names a method. Header rows
    that list several metrics assign the following rows' numbers by position.
    """
    best: Dict[str, Dict[str, Any]] = {}
    cands: Dict[Tuple[str, bool], List[Tuple[str, float, bool]]] = {}  # this table's values per metric
    row_is_own = [False]  # the current row is the paper's own model ("Proposed ...", "Ours")

    def offer(metric, hi, raw, page, label):
        try:
            value = float(raw.replace(",", ".").rstrip("%").strip())
        except ValueError:
            return
        if re.fullmatch(r'\d+', raw.strip()) and value <= 1:
            return  # a bare "1" or "0" is a count, rank or flag, not a score
        cands.setdefault((metric, hi), []).append((raw, value, row_is_own[0]))

    def settle(page, label):
        """Keep a metric only if the table gives it as a row or column of scores (2+ values)."""
        for (metric, hi), values in cands.items():
            scored = [(raw, v, _on_percent_scale(metric, raw, v), own) for raw, v, own in values]
            scored = [x for x in scored if x[2] is not None]
            if len(scored) < 2:
                continue
            # the paper's own row when the table marks one, otherwise the best value
            pool = [x for x in scored if x[3]] or scored
            raw, v, norm, _ = (max if hi else min)(pool, key=lambda x: x[2])
            if not _plausible(metric, norm):
                continue
            cur = best.get(metric)
            if cur is None or (norm > cur["_v"] if hi else norm < cur["_v"]):
                best[metric] = {"metric": metric, "value": _fmt(metric, raw, v), "table": label, "page": page, "_v": norm}
        cands.clear()

    for p_idx, text in enumerate(pages):
        lines = [l.strip() for l in (text or "").split("\n")]
        i = 0
        while i < len(lines):
            m = _TABLE_CAPTION.match(lines[i])
            if not m:
                i += 1
                continue
            label = f"Table {m.group(1).upper() if not m.group(1).isdigit() else m.group(1)}"
            # caption text: the rest of the line plus following upper-case / short lines
            caption, j = m.group(2), i + 1
            while j < len(lines) and len(caption) < 160 and lines[j] and not _CELL_NUMBER.match(lines[j]) \
                    and (lines[j].isupper() or not caption):
                caption += " " + lines[j]
                j += 1
            end = j
            while end < len(lines) and end - j < 150 and not _TABLE_CAPTION.match(lines[end]) \
                    and not _FIGURE_CAPTION.match(lines[end]) \
                    and not (_NUMBERED_LINE.match(lines[end]) and summary_heading(lines[end])):
                end += 1
            i = end
            if _LITERATURE_TABLE.search(caption):
                continue  # other papers' scores
            if _NOT_A_SCORE_TABLE.search(caption) and not _metric_of(caption) and not _SCORE_CAPTION.search(caption):
                continue  # dataset, feature or parameter descriptions
            caption_metric = _metric_of(caption)
            current: Optional[Tuple[str, bool]] = None
            header: List[Tuple[str, bool]] = []
            stacked: List[Tuple[str, bool]] = []  # a header written one metric per line
            stacked_header = False
            row: Optional[List[str]] = None  # cells of a row written one per line under a stacked header

            def flush_row(page, label):
                """Offer a finished one-cell-per-line row, only when it has exactly one number per header metric."""
                nonlocal row
                if row is not None and header and len(row) == len(header):
                    for (name, hi), raw in zip(header, row):
                        offer(name, hi, raw, page, label)
                row = None
            label_open = False  # the previous line was a row label with no numbers yet
            row_is_own[0] = False
            for line in lines[j:end]:
                if not line:
                    continue
                numbers = [t.strip() for t in re.findall(r'(?<![\w.\[])[-+]?\d+(?:[.,]\d+)?\s?%?(?![\w\]])', line)]
                words = re.sub(r'(?<![\w.\[])[-+]?\d+(?:[.,]\d+)?\s?%?(?![\w\]])|\[\d+\]', ' ', line)
                words = re.sub(r'[^\w%\-/ ]', ' ', words).strip()
                if not words:  # a line of numbers only (one cell per line, or a row of cells)
                    stacked = []
                    if row is not None and header:
                        row.extend(numbers)  # used when the row is complete (next label or table end)
                    elif current:
                        for raw in numbers:
                            offer(current[0], current[1], raw, p_idx + 1, label)
                    label_open = False
                    continue
                metrics_here = [x for x in (_metric_of(w) for w in re.split(r'\s{2,}|\t|\|', words)) if x]
                if not numbers and len({m_[0] for m_ in metrics_here}) >= 2:
                    header, current, label_open = metrics_here, None, False  # Accuracy  Precision  Recall ...
                    stacked_header = False
                    continue
                if not numbers and len(metrics_here) == 1 and len(words.split()) <= 4 \
                        and not re.search(r'\b(?:of|and|the|for|in|to)$', words, re.IGNORECASE):  # not "DR Accuracy of" / "detection"
                    # "Accuracy (%)" / "Precision (%)" / ... one per line: a header once two follow each other;
                    # a single one is a metric row whose values follow
                    stacked.append(metrics_here[0])
                    if len({m_[0] for m_ in stacked}) >= 2:
                        header, current, stacked_header = list(stacked), None, True
                    else:
                        current = metrics_here[0]
                    continue
                stacked = []
                flush_row(p_idx + 1, label)
                row_is_own[0] = bool(re.search(r'\b(?:proposed|ours|our)\b', words, re.IGNORECASE))
                if stacked_header and not numbers and not _metric_of(words) and not _NOT_SCORE_ROW.search(words):
                    row = []  # a row label; its cells follow one per line
                    label_open = True
                    continue
                found = _metric_of(words)
                if found:
                    current = found
                elif _NOT_SCORE_ROW.search(words):
                    current = None
                elif not label_open:
                    # a new row named after a method: its numbers are the caption's metric
                    current = caption_metric if not header else None
                if numbers and header and not found and len(numbers) == len(header):
                    for (name, hi), raw in zip(header, numbers):
                        offer(name, hi, raw, p_idx + 1, label)
                elif numbers and current:
                    for raw in numbers:
                        offer(current[0], current[1], raw, p_idx + 1, label)
                label_open = not numbers
            flush_row(p_idx + 1, label)
            settle(p_idx + 1, label)
    return [{k: v for k, v in f.items() if k != "_v"} for f in best.values()]


_FIGURE_ORDER = ["accuracy", "precision", "recall", "F1-score", "detection rate", "specificity", "AUC", "MCC", "FAR", "FPR"]


def format_table_figures(figs: List[Dict[str, Any]]) -> str:
    """"99.88% accuracy (Table IV, p. 4); 99.9% precision, 0.0031 FAR (Table V, p. 4)"."""
    groups: Dict[Tuple[str, int], List[Dict[str, Any]]] = {}
    for f in sorted(figs, key=lambda f: _FIGURE_ORDER.index(f["metric"]) if f["metric"] in _FIGURE_ORDER else 99):
        groups.setdefault((f["table"], f["page"]), []).append(f)
    parts = [", ".join(f"{f['value']} {f['metric']}" for f in fs) + f" ({table}, p. {page})"
             for (table, page), fs in sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0]))]
    return "; ".join(parts)


def is_protocol_name(name: str) -> bool:
    """True when every word of a name is a network protocol (Modbus-RTU, S7, HTTP, IEC 104 ...)."""
    words = [w for w in re.split(r'[\s\-]+', name.lower().strip()) if w]
    return bool(words) and (name.lower().strip() in _PROTOCOL_WORDS or all(w in _PROTOCOL_WORDS for w in words))


def detect_unlisted_datasets(own: List[Dict[str, Any]], abstract_recs: List[Dict[str, Any]]) -> Tuple[List[str], List[Dict[str, Any]]]:
    """
    Dataset names the paper uses that are not on the known list ("the S7Comm dataset"), from
    its own sections; a name counts if it is in the abstract or a data / experiment / method
    section, or is mentioned at least twice. Returns (names, the sentences naming them).
    """
    counts: Dict[str, List[Dict[str, Any]]] = {}
    for r in abstract_recs + own:
        for m in _NAMED_DATASET.finditer(r["text"]):
            words = m.group(1).split()
            while words and words[0].lower().strip("'’") in _NOT_A_DATASET_NAME:
                words = words[1:]
            name = " ".join(words).strip(" -")
            if len(name) < 2 or name.lower() in _NOT_A_DATASET_NAME or name.isdigit():
                continue
            if any(re.search(pat, name, re.IGNORECASE) for _, pat in KNOWN_DATASETS):
                continue
            if is_protocol_name(name):
                continue  # "the S7 dataset", "HTTP dataset": a protocol's traffic, not a named dataset
            counts.setdefault(name, []).append(r)
    names, hits = [], []
    for name, recs in counts.items():
        strong = any(r["section"] in ("Abstract", "Dataset", "Experiments", "Methodology", "Results") for r in recs)
        if strong or len(recs) >= 2:
            names.append(name)
            hits.append(recs[0])
    return names[:6], hits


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
            if _OTHERS_FIGURE.search(s["text"][max(0, value_at - 80):value_at]):
                continue  # "the accuracy of their proposed model is 90.17%"
            fig = f"{value} {metric}" + (f" on {dataset}" if dataset else "")
            if fig not in figures:
                figures.append(fig)
    return figures[:8]


# ---------------------------------------------------------------- sentences that never belong in a field
# "In this section, we ...", "The rest of the paper is organized as follows", "... are discussed in Section 5"
_STRUCTURE = re.compile(
    r'\bin this (?:section|sub-?section|chapter)\b|\bthis (?:section|sub-?section|chapter) (?:presents|describes|discusses|introduces|provides|'
    r'explains|gives|reviews|covers|outlines|details|summari[sz]es|focuses)\b|'
    r'\bthe rest of (?:the|this|our) (?:paper|article|work|study|manuscript)\b|\bthe remainder of (?:the|this|our)\b|'
    r'\b(?:is|are) (?:organi[sz]ed|structured) as follows\b|\bthe (?:paper|article) is (?:organi[sz]ed|structured)\b|'
    r'\bin (?:the )?(?:next|following|previous|subsequent|last|final) (?:section|sub-?section|chapter)\b|'
    r'\b(?:section|sec\.|chapter)\s+(?:[IVX]+|\d+)(?:\.\d+)*\s*,?\s+(?:presents|describes|discusses|introduces|provides|explains|reviews|'
    r'concludes|outlines|details|covers|gives|shows|summari[sz]es|reports|highlights|is devoted|contains|deals)\b|'
    r'\b(?:presented|discussed|described|given|drawn|outlined|provided|detailed|explained|shown|reviewed) in (?:section|sec\.|chapter)\s*(?:[IVX]+|\d)|'
    r'\bas (?:discussed|described|mentioned|shown|explained|detailed) (?:earlier |above |before )?in (?:section|sec\.)|'
    r'^(?:finally|lastly),? (?:in )?(?:section|sec\.)|'
    r'\b(?:is|are) (?:first |then |next )?(?:described|presented|discussed|evaluated|explained|given)\b[^.]{0,40}"[^"]{2,60}"\s*[Ss]ection\b|'
    # abstract announcements: "It also ... discusses future research challenges"
    r'\b(?:this (?:paper|study|survey|review|article)|it|we) (?:also )?(?:present|discuss|review|outline|highlight|describe|summari[sz]e|identif)\w*\b'
    r'[^.]{0,80}\b(?:future (?:research|work|directions?|challenges?)|open (?:issues|challenges|problems)|limitations)\b', re.IGNORECASE)
# Explanations of metrics and evaluation procedure ("Accuracy measures ...", "The confusion matrix is generated when ...")
_METRIC_EXPLANATION = re.compile(
    rf'\b{_METRIC}\b(?:\s*\([^)]*\))?\s+(?:measures|quantifies|assesses|evaluates|reflects|represents|indicates|is (?:the|a|defined|calculated|computed|given))\b|'
    r'\b(?:confusion matrix|evaluation metrics?|performance metrics?)\b[^.]{0,40}\b(?:is|are) (?:generated|calculated|computed|defined|used to|obtained)\b|'
    r'\b(?:the first step is|in order to calculate the (?:evaluation )?metrics)\b|\b(?:TP|TN|FP|FN)\s*\(', re.IGNORECASE)
# Results talk that does not belong in a methodology ("the confusion matrix ...", "misclassified", "t-SNE plot")
_RESULTS_TALK = re.compile(r'\bconfusion matri(?:x|ces)\b|\bmisclassif\w*|\bfalse positives\b|\bt-?SNE\b|\bROC curves?\b|'
                           r'\b(?:model|approach|method|system|framework) (?:has |have )?(?:shown|achieved|obtained|reached|attained)\b|'
                           r'\b(?:tables?|figs?\.?|figures?) \d+(?: and \d+)? (?:shows?|presents?|illustrates?|depicts?)\b|'
                           r'\b(?:this|these|which) (?:results? )?(?:indicates?|shows?|demonstrates?|confirms?|suggests?) that\b|\bcan achieve\b|'
                           r'\boutperform\w*|\bgenerali[sz]ation (?:ability|performance|capability)\b', re.IGNORECASE)
# Opening that is the paper's own claim, not the problem ("To the best of our knowledge, our approach is the first ...")
_OWN_CLAIM = re.compile(r'\bto the best of our knowledge\b|\bour (?:approach|method|model|work|framework|system)\b|\bwe (?:propose|present|introduce|develop)\b', re.IGNORECASE)
# A stronger problem statement than growth background ("IoT connections are increasing")
_STRONG_PROBLEM = re.compile(
    r'\b(?:problems?|challeng\w*|however|difficult\w*|lack\w*|insufficient|struggl\w*|vulnerab\w*|fail\w*|costly|inefficien\w*|'
    r'imbalanc\w*|unable|cannot|limitations?|shortcomings?|drawbacks?|gaps?|remains?|ineffective|inadequate|miss\w*|'
    r'(?:is|are|remains?) (?:still )?(?:an? )?(?:open|unsolved|critical|major|serious|significant))\b|\bneed(?:s|ed)? (?:for|to)\b', re.IGNORECASE)
# A gap in existing work, stated as the paper's motivation
_GAP = re.compile(
    r'\b(?:existing|current|traditional|conventional|previous|prior|most|many|these|such|available|state-of-the-art)\b[^.]{0,80}'
    r'\b(?:do(?:es)? not|did not|are not|is not|cannot|can not|fail(?:s|ed)? to|(?:are|is|remain) limited|lack(?:s|ing)?|'
    r'suffer(?:s)? from|struggle(?:s)? to|ignore(?:s|d)?|overlook(?:s|ed)?|neglect(?:s|ed)?|not (?:been )?(?:considered|addressed|explored))\b|'
    r'\b(?:little|limited|no) (?:research|work|attention|studies)\b[^.]{0,40}\b(?:has|have)\b|'
    r'\b(?:remains?|is still|are still) (?:an? )?(?:open|unsolved|unresolved) (?:problem|challenge|issue|question)\b',
    re.IGNORECASE)
_ADDRESS_THESE = re.compile(r'^(?:to (?:address|tackle|overcome|solve|mitigate) (?:these|this|the above|such)|in this (?:paper|work|study), we address)',
                            re.IGNORECASE)
# Method names of the kind compared as baselines ("Logistic Regression, Perceptron, and Adaboost methods are not able to ...")
_BASELINE_NAMES = re.compile(r'logistic regression|perceptron|adaboost|\bsvms?\b|na[iï]ve bayes|\bk-?nn\b|nearest neighbou?r|'
                             r'decision trees?|random forests?|xgboost|\bmlps?\b|\bcnns?\b|\blstms?\b|\bgrus?\b|\brnns?\b|'
                             r'traditional ml|machine learning models', re.IGNORECASE)
# "Advantages and Limitations of the Proposed Approach The proposed ..." (a heading run into the next sentence)
_INLINE_LIMITATION_HEADING = re.compile(
    r'^(?:\d+(?:\.\d+)*\.?\s*)?(?:(?:advantages|strengths) and )?(?:limitations?|weaknesses|threats to validity)'
    r'(?: and (?:future (?:work|directions)|advantages|strengths))?(?: of (?:the|this|our) (?:proposed )?\w+(?: \w+)?)?\s+(?=[A-Z])',
    re.IGNORECASE)
_CITATION = re.compile(r'\[\d+(?:\s*[,–-]\s*\d+)*\]|\bet al\.?|\(\s*[A-Z][a-z]+(?: et al\.)?,? (?:19|20)\d\d[a-z]?\s*\)')
_REFERENCE_TEXT = re.compile(
    r'^\s*(?:\[\d{1,3}\]|\d{1,3}\.)\s+[A-Z][^.]{0,80}?,|\bIn Proceedings\b|\bProc\.\s|\bvol\.\s*\d|\bpp\.\s*\d|\bdoi\b|https?://|'
    r'\barXiv:\d|\bReference source not found\b', re.IGNORECASE)
# formulas: "AC = TP + TN / ...", "P = TP TP + FP"
_FORMULA = re.compile(r'=\s*\(?\s*[A-Z]{1,4}\s*[+\-/*×]|\b(?:TP|TN|FP|FN)\b(?:[^.]*\b(?:TP|TN|FP|FN)\b){2}|=[^=]{0,40}=|'
                      r'=[^.=]{0,80}?\(\d{1,2}\)|\b(?:sigmoid|tanh|softmax|relu)\s*\(|∑|∏|√')
# metric definitions: "Accuracy is the proportion of ...", "Precision (P): the percentage of ..."
_METRIC_DEFINITION = re.compile(
    rf'^(?:the\s+)?{_METRIC}(?:\s*\([A-Za-z0-9]+\))?\s*(?::|is|are|refers to|measures|represents|denotes|indicates|can be defined|is defined)\s',
    re.IGNORECASE)


def bad_sentence(text: str, field: str) -> Optional[str]:
    """Why a sentence does not belong in a summary field (None when it does)."""
    if _STRUCTURE.search(text):
        return "structure announcement"
    stripped = text.rstrip()
    if stripped.endswith((":", ";", ",")) or not re.search(r'[.!?)\]"\'”’%]$', stripped) \
            or re.search(r'[:;]\s*\(?\d{1,2}[.)]$', stripped):
        return "fragment"  # a list lead-in ("... combines:") or a sentence cut off mid-way
    digits = sum(c.isdigit() for c in text) / max(len(text), 1)
    words = re.findall(r"[A-Za-z][A-Za-z'\-]*", text)
    capitalised = sum(w[0].isupper() for w in words) / max(len(words), 1)
    if _REFERENCE_TEXT.search(text) or looks_like_table(text) or _FORMULA.search(text) or (field != "results" and digits > 0.25) \
            or (len(words) >= 12 and capitalised > 0.45):  # table rows read as one run of capitalised cells
        return "table, formula or reference text"
    cites = len(_CITATION.findall(text))
    own = not about_other_work(text) and bool(_OWN_WORK_CUE.search(text) or (field == "experimental_setup" and _SETUP.search(text)))
    # a problem statement may cite examples ("attacks such as botnets [9] or port scans [10]"); it is kept if most of it is words
    gap_with_examples = field == "research_problem" and _GAP.search(text) and len(words) >= 8 * cites
    if not gap_with_examples and (cites >= 3 or (cites >= 2 and not own) or (field != "research_problem" and cites and not own)):
        return "mostly citations"
    if field in ("methodology", "experimental_setup", "contribution") and (is_background(text) or _METRIC_DEFINITION.search(text)) \
            and not (field == "contribution" and re.search(r'\bcontributions? of (?:this|our|the present) (?:paper|survey|review|work|study|article)\b',
                                                           text, re.IGNORECASE)):
        return "background or definition"
    if field in ("experimental_setup", "results") and (_METRIC_DEFINITION.search(text) or _METRIC_EXPLANATION.search(text)):
        return "metric definition"
    if field in ("methodology", "experimental_setup") and (_RESULT_SENTENCE.search(text) or _RESULTS_TALK.search(text)):
        return "results sentence"
    if field in ("methodology", "experimental_setup") and _STRONG_FUTURE.search(text):
        return "future-work sentence"
    if field == "contribution" and len(re.findall(r'\b\d+\.\d+\b|\b\d+(?:\.\d+)?\s?(?:%|percent)', text)) >= 2:
        return "results sentence"
    if field == "research_problem" and _OWN_CLAIM.search(text):
        return "the paper's own claim"
    return None


def clean_for(field: str, sentences: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [s for s in sentences if not bad_sentence(s["text"], field)]


def _link_previous(recs: List[Dict[str, Any]]) -> None:
    """Remember each sentence's predecessor in the same section (context for "It also ..." openers)."""
    for prev, cur in zip([None] + recs[:-1], recs):
        cur["prev"] = prev if prev is not None and prev["section"] == cur["section"] else None


def pick(field: str, sentences: List[Dict[str, Any]], needs_review: bool = False, reason: str = "",
         max_chars: int = MAX_FIELD_CHARS) -> Optional[Dict[str, Any]]:
    """
    A field from candidate sentences: bad sentences are dropped, and a field never opens
    mid-thought ("It also ...", "This limitation ..."): such an opener gets the sentence before
    it when that one reads on its own, otherwise it is skipped. None when nothing is left.
    """
    sentences = _unique(clean_for(field, sentences))
    while sentences and not stands_alone(sentences[0]["text"]):
        prev = sentences[0].get("prev")
        if prev and stands_alone(prev["text"]) and not bad_sentence(prev["text"], field) \
                and prev["text"] not in {s["text"] for s in sentences}:
            sentences = [prev] + sentences
            break
        sentences = sentences[1:]
    kept = _join(sentences, max_chars)
    return _field(_text(kept), _refs(kept), needs_review, reason) if kept else None


# Abstract sentences that say how the paper does it ("using ...", "based on ...")
_HOW = re.compile(r'\b(?:using|based on|by (?:using|applying|combining|integrating|leveraging|employing)|relies on|consists of|'
                  r'composed of|combin\w+|integrat\w+|employ\w*|leverag\w+|appl(?:y|ies|ied))\b', re.IGNORECASE)
# A title that names a method
_METHOD_TITLE = re.compile(
    r'\b(?:learning|neural|networks?|cnn|lstm|gru|rnn|transformer|attention|auto-?encoder|forest|trees?|svm|boost\w*|ensemble|'
    r'federated|gan|clustering|algorithms?|model|framework|approach|method|based|using|hybrid|deep|machine|classifier|'
    r'optimi[sz]\w+|selection|graph|bayes\w*|regression|fuzzy|genetic|swarm|reinforcement)\b', re.IGNORECASE)
# Setup: tools, splits, parameters and hardware
_SETUP = re.compile(
    _CUES["setup"].replace("intel|", r"intel(?=\s*(?:\(r\)\s*)?(?:core|xeon|i\d|processors?|cpus?))|") + r'|\b(?:weka|rapidminer|knime|spark|hadoop|ns-?[23]|mininet|omnet\+*|\d+[\s-]?fold|grid search|'
    r'(?:\d+\s?gb|gb of) (?:of )?(?:ram|memory)|core i\d|xeon|ryzen|geforce|tesla|rtx|gtx|windows \d+|ubuntu|linux|'
    r'\d{2}\s?[:/]\s?\d{2} (?:split|ratio)|(?:training|test(?:ing)?|validation) (?:set|data|samples?)\b[^.]{0,40}\d+\s?%|'
    r'\d+\s?%[^.]{0,40}(?:training|test(?:ing)?|validation)|random(?:ly)? (?:split|divided|partitioned)|'
    r'(?:split|divided|partitioned) into (?:training|train|two)|\d{2}\s?[:/]\s?\d{2}(?:\s?[:/]\s?\d{2})?(?=\s|,|\))|'
    r'pyspark|pandas|numpy|standard ?scaler|min-?max ?scal\w*|wireshark|tcpdump|scapy|cicflowmeter|nprobe|dpkt|zeek|bro|'
    r'virtual ?box|vmware|docker|ryu|onos|opendaylight|hping3?|raspberry pi)\b', re.IGNORECASE)
# The paper's own limitations, in its conclusion, discussion or results (flagged "check")
_OWN_LIMITATION = re.compile(
    r'\b(?:limitations?|drawbacks?|shortcomings?|weakness(?:es)?|disadvantages?|downsides?)\b|'
    r'\b(?:tested|evaluated|validated|experimented)\b[^.]{0,40}\bonly (?:on|with|one|a single|two|\d)\b|'
    r'\b(?:trained|tested|evaluated|validated) only (?:on|with|using)\b|'
    r'\brequires? (?:a )?(?:long|longer|large|larger|high|more|significant|extensive) (?:training|amounts?|memory|labell?ed|computation\w*|time|resources?)\b|'
    r'\bhigh (?:memory|computational) (?:usage|cost|consumption|requirements?|complexity)\b|'
    r'\b(?:limited|restricted) (?:only )?to\b|\bonly (?:been )?(?:evaluated|tested|considered|validated|focus\w*|applied|examined|'
    r'used|blocks?|detects?|works?|handles?|supports?|covers?)\b|'
    r'\b(?:is|was|were|are|has|have) not (?:yet )?(?:been )?(?:evaluated|tested|considered|addressed|explored|investigated|validated|'
    r'studied|examined|illustrated|covered|included|implemented|handled|supported|discussed)\b|'
    r'\bdoes not (?:yet )?(?:consider|address|handle|support|account|cover|include)\b|\bremains? (?:an )?(?:open|unsolved|challenging)\b|'
    r'\b(?:still )?room for improvement\b|\bstill not\b|\b(?:the )?lack of\b|\bperform\w* (?:poorly|worse)\b|'
    r'\b(?:very |relatively |quite )?(?:low|poor) (?:for|on|in) (?:the )?(?:minority|rare|u2r|r2l|some)\b|'
    r'\b(?:might|may|could) be (?:overlooked|missed)\b|\b(?:drops?|decreas\w+|degrad\w+) (?:dramatically|significantly|sharply|considerably)\b|'
    r'\bnot (?:able|capable) to\b|'
    # "cannot detect / fit / rule out ...", but not "cannot be neglected", "cannot appear in both subsets"
    r'\b(?:cannot|can not|could not|unable to|is unable to|are unable to)\b(?! (?:be )?(?:neglected|ignored|denied|overemphasi[sz]ed|'
    r'overstated|underestimated|appear|exceed|both|only|but))|\btime[- ]consuming\b|'
    r'\bcomputationally (?:expensive|intensive|costly|demanding)\b|\bmay benefit from more\b|\bfail(?:s|ed)? to\b|'
    r'\b(?:minor |slight |small )?compromise\b|\b(?:higher|longer|more|increased) (?:training|computation(?:al)?|prediction|inference|'
    r'detection|execution|processing) (?:time|cost|overhead)\b|\bconsumes? (?:more|higher)\b|\bstill (?:unreliable|low|poor|difficult)\b|'
    r'\bunreliable\b|\b(?:significantly|much|considerably) (?:lower|worse|poorer) (?:performance|accuracy|detection|results?|f1|'
    r'classification|numbers|dr|recall|precision)\b|\b(?:are|is|were|was) (?:significantly|much|considerably) (?:lower|worse|poorer)\b|'
    r'\bvar(?:y|ies) significantly\b|\bnot (?:as )?(?:efficient|effective|accurate)\b', re.IGNORECASE)
# ... unless the sentence is about other work or about what the paper overcomes
_ABOUT_OTHERS = re.compile(
    r'\b(?:overcom\w*|address(?:es|ing)?|compensat\w*|tackl(?:e|es|ing)|solv(?:e|es|ing)|mitigat(?:e|es|ing)|alleviat\w*|traditional|conventional|existing|'
    r'current (?:ids|systems?|methods?|approaches|solutions)|previous|prior|standalone|signature-based|misuse-based|baseline|'
    r'state[- ]of[- ]the[- ]art|other (?:models?|methods?|approaches|classifiers|algorithms)|'
    r'(?:individual|single|solo) (?:models?|classifiers?|learners?))\b', re.IGNORECASE)


def build_summary(pages: Sequence[str], abstract: str = "", paper_type: Optional[str] = None,
                  datasets_used: Optional[List[str]] = None, title: str = "") -> Dict[str, Dict[str, Any]]:
    """
    Summary fields for one paper: {key: {text, refs: [{page, section}], needs_review, review_reason}}.
    Text comes only from the paper's own sections (never Related Work or References),
    as whole sentences, at most about MAX_FIELD_CHARS characters per field.
    Each field has a fixed fallback order; a pick from a fallback is flagged "check" with the reason.
    """
    survey = (paper_type or "").lower() == "survey"
    pages = summary_pages(pages)
    records = [r for r in sentence_records(pages) if is_prose(r["text"])]
    own = [r for r in records if r["section"] not in NOT_OWN_SECTIONS]
    abstract_recs = _abstract_records(abstract, pages) if abstract else [r for r in own if r["section"] == "Abstract"]
    _link_previous(own)
    _link_previous(abstract_recs)
    position = {id(r): i for i, r in enumerate(own)}

    def in_sections(names, rx=None, this_work=False, skip_other=False):
        return [r for r in own if r["section"] in names
                and (rx is None or rx.search(r["text"]))
                and (not this_work or _THIS_WORK.search(r["text"]))
                and (not skip_other or not about_other_work(r["text"]))]

    method_rx = re.compile(_CUES["method"], re.IGNORECASE)
    results_rx = _RESULT_SENTENCE
    future_rx = re.compile(_CUES["future"] + r'|\bfuture works?\b|\bfurther (?:\w+ ){0,3}(?:is|are|will be) (?:required|needed|necessary|essential)\b',
                           re.IGNORECASE)
    closing = ["Conclusion", "Future Scope", "Limitations"]
    fields: Dict[str, Dict[str, Any]] = {}

    # Research problem: the abstract's opening (before it says what the paper does), else the introduction
    opening = []
    for r in abstract_recs:
        if _CONTRIBUTION_CUE.search(r["text"]) or method_rx.search(r["text"]):
            break
        opening.append(r)
    intro_problem = in_sections(["Introduction"], _PROBLEM_CUE)
    # sentences that state a problem come before general growth background ("IoT connections are increasing")
    opening_strong = [r for r in opening if _STRONG_PROBLEM.search(r["text"])]
    intro_strong = [r for r in in_sections(["Introduction", "General Content"], _STRONG_PROBLEM)
                    if not _OWN_METHOD.search(r["text"]) and not _OUTCOME.search(r["text"])]
    # a stated gap in existing work ("most existing efforts do not consider ...", "these methods are limited in ..."),
    # and the sentence just before "To address these challenges, this paper proposes ..."
    early = [r for r in abstract_recs + in_sections(["Introduction", "General Content"])[:40]
             if not _OWN_METHOD.search(r["text"]) and not _OWN_CLAIM.search(r["text"])]
    gap = [r for r in early if _GAP.search(r["text"])]
    for r in abstract_recs + in_sections(["Introduction", "General Content"])[:40]:
        if _ADDRESS_THESE.search(r["text"]) and r.get("prev") and r["prev"] not in gap and not _OWN_METHOD.search(r["prev"]["text"]):
            gap.insert(0, r["prev"])
    kept_gap: List[Dict[str, Any]] = []
    for r in gap:  # the abstract and the introduction often state the same gap twice
        words = set(re.findall(r"[a-z]{3,}", r["text"].lower()))
        if not any(len(words & k) >= 0.7 * max(1, min(len(words), len(k))) for k in
                   (set(re.findall(r"[a-z]{3,}", g["text"].lower())) for g in kept_gap)):
            kept_gap.append(r)
    gap = kept_gap
    fields["research_problem"] = (
        pick("research_problem", gap[:3], max_chars=1200)
        or pick("research_problem", opening_strong[:4])
        or pick("research_problem", intro_strong[:4], max_chars=1200)
        or pick("research_problem", opening[:4], True, "No explicit problem statement; the abstract's opening (background) used.")
        or pick("research_problem", intro_problem[:6], True, "No explicit problem statement; background from the introduction used.",
                max_chars=1200)
        or pick("research_problem", in_sections(["Introduction", "General Content"])[:4], True,
                "No problem statement found; first sentences of the introduction used.")
        or _missing()
    )

    # Contribution: what the paper says it contributes / proposes (abstract and introduction)
    explicit, after = [], 0
    for r in in_sections(["Introduction", "General Content", "Abstract"]):
        if _CONTRIBUTION_STATEMENT.search(r["text"]) and _THIS_WORK.search(r["text"]) or after:
            explicit.append(r)
            introduces_list = r["text"].rstrip().endswith(":") or re.search(r'\b(?:as follows|below|following)\b', r["text"], re.IGNORECASE)
            after = 4 if _CONTRIBUTION_STATEMENT.search(r["text"]) and introduces_list else max(after - 1, 0)
    abstract_claims = [r for r in abstract_recs if _CONTRIBUTION_CUE.search(r["text"]) and not _OTHER_WORK.search(r["text"])]
    intro_claims = in_sections(["Introduction", "General Content"], _CONTRIBUTION_CUE, this_work=True, skip_other=True)
    abstract_own = [r for r in abstract_recs if (_OWN_METHOD.search(r["text"]) or method_rx.search(r["text"]))
                    and not _OTHER_WORK.search(r["text"])]
    fields["contribution"] = (
        pick("contribution", explicit[:6])
        or pick("contribution", abstract_claims[:3] + intro_claims[:2])
        or pick("contribution", abstract_own[:3], True, "No contribution statement; the abstract's sentences about the proposed work used.")
        or pick("contribution", in_sections(["Introduction", "General Content"], _OWN_METHOD, skip_other=True)[:3], True,
                "No contribution statement; the introduction's sentences about the proposed work used.")
        or pick("contribution", in_sections(closing, _CONTRIBUTION_CUE, this_work=True)[:3], True,
                "Taken from the conclusion; no contribution statement in the abstract or introduction.")
        or _missing()
    )

    # Methodology: methodology section (own work) -> abstract on the proposed method ->
    # introduction contribution sentences -> other sections on the proposed method -> the method in the title
    if survey:
        fields["methodology"] = _field(NOT_APPLICABLE_SURVEY, [])
    else:
        method_section = clean_for("methodology", in_sections(["Methodology"]))
        # prefer the paper's own work: start at its first "we / our / the proposed / in this paper" sentence
        own_idx = [i for i, r in enumerate(method_section) if is_own_work(r["text"])]
        start = 0 if own_idx and own_idx[0] <= 2 else (own_idx[0] if own_idx else 0)
        own_first = method_section[start:] if own_idx else []
        describes_method = any(method_rx.search(r["text"]) or _OWN_METHOD.search(r["text"]) or _THIS_WORK.search(r["text"])
                               for r in method_section)
        abstract_method = [r for r in abstract_recs
                           if (_OWN_METHOD.search(r["text"]) or method_rx.search(r["text"]) or _HOW.search(r["text"]))
                           and not _OTHER_WORK.search(r["text"]) and not results_rx.search(r["text"])]
        title_ok = bool(title) and _METHOD_TITLE.search(title)
        fields["methodology"] = (
            pick("methodology", own_first)
            or (pick("methodology", method_section) if describes_method else None)
            or pick("methodology", abstract_method[:5], True,
                    "The methodology section is missing or does not describe the paper's own method; "
                    "the abstract's sentences about the proposed method used.")
            or pick("methodology", intro_claims[:4], True,
                    "No method description in the methodology section or abstract; contribution sentences from the introduction used.")
            or pick("methodology", in_sections(["Experiments", "Results", "Conclusion"], _OWN_METHOD, skip_other=True)[:4], True,
                    "No methodology section found; sentences describing the proposed method used.")
            or (_field(f'The title names the method: "{title.strip()}".', [{"page": 1, "section": "Title"}], True,
                       "No description of the method was found in the text; only the title names it.") if title_ok else None)
            or _missing()
        )

    # Datasets: the manifest's verified list, with the pages that mention each dataset
    if survey:
        fields["datasets"] = _field(NOT_APPLICABLE_SURVEY, [])
    else:
        names = [d for d in (datasets_used or []) if d and d.strip()]
        reason = ""
        own_data: List[Dict[str, Any]] = []
        if not names:
            # not in the manifest: known datasets the paper names in its abstract or at least twice,
            # then other "<Name> dataset" mentions, then its description of data it collected itself
            text = " ".join(r["text"] for r in own + abstract_recs)
            names = [n for n, pat in KNOWN_DATASETS
                     if re.search(pat, " ".join(r["text"] for r in abstract_recs), re.IGNORECASE)
                     or len(re.findall(rf'(?<![a-z0-9]){pat}(?![a-z0-9])', text, re.IGNORECASE)) >= 2]
            unlisted, _ = detect_unlisted_datasets(own, abstract_recs)
            names += [n for n in unlisted if n not in names]
            reason = "Not listed in the manifest; detected from the paper's text."
            if not names:
                own_data = [r for r in abstract_recs + own if _OWN_DATA.search(r["text"]) and not _OTHER_WORK.search(r["text"])
                            and (r["section"] in ("Abstract", "Dataset", "Experiments", "Methodology") or _THIS_WORK.search(r["text"]))]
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
        if names:
            fields["datasets"] = _field(", ".join(names), _refs(mentions), bool(notes), " ".join(notes))
        else:
            fields["datasets"] = (
                _from(own_data[:2], True, "No named dataset; the paper's description of the data it collected or used is shown.")
                or _missing()
            )

    # Experimental setup
    if survey:
        fields["experimental_setup"] = _field(NOT_APPLICABLE_SURVEY, [])
    else:
        # experiment sections (setup sentences, not the scores) -> any sentence naming tools, splits,
        # parameters or hardware, anywhere in the paper's own text
        exp = [r for r in clean_for("experimental_setup", in_sections(["Experiments"])) if not results_rx.search(r["text"])]
        exp_setup = [r for r in exp if _SETUP.search(r["text"])]
        anywhere = [r for r in abstract_recs + in_sections(["Methodology", "Results", "Dataset", "General Content", "Conclusion",
                                                             "Introduction", "Future Scope"], _SETUP, skip_other=True)
                    if _SETUP.search(r["text"]) and (r["section"] != "Introduction" or is_own_work(r["text"]))]
        fields["experimental_setup"] = (
            (pick("experimental_setup", exp) if exp_setup or not anywhere else None)
            or pick("experimental_setup", anywhere[:6], True,
                    "No experimental setup section found; sentences naming tools, splits, parameters or hardware used.")
            or pick("experimental_setup", exp, True, "The experiments section names no tools, splits or parameters; check it.")
            or _missing()
        )

    # Results: metric sentences first (value, metric and dataset kept together), in reading order
    if survey:
        fields["results"] = _field(NOT_APPLICABLE_SURVEY, [])
    else:
        dataset_names = [d for d in (datasets_used or []) if d]
        # results/evaluation sections -> numbers in the abstract -> numbers in the conclusion -> tables
        # the results section, plus experiment-section sentences that report numbers or outcomes
        section_recs = clean_for("results", [r for r in own if r["section"] == "Results" or (
            r["section"] == "Experiments" and (results_rx.search(r["text"]) or _OUTCOME.search(r["text"])))])
        chosen, needs_review, reason = [], False, ""
        metric = [r for r in section_recs if results_rx.search(r["text"]) and not _OTHER_WORK.search(r["text"])]
        # without metric values, sentences that state an outcome; never setup or protocol description
        outcome = [r for r in section_recs if _OUTCOME.search(r["text"]) and not _OTHER_WORK.search(r["text"])]
        if metric or outcome:
            chosen = metric if len(metric) >= 2 else _unique(metric + outcome)
            chosen = sorted(_unique(chosen), key=lambda r: position[id(r)])
            if not metric:
                needs_review, reason = True, "The results section reports no metric values; sentences stating outcomes used."
        else:
            abstract_numbers = [r for r in abstract_recs if results_rx.search(r["text"]) and not _OTHER_WORK.search(r["text"])]
            conclusion_numbers = in_sections(["Conclusion", "Future Scope"], results_rx, skip_other=True)[:4]
            other_numbers = in_sections(["General Content", "Methodology", "Experiments"], results_rx, this_work=True, skip_other=True)[:4]
            for recs, why in ((abstract_numbers, "No results section found; the abstract's reported figures used."),
                              (conclusion_numbers, "No results section found; figures stated in the conclusion used."),
                              (other_numbers, "No results section found; sentences reporting metric values used."),
                              (in_sections(["Conclusion", "Future Scope", "Methodology", "General Content"], _OUTCOME, skip_other=True)[:4],
                               "No results section or reported figures found; sentences stating the paper's outcomes used.")):
                recs = clean_for("results", recs)
                if recs:
                    chosen, needs_review, reason = recs, True, why
                    break
        # the field opens with a sentence that reads on its own
        chosen = _unique(chosen)
        while chosen and not stands_alone(chosen[0]["text"]):
            prev = chosen[0].get("prev")
            if prev and stands_alone(prev["text"]) and not bad_sentence(prev["text"], "results") and prev not in chosen:
                chosen = [prev] + chosen
                break
            chosen = chosen[1:]
        figs = key_figures(chosen + [r for r in abstract_recs if results_rx.search(r["text"])], dataset_names)
        prefix = f"Key figures: {'; '.join(figs)}. " if figs else ""
        table_refs: List[Dict[str, Any]] = []
        if not figs:
            # the numbers may only be in tables: best value per metric, with the table and page
            tfigs = table_key_figures(pages)
            if tfigs:
                prefix = f"Key figures: {format_table_figures(tfigs)}. "
                table_refs = [{"page": t["page"], "section": t["table"]} for t in tfigs]
                needs_review = True
                reason = " ".join(x for x in ["Key figures were read from the paper's tables; check them.",
                                              reason if reason != "The results section reports no metric values." else ""] if x)
        kept = _join(_unique(chosen), MAX_FIELD_CHARS - len(prefix))
        fields["results"] = (_field((prefix + _text(kept)).strip(), _refs(kept + table_refs), needs_review, reason)
                             if kept or table_refs
                             else _missing())

    # Limitations
    def not_others(recs):  # "overcoming the limitations of existing IDS" is about other work
        return [r for r in recs if not _OTHERS_LIMITATION.search(r["text"])]
    # limitation section -> "limitation / drawback" in the closing sections and results ->
    # conclusion / discussion sentences about the paper's OWN work ("only tested on", "was not evaluated") -> Not found
    def own_limits(recs):
        return [r for r in recs if _OWN_LIMITATION.search(r["text"]) and not _ABOUT_OTHERS.search(r["text"])
                and not _OTHERS_LIMITATION.search(r["text"]) and not re.search(r'\bnot only\b|\btheir\b', r["text"], re.IGNORECASE)
                # a sentence naming baseline methods (not the paper's own, as named in its title) is about the baselines
                and not (r["section"] in ("Results", "Experiments") and not re.search(r'\b(?:our|the proposed|proposed|we)\b', r["text"], re.IGNORECASE)
                         and any(n.lower() not in (title or "").lower() for n in _BASELINE_NAMES.findall(r["text"]))
                         and _BASELINE_NAMES.search(r["text"]))]
    lim_section = in_sections(["Limitations"], skip_other=True)
    # "Advantages and Limitations of the Proposed Approach The proposed ..." run into a sentence: that sentence
    # and the next few in its section are the paper's limitation discussion
    if not lim_section:
        for i, r in enumerate(own):
            m = _INLINE_LIMITATION_HEADING.match(r["text"])
            if m and r["section"] not in ("Introduction", "Related Work", "Abstract"):
                rest = r["text"][m.end():]
                lim_section = [dict(r, text=rest)] + [x for x in own[i + 1:i + 5] if x["section"] == r["section"]]
                for prev, cur in zip(lim_section, lim_section[1:]):
                    cur["prev"] = prev
                lim_section = own_limits(lim_section) or lim_section[:2]
                break
    lim_explicit = not_others(in_sections(closing + ["Results", "Experiments"], _EXPLICIT_LIMITATION, skip_other=True))
    lim_explicit = [r for r in lim_explicit if not _ABOUT_OTHERS.search(r["text"])]
    # a "Challenges / Limitations" section before the paper's own method is usually background
    # about the field, not this paper's limitations
    method_start = min((position[id(r)] for r in own if r["section"] in ("Methodology", "Experiments", "Results")), default=None)
    early = (bool(lim_section) and method_start is not None and id(lim_section[0]) in position
             and position[id(lim_section[0])] < method_start)
    fields["limitations"] = (
        pick("limitations", lim_section, early, "Taken from a challenges/limitations section that comes before the paper's own method; "
                                                "it may describe the field rather than this paper.")
        or pick("limitations", lim_explicit[:4])
        or pick("limitations", own_limits(in_sections(closing, skip_other=True))[:3], True,
                "No limitations section; sentences in the conclusion about the paper's own shortcomings used.")
        or pick("limitations", own_limits(in_sections(["Results", "Experiments"], skip_other=True))[:3], True,
                "No limitations section; sentences in the results or discussion about the paper's own shortcomings used.")
        or pick("limitations", [r for r in own_limits(in_sections(["Methodology", "Dataset", "General Content"],
                                                                  this_work=True, skip_other=True))][:2], True,
                "Sentences about the paper's own work that suggest a limitation (from the method or data description); check them.")
        or _missing()
    )

    # future-work section -> conclusion sentences ("in future", "we plan", "will be extended", "further work")
    fut_explicit = in_sections(closing, _EXPLICIT_FUTURE, skip_other=True)
    fut_section = in_sections(["Future Scope"], future_rx, skip_other=True)
    fut_loose = in_sections(closing + ["Results"], future_rx, skip_other=True)
    fields["future_work"] = (
        pick("future_work", _unique(fut_section + fut_explicit)[:6])
        or pick("future_work", fut_loose[:3], True, "Inferred from sentences about planned work; no explicit future-work statement.")
        or (pick("future_work", in_sections(["Future Scope"])[:5], True, "First sentences of the future-directions section used.") if survey else None)
        # in results and experiments "we will ..." usually describes the paper's own next step, so only
        # plain future-work wording counts there
        or pick("future_work", (in_sections(closing, _MORE_FUTURE, skip_other=True)
                                + in_sections(["Results", "Experiments"], _STRONG_FUTURE, skip_other=True)
                                + [r for r in abstract_recs if _STRONG_FUTURE.search(r["text"])])[:3], True,
                "Sentences in the conclusion, discussion or abstract about planned work; check them.")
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


# ---------------------------------------------------------------- search card snippet
# Openers that point back to something the reader has not seen ("This shows ...", "The latter ...").
# Plain connectives ("However, ...", "Moreover, ...") still read fine on their own.
_NEEDS_CONTEXT = re.compile(
    r'^(?:this|these|that|those|it|its|they|their|them|such|here|similarly|likewise|'
    r'the latter|the former|the results?|the above|as a result|as such|on the other hand|'
    r'in this (?:way|case|context)|for this reason|to this end|in contrast)\b',
    re.IGNORECASE)
# ... unless the opener names the paper itself: "This paper proposes ...", "This study presents ..."
_SELF_REFERENCE = re.compile(r'^(?:this|the present|our)\s+(?:paper|study|work|article|research|survey|review|letter|thesis|chapter)\b', re.IGNORECASE)


def stands_alone(sentence: str) -> bool:
    """A sentence a reader can understand without the one before it."""
    s = sentence.strip().lstrip('("[')
    if not s or not (s[0].isupper() or s[0].isdigit()):
        return False
    return bool(_SELF_REFERENCE.match(s)) or not _NEEDS_CONTEXT.match(s)


# "... addresses these challenges", "... to overcome the above limitations": points back to text not shown
_BACK_REFERENCE = re.compile(
    r'\b(?:these|those|such|the above|aforementioned|the aforementioned|said)\s+(?:\w+\s+)?'
    r'(?:challenges?|limitations?|issues?|problems?|gaps?|shortcomings?|drawbacks?|concerns?|difficulties|questions?)\b',
    re.IGNORECASE)
# "The main contributions of this paper are as follows: Development of ..." -> "Development of ..."
_LEAD_IN = re.compile(
    r'^(?:[^:]{0,120}\b(?:as follows|following|listed below|summari[sz]ed (?:as|below)|below|threefold|twofold|fourfold)'
    r'|[^:]{0,120}\bcontributions?\b[^:]{0,100})\s*[:;]\s*(?:[-•–]\s*|\(?\d+[.)]\s*)?', re.IGNORECASE)


def _drop_lead_in(sentence: str) -> str:
    m = _LEAD_IN.match(sentence)
    if not m:
        return sentence
    rest = sentence[m.end():].strip()
    return rest[0].upper() + rest[1:] if rest else ""  # a bare lead-in ("... as follows: 1.") is dropped


def card_snippet(contribution: Optional[str], abstract: Optional[str], *fallbacks: Optional[str],
                 max_chars: int = 320) -> str:
    """
    One or two whole sentences for a search result card: the paper's contribution if it
    was found, otherwise the opening of its abstract (then any fallback text, e.g. the
    research problem when a paper has no abstract). The first sentence always stands alone.
    """
    for source in (contribution, abstract, *fallbacks):
        text = clean_text(source or "")
        if not text or text in (NOT_REPORTED, NOT_APPLICABLE_SURVEY) or text.startswith("Not found"):
            continue
        sents = [_drop_lead_in(s) for s in split_sentences(text)]
        sents = [s for s in sents if is_prose(s) and not looks_like_table(s)]
        start = next((i for i, s in enumerate(sents) if stands_alone(s) and not _BACK_REFERENCE.search(s)), None)
        if start is None:
            continue
        out = sents[start]
        nxt = sents[start + 1] if start + 1 < len(sents) else None
        if nxt and len(out) + 1 + len(nxt) <= max_chars:
            out += " " + nxt
        return out
    return ""
