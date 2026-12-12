import os
import re
import csv
import uuid
import hashlib
import logging
from pathlib import Path
from collections import Counter
from typing import Dict, Any, List, Optional, Tuple, Sequence
from sqlalchemy.orm import Session
try:
    import pymupdf
except Exception:
    pymupdf = None

try:
    import pypdf
except Exception:
    pypdf = None



from backend.app.config import settings
from backend.app.models.paper import Paper
from backend.app.models.chunk import PaperSectionChunk
from backend.app.models.analysis import PaperAnalysis
from backend.app.models.corpus_version import CorpusVersion

logger = logging.getLogger(__name__)

def normalize_text(text: str) -> str:
    """Normalize text for comparisons and indexing."""
    if not text:
        return ""
    text = text.lower()
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()

def clean_title_from_filename(filename: str) -> str:
    name = os.path.splitext(filename)[0]
    name = name.replace("+", " ").replace("_", " ").replace("-", " ")
    name = re.sub(r'^(?:[0-9]+|[a-z0-9]{6,})\s+', '', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name

ACRONYMS = {
    'cnn', 'lstm', 'ids', 'ddos', 'iiot', 'sdn', 'iot', 'nlp', 'ai', 'ann', 
    'dnn', 'ml', 'rnn', 'gru', 'bilstm', 'bigru', 'tcn', 'tabtransformer',
    'cicids2017', 'cse-cic-ids2018', 'unsw-nb15', 'nb15', 'kdd', 'nsl-kdd',
    'bot-iot', 'ton-iot', 'wustl-iiot', 'insdn', 'knovo', 'iomt', 'dos',
    'hednn-id', 'tl-cnn-ids', 'iclr', 'url', 'urls', 'rf'
}

LOWERCASE_WORDS = {
    'a', 'an', 'and', 'as', 'at', 'but', 'by', 'for', 'in', 'nor', 'of', 'on', 'or', 'so', 'the', 'to', 'up', 'yet', 'with'
}

def clean_ligatures(text: str) -> str:
    if not text:
        return ""
    text = text.replace('\ufb01', 'fi')
    text = text.replace('\ufb02', 'fl')
    text = text.replace('\ufb00', 'ff')
    text = text.replace('\ufb03', 'ffi')
    text = text.replace('\ufb04', 'ffl')
    text = text.replace('–', '-')
    text = text.replace('—', '-')
    text = text.replace('“', '"').replace('”', '"')
    text = text.replace('‘', "'").replace('’', "'")
    text = text.replace('’', "'")
    text = text.replace('·', ' ')
    text = text.replace('•', ' ')
    text = re.sub(r'[\u2010\u2011\u2012\u2013\u2014\u2212]', '-', text)
    return text

def to_smart_title_case(title: str) -> str:
    """Convert ALL CAPS titles or messy casing to standard academic Title Case while preserving acronyms."""
    letters = [c for c in title if c.isalpha()]
    if not letters:
        return title
    upper_count = sum(1 for c in letters if c.isupper())
    is_mostly_upper = (upper_count / len(letters)) > 0.7
    
    if not is_mostly_upper:
        if title and title[0].islower():
            title = title[0].upper() + title[1:]
        return title
    
    words = title.split()
    cased_words = []
    
    for idx, w in enumerate(words):
        prefix = ""
        suffix = ""
        clean_w = w
        while clean_w and clean_w[0] in '("\'[':
            prefix += clean_w[0]
            clean_w = clean_w[1:]
        while clean_w and clean_w[-1] in ')\'"]:;,.-':
            suffix = clean_w[-1] + suffix
            clean_w = clean_w[:-1]
        
        if '-' in clean_w:
            sub_parts = clean_w.split('-')
            cased_subs = []
            for s in sub_parts:
                s_lower = s.lower()
                if s_lower in ACRONYMS:
                    cased_subs.append(s.upper())
                elif s_lower in LOWERCASE_WORDS and idx > 0:
                    cased_subs.append(s_lower)
                else:
                    cased_subs.append(s.capitalize())
            cased_w = '-'.join(cased_subs)
        else:
            w_lower = clean_w.lower()
            if w_lower in ACRONYMS:
                cased_w = clean_w.upper()
            elif w_lower in LOWERCASE_WORDS and idx > 0 and not (cased_words and cased_words[-1].endswith(':')):
                cased_w = w_lower
            else:
                cased_w = clean_w.capitalize()
                
        cased_words.append(prefix + cased_w + suffix)
        
    res = " ".join(cased_words)
    if res and res[0].islower():
        res = res[0].upper() + res[1:]
    return res

HEADER_PATTERNS = [
    r'^(?:https?://|www\.)',
    r'^(?:doi(?::|\.org)|10\.\d{4,9}/)',
    r'^(?:e-?)?issn\b',
    r'^(?:print|online)\s+issn',
    r'^(?:vol(?:ume|\.)?|issue|no\.)\b',
    r'^[©@]',
    r'^(?:copyright|all\s+rights\s+reserved)',
    r'^(?:received|revised|accepted|published|published\s+online)\b',
    r'^review\s+(?:began|ended)',
    r'^contents\s+lists\s+available',
    r'^journal\s+homepage',
    r'^available\s+online',
    r'^(?:original|research|review)\s+(?:article|study|paper)\b',
    r'^article\s+info',
    r'^keywords\b',
    r'^arxiv:\s*\d+\.\d+',
    r'^published\s+as\s+a\s+conference',
    r'^this\s+work\s+is\s+licensed',
    r'^this\s+article\s+has\s+been\s+accepted',
    r'^general\s+rights',
    r'^how\s+to\s+cite',
    r'^citation:',
    r'^special\s+issue',
    r'^page\s+\d+',
    r'^\d+(\s*\(\d+\))?$',
    r'^[‒\-\—]\s*\d+\s*[‒\-\—]$',
    r'^\[\d+\]$',
    r'^udc\b',
    r'^preprint\b',
    r'^posted\s+date:',
    r'impact\s+factor',
    r'^date\s+of\s+publication',
    r'^digital\s+object\s+identifier',
    r'^article\b',
    r'^acta\s+polytechnica\s+hungarica',
    r'^engineering,\s*technology\s*&\s*applied\s*science\s*research',
    r'^asian\s+journal\s+of\s+computer\s+science',
    r'^international\s+journal\s+of',
    r'^international\s+research\s+journal\s+of',
    r'^ssrg\s+international\s+journal',
    r'^journal\s+of\s+information\s+and\s+computing',
    r'^mühendislik\s+bilimleri',
    r'^journal\s+of\s+engineering\s+sciences',
    r'^infocommunications\s+journal',
    r'^journal\s+of\s+advance\s+and\s+future\s+research',
    r'^journal\s+of\s+computing\s+&\s+biomedical',
    r'^computer\s+modeling\s+in\s+engineering',
    r'^journal\s+of\s+theoretical\s+and\s+applied',
    r'^shodhkosh:\s+journal',
    r'^advanced\s+information\s+systems',
    r'^the\s+journal\s+of\s+supercomputing',
    r'^ieee\s+transactions\s+on\s+emerging',
    r'^journal\s+of\s+intelligent\s+decision\s+making',
    r'^journal\s+of\s+al\s*-qadisiyah',
    r'^frontiers\s+in\s+artificial\s+intelligence',
    r'^unrestricted\s+use,\s*distribution'
]

def is_header_noise(line: str) -> bool:
    l = line.strip().lower()
    if len(l) < 3:
        return True
    for pat in HEADER_PATTERNS:
        if re.search(pat, l):
            return True
    return False

def is_author_or_body(line: str) -> bool:
    l = line.strip().lower()
    if re.search(r'\b(?:abstract|a\s+b\s+s\s+t\s+r\s+a\s+c\s+t|keywords?|index\s+terms?)\b', l):
        return True
    if re.search(r'\b(?:department|faculty|school|institute|university|college|laboratory|lab)\b', l):
        return True
    if any(k in l for k in ['@', 'e-mail:', 'emails:', 'corresponding author', 'member, ieee', 'senior member', 'assistant professor']):
        return True
    if re.search(r'\b(?:usa|ukraine|saudi arabia|pakistan|algeria|india|china|malaysia|morocco|finland|italy|turkey|iraq|jordan)\b', l):
        return True
    if re.search(r'^[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+(?:\s*[,*1-9†])', line):
        return True
    return False

def clean_extracted_title(raw_title: str, filename: str = "") -> str:
    """Clean title string by stripping journal prefixes/suffixes, section tags, arXiv IDs, and ligatures."""
    t = clean_ligatures(raw_title)
    # Remove journal names if prepended
    t = re.sub(r'(?i)^(?:Computers\s*(?:&|and)\s*Security|Expert\s*Systems\s*with\s*Applications|IEEE\s*Access|Informatica\s*[0-9]*|Theoretical\s*Computer\s*Science)\s*[:\-\—]?\s*', '', t)
    # Remove journal names if appended
    t = re.sub(r'(?i)\s*[:\-\—]?\s*(?:Computers\s*(?:&|and)\s*Security|Expert\s*Systems\s*with\s*Applications|IEEE\s*Access|Informatica\s*[0-9]*|Theoretical\s*Computer\s*Science|Ingénierie\s*des\s*Systèmes\s*d’Information|Ingénierie\s*des\s*Systèmes\s*d\'Information)$', '', t)
    # Remove trailing section headers like ABSTRACT, Introduction
    t = re.sub(r'(?i)\s+(?:abstract|introduction|keywords?)$', '', t)
    
    # Strip Turkish secondary title if present
    t = re.sub(r'\s+DER[İI]N\s+[ÖO]ĞRENME.*$', '', t, flags=re.IGNORECASE)

    # Check for repeated title (e.g., duplicated half from column text)
    words = t.split()
    half = len(words) // 2
    if half >= 4 and words[:half] == words[half:2*half]:
        t = " ".join(words[:half])

    # Strip author lists if accidentally attached
    t = re.sub(r'(?i)\s+by\s+[A-Z][a-z]+.*$', '', t)

    # Normalize hyphens in titles like "LARGE -S CALE" -> "Large-Scale"
    t = re.sub(r'LARGE\s*-\s*S\s*CALE', 'Large-Scale', t, flags=re.IGNORECASE)
    t = re.sub(r'Ef\s*cient', 'Efficient', t, flags=re.IGNORECASE)
    t = t.strip(' .,-:"\'')
    t = re.sub(r'\s+', ' ', t).strip()

    if len(t.split()) < 3 and filename:
        t = clean_title_from_filename(filename)
    return to_smart_title_case(t)

_HEADING_NUMBER = r'(?:(?:\d+(?:\.\d+)*|[IVX]+|[A-H])(?:[.):]\s*|\s+))?'  # "4. Methods", "4 Methods", "4.Methods"
SECTION_HEADINGS = [
    # (section, heading phrase); a line must be the heading, not merely contain the word
    ("References", r'references|bibliography|acknowledge?ments?|funding|conflicts? of interest|author contributions|data availability'),
    ("Future Scope", r'(?:conclusions?|summary)\s*(?:and|&)\s*future\s+(?:work|scope|directions?|research)|discussion\s*(?:and|&)\s*future\s+(?:work|directions?|research)|future\s+(?:work|scope|directions?|research(?:\s+directions?)?)|open\s+(?:issues|problems|research\s+(?:issues|directions)|challenges)'),
    ("Limitations", r'limitations?(?:\s+(?:and|&)\s+.{0,40})?|threats\s+to\s+validity|challenges(?:\s+and\s+(?:limitations|opportunities))?'),
    ("Conclusion", r'conclusions?|concluding\s+remarks|summary'),
    ("Abstract", r'abstract'),
    ("Introduction", r'introduction'),
    ("Related Work", r'related\s+(?:work|works|studies|research)|literature\s+(?:review|survey)|background(?:\s+and\s+related\s+work)?|previous\s+work|prior\s+work'),
    ("Experiments", r'experimental\s+(?:setup|settings?|design|environment|configuration)|experiments?(?:\s+(?:and|&)\s+(?:results|evaluation))?|implementation(?:\s+details)?|simulation\s+(?:setup|settings?)|training\s+(?:setup|details|configuration)|hyper-?parameters?(?:\s+(?:settings?|tuning))?|evaluation\s+(?:setup|metrics|methodology)|performance\s+metrics'),
    ("Results", r'results?(?:\s+(?:and|&)\s+(?:discussion|analysis|evaluation))?|experimental\s+results|evaluation(?:\s+results)?|performance\s+(?:evaluation|analysis|comparison)|discussion|comparative\s+analysis|comparison\s+with\s+.{0,30}'),
    ("Dataset", r'datasets?(?:\s+(?:description|overview|and\s+preprocessing|details|used))?|data\s*sets?|data\s+(?:collection|description|preprocessing|pre-processing|preparation)|benchmark\s+datasets?|(?:nsl-kdd|unsw-nb15|cic-?ids-?20\d\d|cse-cic-ids2018|bot-iot|ton-iot|cic-?ddos2019|ciciot2023)\s+dataset'),
    ("Methodology", r'methodology|methods?|materials\s+and\s+methods|proposed\s+(?:method(?:ology)?|model|system|approach|framework|architecture|scheme|ids)|system\s+(?:model|architecture|design|overview)|model\s+architecture|(?:our\s+)?approach|framework|architecture'),
]
_SECTION_RES = [(name, re.compile(rf'^{_HEADING_NUMBER}(?:{pat})\s*:?$', re.IGNORECASE)) for name, pat in SECTION_HEADINGS]


def detect_section_heading(line: str) -> Optional[str]:
    """Return the section a line opens, or None. Captions and sentences never match."""
    text = re.sub(r'\s+', ' ', clean_ligatures(line)).strip()
    if not text or len(text) > 70 or len(text.split()) > 9:
        return None
    if re.match(r'(?i)^(?:table|fig\.?|figure|algorithm|eq\.?|equation)\s*\d', text):
        return None
    # An unnumbered lowercase line is a wrapped sentence fragment ("approach"), not a heading
    if not re.match(r'^(?:\d|[IVX]+[.)\s]|[A-H][.)]\s)', text) and not text[0].isupper():
        return None
    for name, rx in _SECTION_RES:
        if rx.match(text):
            return name
    return None


_REFERENCE_LIST_HEADING = re.compile(r'^\s*(?:\d+\.?\s*|[IVX]+\.?\s*)?(?:references|bibliography|literature cited)\s*:?\s*$', re.IGNORECASE)
_TABLE_CAPTION = re.compile(r'^\s*table\s+([IVXL]+|\d+)\b\s*[.:\-–]?\s*(.*)$', re.IGNORECASE)
_NUMBERED_LINE = re.compile(r'^(?:\d+(?:\.\d+)*\.?|[IVX]+\.|[A-H]\.)\s')  # only numbered headings end a table
_FIGURE_CAPTION = re.compile(r'^\s*(?:fig\.?|figure)\s*\d', re.IGNORECASE)


# Extra headings beyond SECTION_HEADINGS (results / experiment names, numbered or capitalised single words).
# Multi-word headings match in any case; single words ("Evaluation", "Analysis") only when
# numbered ("V. EVALUATION") or in capitals, so a wrapped word in running text never counts.
_EXTRA_HEADINGS = [
    ("Experiments", r'experiments?\s+(?:and|&)\s+discussions?|experimental\s+(?:study|analysis|work)|simulation\s+(?:environment|parameters)'),
    ("Results", r'(?:evaluation|analysis)\s+of\s+(?:the\s+)?(?:results?|performance|experiments?)|experimental\s+evaluation|'
                r'performance\s+(?:evaluation|analysis|comparison)s?(?:\s+(?:and|&)\s+.{0,30})?|evaluation\s+(?:and|&)\s+(?:discussion|results|analysis)|'
                r'numerical\s+results|simulations?\s+(?:and|&)?\s*(?:results?|discussion|analysis)|results?\s+of\s+.{0,40}|'
                r'(?!(?:the|our|these|their|its|and|of|in|all|both|such|similar|obtained|above)\b)[A-Za-z][\w\-]*(?:\s+[\w\-]+){0,4}\s+results|comparisons?\s+(?:with|to|against)\s+.{0,40}|comparisons?\s+of\s+(?:the\s+)?(?:results|performance|methods|models|approaches|proposed|classifiers)(?:\s+.{0,30})?|comparative\s+(?:study|evaluation|results)|'
                r'(?:results?\s+)?analysis\s+(?:and|&)\s+discussions?'),
    ("Methodology", r'model(?:l)?ing(?:\s+(?:and|&)\s+.{0,30})?|problem\s+(?:formulation|solving|definition)'),
]
_SINGLE_WORD_HEADINGS = [("Results", r'evaluation|analysis|comparisons?|simulations?|discussion'),
                         ("Experiments", r'experiments?|implementation')]
_EXTRA_RES = [(n, re.compile(rf'^{_HEADING_NUMBER}(?:{p})\s*:?$', re.IGNORECASE)) for n, p in _EXTRA_HEADINGS]
_SINGLE_RES = [(n, re.compile(rf'^(?P<num>{_HEADING_NUMBER})(?:{p})\s*:?$', re.IGNORECASE)) for n, p in _SINGLE_WORD_HEADINGS]

# Last resort for a top-level numbered heading ("4. Experimental Results and Discussion",
# "IV. THE PROPOSED FRAMEWORK", "5. Experiments and Evaluation Metrics"): the exact phrases above
# miss them because of the extra words, and then a whole chapter keeps the previous label.
# Only "4." / "IV." headings count (not "3.2.1" sub-headings), and the first key word decides.
_TOP_LEVEL_HEADING = re.compile(r'^(?:\d{1,2}(?:\.\s*|\s+)|[IVX]{1,5}\.\s*)(?P<title>[A-Z][^\d%=]{2,68})$')
_TOP_LEVEL_KEYWORDS = [
    ("Future Scope", r'future\s+(?:work|scope|directions?|research)|open\s+(?:issues|problems|challenges)'),
    ("Conclusion", r'conclu'),
    ("Limitations", r'limitations?|challenges'),
    ("Related Work", r'related\s+work|literature|background|state\s+of\s+the\s+art|previous\s+work'),
    ("Introduction", r'introduction'),
    ("Results", r'results?\b'),
    ("Experiments", r'experiment|setup|set-up|implementation|metrics|hyper-?parameter'),
    ("Results", r'evaluation|discussion|performance|analysis|comparison'),
    ("Dataset", r'datasets?\b|data\s+sets?\b|data\s+(?:collection|description|pre-?processing|preparation)'),
    ("Methodology", r'method|proposed|approach|framework|architecture|model\b|models\b|algorithm|system\s+design'),
]
_TOP_LEVEL_KEYWORD_RES = [(n, re.compile(rf'(?i)\b(?:{p})')) for n, p in _TOP_LEVEL_KEYWORDS]


def top_level_heading(text: str) -> Optional[str]:
    """Section for a short, title-like top-level numbered heading, by its first key word."""
    m = _TOP_LEVEL_HEADING.match(text)
    if not m:
        return None
    title = m.group("title").strip()
    words = title.split()
    if len(words) > 8 or title[-1] in '.,;:' or re.search(r'[\[\]()]\s*$|\bet al\b|:\s*\S+\s+\S+', title):
        return None  # "Data Pre-processing: After data collection, the ..." is a list item
    long_words = [w for w in words if len(w) > 3]
    if long_words and sum(w[0].isupper() for w in long_words) * 2 < len(long_words):
        return None  # sentence case with several lowercase words: a list item, not a heading
    for name, rx in _TOP_LEVEL_KEYWORD_RES:
        if rx.search(title):
            return name
    return None


def clean_heading_line(line: str) -> str:
    """Some publishers put control characters and special spaces in headings ("5 \x07Conclusion and\xa0future work")."""
    return re.sub(r'[\x00-\x08\x0b-\x1f\x7f -​  ]+', ' ', line).strip()


def section_heading(line: str) -> Optional[str]:
    """The section a line opens (detect_section_heading plus the extra result / experiment headings)."""
    line = clean_heading_line(line)
    found = detect_section_heading(line)
    if found:
        return found
    text = re.sub(r'\s+', ' ', clean_ligatures(line)).strip()
    if not text or len(text) > 70 or len(text.split()) > 9:
        return None
    if re.match(r'(?i)^(?:table|fig\.?|figure|algorithm|eq\.?|equation)\s*\d', text):
        return None
    numbered = bool(re.match(r'^(?:\d+(?:\.\d+)*\.?|[IVX]+[.):]|[A-H][.):])\s', text))
    if not numbered and not text[0].isupper():
        return None
    for name, rx in _EXTRA_RES:
        if rx.match(text):
            return name
    letters = re.sub(r'[^A-Za-z]', '', re.sub(r'^(?:\d+(?:\.\d+)*|[IVX]+|[A-H])[.):]\s', '', text))
    for name, rx in _SINGLE_RES:
        if rx.match(text) and (numbered or letters.isupper()):
            return name
    return None


_ROMAN = {"I": 1, "V": 5, "X": 10}


_SUB_HEADING = re.compile(r'^(\d{1,2})\.\d{1,2}(?:\.\d{1,2})?\.?\s+(?P<title>[A-Z][^\d%=:]{1,60})$')


def sub_heading_label(line: str, chapter: int, chapter_label: str) -> Optional[str]:
    """
    Label for an unrecognised, title-like sub-heading of chapter `chapter` ("4.2 Data Splitting" in
    "4. Methodology"): a clear key word in its own title ("5.2 Dataset Pre-processing" -> Dataset),
    otherwise its chapter's label. None if the line is not such a sub-heading ("4.2 Mbps", a sentence).
    """
    m = _SUB_HEADING.match(re.sub(r'\s+', ' ', clean_ligatures(line)).strip())
    if not m or int(m.group(1)) != chapter:
        return None
    title = m.group("title").strip()
    if len(title.split()) > 8 or title[-1] in '.,;' or len(re.sub(r'[^A-Za-z]', '', title)) < 4:
        return None
    for name, rx in _TOP_LEVEL_KEYWORD_RES:
        if name not in ("Methodology", "Introduction") and rx.search(title):  # "model" is too common to decide
            return name
    return chapter_label


def top_level_number(line: str) -> Optional[Tuple[str, int]]:
    """("arabic", 4) for "4. Results", ("roman", 4) for "IV. RESULTS", None for "3.2 ..." or no number."""
    m = re.match(r'^\s*(?:(\d{1,2})(?:\.\s*|\s+)|([IVX]{1,5})\.\s*)[A-Za-z]', line)
    if not m:
        return None
    if m.group(1):
        return "arabic", int(m.group(1))
    digits = [_ROMAN[c] for c in m.group(2)]
    return "roman", sum(-d if i + 1 < len(digits) and d < digits[i + 1] else d for i, d in enumerate(digits))



# ---------------------------------------------------------------------------
# Publication year
# ---------------------------------------------------------------------------
# The collection only holds papers published in this range
MIN_PUBLICATION_YEAR = 2016
MAX_PUBLICATION_YEAR = 2026

# Any plausible year, so out-of-range years are found and reported instead of silently missed.
# Not part of an ISSN/page range ("1992-8645") or a DOI ("cose.2023.103251").
_YEAR_RX = re.compile(r'(?<![\d.])\b(19[5-9]\d|20\d\d)\b(?![\-–]\d)(?!\.\d)')

# Lines that carry a date unrelated to publication ("Downloaded from ... on: Sep 15, 2026")
_NOT_PUBLICATION_LINE = re.compile(r'\b(?:downloaded|accessed|retrieved)\b', re.IGNORECASE)

# Phrases that introduce the paper's own date, strongest first
_YEAR_CUES = [
    re.compile(r'published(?:\s+online)?|available\s+online|date\s+of\s+publication|publication\s+date|posted\s+date', re.IGNORECASE),
    re.compile(r'©|\bcopyright\b|\(c\)', re.IGNORECASE),
    re.compile(r'\bvol(?:ume)?\.?\s*\d+|\bissue\b|arXiv:\d{4}\.\d{4,5}(?:v\d+)?\s*\[[^\]]*\]', re.IGNORECASE),
    re.compile(r'\baccepted\b', re.IGNORECASE),
    re.compile(r'\breceived\b|\bsubmitted\b', re.IGNORECASE),
]
_CUE_WINDOW = 60  # characters after a cue in which its year must appear

# A year that belongs to a citation: "Smith et al., 2019", "(Check Point Research, 2023)", "[12] ... 2019"
_MONTHS = r'(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?'
# ("Journal (2023)" is a header, not a citation, so a bare "(year)" after a name is not treated as one)
_CITATION_BEFORE = re.compile(
    rf'(?:et\s+al\.?,?\s*\(?|\b(?!(?i:{_MONTHS})\b)[A-Z][A-Za-z\-]+(?:\s+(?:and|&)\s+[A-Z][A-Za-z\-]+)?,\s*)$')


def find_publication_year(text: str) -> Optional[int]:
    """
    The paper's own publication year from its opening pages.

    Ignores "Downloaded on / Accessed / Retrieved" stamps, everything from the reference
    list on, and years that belong to citations. A year next to a publication cue
    ("Published", "©", "Vol. 8, 2020", "Accepted", "Received") wins over a bare year.
    Returns the year as found, even if it is outside the collection's range; callers
    decide whether to accept it.
    """
    kept = []
    for line in text.splitlines():
        if detect_section_heading(line) == "References":
            break
        if _NOT_PUBLICATION_LINE.search(line):
            continue
        kept.append(line)
    body = "\n".join(kept)

    def not_citation(m: "re.Match") -> bool:
        return not _CITATION_BEFORE.search(body[max(0, m.start() - 40):m.start()])

    for cue in _YEAR_CUES:
        for c in cue.finditer(body):
            for m in _YEAR_RX.finditer(body, c.end(), c.end() + _CUE_WINDOW):
                if not_citation(m):
                    return int(m.group(1))

    for m in _YEAR_RX.finditer(body):
        if not_citation(m):
            return int(m.group(1))
    return None


def year_in_range(year: Optional[int]) -> bool:
    return year is not None and MIN_PUBLICATION_YEAR <= year <= MAX_PUBLICATION_YEAR


# ---------------------------------------------------------------------------
# Verified metadata manifest (data/manifest.csv) and duplicate checks
# ---------------------------------------------------------------------------
MANIFEST_FIELDS = ["paper_id", "file_name", "title", "authors", "doi", "venue", "publication_year",
                   "publication_month", "paper_type", "datasets_used", "keywords", "sha256", "verified_by"]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def normalize_doi(doi: Optional[str]) -> Optional[str]:
    if not doi:
        return None
    doi = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', doi.strip(), flags=re.IGNORECASE)
    return doi.lower().rstrip(".,;)") or None


def _split_list(value: str) -> List[str]:
    return [v.strip() for v in (value or "").split(";") if v.strip()]


def _int_or_none(value: str) -> Optional[int]:
    value = (value or "").strip()
    return int(value) if value else None


def load_manifest(path: Optional[Path]) -> List[Dict[str, Any]]:
    """Read data/manifest.csv into typed entries. A missing file means no manifest."""
    if not path or not Path(path).exists():
        return []
    entries = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not (row.get("file_name") or "").strip():
                continue
            entries.append({
                "paper_id": (row.get("paper_id") or "").strip() or None,
                "file_name": row["file_name"].strip(),
                "title": (row.get("title") or "").strip(),
                "authors": (row.get("authors") or "").strip() or None,
                "doi": (row.get("doi") or "").strip() or None,
                "venue": (row.get("venue") or "").strip() or None,
                "publication_year": _int_or_none(row.get("publication_year")),
                "publication_month": _int_or_none(row.get("publication_month")),
                "paper_type": (row.get("paper_type") or "").strip() or None,
                "datasets_used": _split_list(row.get("datasets_used")),
                "keywords": _split_list(row.get("keywords")),
                "sha256": (row.get("sha256") or "").strip().lower() or None,
                "verified_by": (row.get("verified_by") or "").strip() or None,
            })
    return entries


def apply_manifest(data: Dict[str, Any], entry: Dict[str, Any]) -> Dict[str, Any]:
    """Overwrite extracted metadata with the manifest's verified values (manifest wins)."""
    if entry.get("title"):
        data["title"] = entry["title"]
        data["normalized_title"] = normalize_text(entry["title"])
    data["authors"] = entry.get("authors")
    data["doi"] = entry.get("doi")
    data["publisher_source_url"] = f"https://doi.org/{entry['doi']}" if entry.get("doi") else None
    for key in ("venue", "publication_year", "publication_month", "paper_type", "datasets_used", "keywords"):
        data[key] = entry.get(key)
    provenance = dict(data.get("metadata_provenance") or {})
    provenance.update({"metadata_source": "manifest", "verified_by": entry.get("verified_by")})
    data["metadata_provenance"] = provenance
    return data


def load_abstract_fixes(path: Optional[Path]) -> Dict[str, Dict[str, str]]:
    """
    data/abstract_fixes.csv: abstracts that PDF extraction gets wrong or can't find, fixed by hand
    (from the PDF or OpenAlex). {paper_id: {"abstract", "source"}}. A missing file means no fixes.
    """
    if not path or not Path(path).exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {row["paper_id"].strip(): {"abstract": row["abstract"].strip(), "source": row["source"].strip()}
                for row in csv.DictReader(f) if (row.get("paper_id") or "").strip() and (row.get("abstract") or "").strip()}


def apply_abstract_fix(data: Dict[str, Any], fix: Optional[Dict[str, str]]) -> Dict[str, Any]:
    """Use the fixed abstract (and record where it came from) instead of the extracted one."""
    if fix:
        data["abstract"] = fix["abstract"]
        provenance = dict(data.get("metadata_provenance") or {})
        provenance["abstract_source"] = fix["source"]
        data["metadata_provenance"] = provenance
    return data


def is_valid_meta_title(meta_title: str) -> bool:
    if not meta_title:
        return False
    mt = meta_title.strip()
    if len(mt.split()) < 3:
        return False
    bad_markers = [
        'microsoft word', 'untitled', 'enter short title', 'http', 'arxiv:', 
        'camera ready', 'article', 'journal', '.docx', '.pdf'
    ]
    if any(b in mt.lower() for b in bad_markers):
        return False
    return True

# What a summary field says when the paper does not report it (also used by comparisons)
NOT_FOUND = "Not found in the paper."
# Text that describes other people's work or isn't prose; never used for a paper's own fields
_NOT_OWN_WORK = {"Related Work", "References"}

KNOWN_DATASETS = [
    ("NSL-KDD", r'nsl[\s-]?kdd'), ("KDD Cup 99", r'kdd[\s-]?cup[\s-]?(?:19)?99|kdd\s?99'),
    ("CIC-IDS2017", r'cic[\s-]?ids[\s-]?2017|cicids[\s-]?2017'), ("CSE-CIC-IDS2018", r'cse[\s-]?cic[\s-]?ids[\s-]?2018|cic[\s-]?ids[\s-]?2018'),
    ("CIC-DDoS2019", r'cic[\s-]?ddos[\s-]?2019'), ("UNSW-NB15", r'unsw[\s-]?nb[\s-]?15'), ("BoT-IoT", r'bot[\s-]?iot'),
    ("ToN-IoT", r'ton[\s_-]?iot'), ("CICIoT2023", r'ciciot[\s-]?2023'), ("Edge-IIoTset", r'edge[\s-]?iiot(?:set)?'),
    ("InSDN", r'insdn'), ("WUSTL-IIoT", r'wustl[\s-]?iiot'), ("N-BaIoT", r'n[\s-]?baiot'), ("ISCX-2012", r'iscx[\s-]?(?:ids[\s-]?)?2012'),
    ("CTU-13", r'ctu[\s-]?13'), ("NF-UNSW-NB15", r'nf[\s-]?unsw[\s-]?nb15'), ("X-IIoTID", r'x[\s-]?iiotid'), ("CIC-IoT-2022", r'cic[\s-]?iot[\s-]?2022'),
]

_CUES = {
    "method": r'\b(?:we|this (?:paper|study|work|research))\s+(?:propose|present|introduce|develop|design|build|implement)|\bproposed (?:model|method|approach|framework|system|architecture|ids)\b|\b(?:model|architecture|framework) (?:consists|comprises|is composed)\b',
    "setup": r'\b(?:python|tensorflow|keras|pytorch|scikit-?learn|sklearn|matlab|google colab|jupyter|epochs?|batch[\s-]size|learning[\s-]rate|optimi[sz]er|adam|dropout|gpu|cpu|ram|nvidia|intel|train(?:ing)?[\s/-]+test(?:ing)? split|\d+\s?%\s*(?:of the data\s*)?(?:for|as)?\s*(?:training|testing|validation)|cross[\s-]validation|k-fold|hyper-?parameters?)\b',
    "results": r'\b(?:accuracy|precision|recall|f1|f-score|f1-score|detection rate|false (?:positive|alarm) rate|auc|mcc)\b[^.]{0,120}?\d+(?:\.\d+)?\s?%|\d+(?:\.\d+)?\s?%[^.]{0,60}?\b(?:accuracy|precision|recall|f1|detection rate)\b',
    "limitations": r'\b(?:limitations?|limited (?:to|by)|drawbacks?|shortcomings?|does not|did not|cannot|could not|fails? to|failed to|only (?:evaluated|tested|considered)|not (?:yet )?(?:evaluated|tested|considered|addressed|explored)|remains? (?:a )?challeng\w*|computational(?:ly)? (?:cost|expensive|overhead|complexity)|future work (?:should|could|will) address)\b',
    "future": r'\b(?:future (?:work|research|studies|directions?|scope)|in the future|we (?:plan|intend|aim|hope) to|will (?:be )?(?:explore|extend|investigate|consider)|could be extended|can be extended|further (?:research|work|investigation|studies))\b',
}


# Sentences about the paper's own work, not prior work or the field in general
_THIS_WORK = re.compile(r'\b(?:our|we|this (?:study|work|paper|research|article)|the proposed|the present (?:study|work)|the (?:developed|suggested) (?:model|system|approach))\b', re.IGNORECASE)

# Sentences describing other approaches ("traditional IDS fail to ...")
_OTHER_WORK = re.compile(r'\b(?:traditional|conventional|existing|previous|prior|earlier|other|classical|signature-based) (?:\w+ ){0,2}(?:ids|systems?|methods?|approaches|models?|techniques|works?|studies|solutions)\b|\[\d+\]|\bet al\b', re.IGNORECASE)


def _clean(text: str) -> str:
    text = clean_ligatures(text or "")
    text = re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', text)  # re-join hyphenated line breaks
    return re.sub(r'\s+', ' ', text).strip()


def _sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+(?=[A-Z(\[])', _clean(text)) if 40 <= len(s.strip()) <= 450]


# ---------------------------------------------------------------------------
# Passage text: running headers / footers, sections, passage splitting
# ---------------------------------------------------------------------------
EDGE_LINES = 4            # header / footer lines are looked for among a page's first and last lines
REPEATED_LINE_SHARE = 0.4  # a line at the edge of at least this share of pages is a running header
PAGE_NUMBER_SHARE = 0.3    # bare numbers following the page order on this share of pages are page numbers

_PAGE_NUMBER_LINE = re.compile(r'^\s*(?:page\s*)?[-–—]?\s*(\d{1,5})\s*[-–—]?\s*(?:(?:of|/)\s*\d{1,5})?\s*$', re.IGNORECASE)


def _edge_positions(lines: List[str]) -> List[int]:
    """Indexes of the first and last EDGE_LINES non-empty lines of a page."""
    filled = [i for i, l in enumerate(lines) if l.strip()]
    return sorted(set(filled[:EDGE_LINES] + filled[-EDGE_LINES:]))


def _header_key(line: str) -> str:
    """A line with digits masked, so 'Sensors 2023, 23, 5941 3 of 22' matches on every page."""
    return re.sub(r'\d', '#', re.sub(r'\s+', ' ', clean_ligatures(line).strip().lower()))


def strip_running_headers(pages: List[str], keep_first_page: bool = True) -> Tuple[List[str], List[str]]:
    """
    Remove running headers, footers and page numbers from each page's text.

    Only lines among a page's first / last EDGE_LINES lines are candidates, and only if
    - the same line (digits ignored) sits at the edge of at least REPEATED_LINE_SHARE of
      the pages (and at least 3 pages), or
    - the line is only a number (or "Page n", "n of m") that follows the page order with
      a fixed offset on at least PAGE_NUMBER_SHARE of the pages ("390, 391, 392 ...").
    The first page keeps its repeated lines (there the running title is the real title).
    Returns the cleaned pages and the removed lines.
    """
    n = len(pages)
    if n < 3:
        return list(pages), []
    split = [p.split("\n") for p in pages]

    key_pages = Counter()
    numbers = []  # (page index, line index, offset of the number from the page number)
    for p_idx, lines in enumerate(split):
        keys = set()
        for i in _edge_positions(lines):
            m = _PAGE_NUMBER_LINE.match(lines[i])
            if m:
                numbers.append((p_idx, i, int(m.group(1)) - (p_idx + 1)))
            elif re.search(r'[a-z]', _header_key(lines[i])):
                keys.add(_header_key(lines[i]))
        key_pages.update(keys)

    repeated = {k for k, c in key_pages.items() if c >= max(3, REPEATED_LINE_SHARE * n)}
    offsets = Counter(off for _, _, off in numbers)
    page_number_lines = set()
    if offsets:
        offset, count = offsets.most_common(1)[0]
        if count >= max(2, PAGE_NUMBER_SHARE * n):
            page_number_lines = {(p, i) for p, i, off in numbers if off == offset}

    cleaned, removed = [], []
    for p_idx, lines in enumerate(split):
        # on the first page a repeated line is usually the real title, so only page numbers go
        drop = {i for i in _edge_positions(lines)
                if (p_idx, i) in page_number_lines or ((p_idx > 0 or not keep_first_page) and _header_key(lines[i]) in repeated)}
        removed.extend(lines[i].strip() for i in sorted(drop))
        cleaned.append("\n".join(l for i, l in enumerate(lines) if i not in drop))
    return cleaned, removed


def label_lines(pages: Sequence[str]) -> List[List[Tuple[str, bool]]]:
    """
    For every line of every page: (section it belongs to, whether it is that section's heading).
    - Everything from the paper's last reference-list heading onward is References, so wrapped
      lines inside the reference list ("Approach", "Evaluation") can't start a section.
    - Inside a table (from its caption until a figure caption, a line of prose or a numbered
      heading) a cell such as "Method" is not a heading.
    - A heading split over two lines ("II." then "MODELING AND PROBLEM SOLVING") counts as numbered.
    """
    last_ref = None
    for p_idx, text in enumerate(pages):
        for l_idx, line in enumerate(text.split("\n")):
            if _REFERENCE_LIST_HEADING.match(line):
                last_ref = (p_idx, l_idx)

    labels: List[List[Tuple[str, bool]]] = []
    current = "General Content"
    top_style, top_num = None, 0  # the paper's last top-level heading number ("arabic", 3)
    chapter_label = None  # the label that top-level heading gave
    for p_idx, text in enumerate(pages):
        page_labels: List[Tuple[str, bool]] = []
        in_table = 0  # lines left inside a table, where a cell like "Method" is not a heading
        after_number = False  # the previous line was a bare section number ("II.")
        for l_idx, line in enumerate(text.split("\n")):
            in_refs = last_ref is not None and (p_idx, l_idx) >= last_ref
            if _TABLE_CAPTION.match(line):
                in_table = 80
            elif _FIGURE_CAPTION.match(line):
                in_table = 0
            heading = "References" if in_refs and (p_idx, l_idx) == last_ref else (None if in_refs else section_heading(line))
            if heading and in_table and not _NUMBERED_LINE.match(line.strip()) and not after_number:
                heading = None
            number = top_level_number(clean_heading_line(line))
            if not heading and not in_refs and number and not re.match(r'^\s*\S+\t', line):  # "2.\t Fitness" is a list item
                # "4. Experimental Results and Discussion": only when the number continues the paper's
                # own top-level numbering, so numbered list items ("2. Create a Sequential Model") don't count
                style, n = number
                continues = (n <= 3) if top_style is None else (style == top_style and top_num < n <= top_num + 2)
                if continues:
                    heading = top_level_heading(re.sub(r'\s+', ' ', clean_ligatures(clean_heading_line(line))).strip())
            if heading and number and (top_style is None or number[0] == top_style):
                top_style, top_num = number
                chapter_label = heading
            elif not heading and not in_refs and top_style == "arabic" and current != chapter_label:
                # "4.2 Data Splitting" after "4.1 Data Preprocessing" (Dataset) inside "4. Methodology":
                # an unrecognised sub-heading returns to its own chapter's label
                heading = sub_heading_label(clean_heading_line(line), top_num, chapter_label)
            if len(line.split()) >= 8:
                in_table = 0  # a line of prose: the table is over
            in_table = max(in_table - 1, 0) if not heading else 0
            after_number = bool(re.match(r'^\s*(?:[IVX]+|\d+)\.?\s*$', line))
            if heading:
                current = heading
            page_labels.append((current, bool(heading)))
        labels.append(page_labels)
    return labels


def split_into_sections(pages: List[str], keep_headings: bool = False) -> List[Dict[str, Any]]:
    """
    Page-by-page section segments: [{"section_name", "page_number", "text"}], labelled by
    label_lines. The section carries over page breaks. With keep_headings the heading line
    stays at the start of its section's text (so no text is dropped from passages).
    """
    sections: List[Dict[str, Any]] = []
    current_sec = "General Content"
    for p_idx, (p_text, page_labels) in enumerate(zip(pages, label_lines(pages))):
        page_num = p_idx + 1
        buffer: List[str] = []
        for line, (label, is_heading) in zip(p_text.split("\n"), page_labels):
            if is_heading:
                if buffer:
                    sections.append({"section_name": current_sec, "page_number": page_num, "text": "\n".join(buffer).strip()})
                buffer = [line] if keep_headings else []
                current_sec = label
            else:
                buffer.append(line)
        if buffer:
            sections.append({"section_name": current_sec, "page_number": page_num, "text": "\n".join(buffer).strip()})
    return sections


PASSAGE_TARGET_CHARS = 1000   # passages are about this long
PASSAGE_MAX_CHARS = 2000      # a "sentence" longer than this (a table, a list) is split between words
PASSAGE_OVERLAP_CHARS = 250   # the next passage repeats the previous passage's last sentence if it is this short

_ABBREVIATIONS = re.compile(r'(?:\bet al|\bfig|\bfigs|\beq|\beqs|\bref|\brefs|\bsec|\bno|\bvol|\bpp|\be\.g|\bi\.e|\bvs|\betc|\bcf|\bapprox|\bdr|\bprof|\bal|\b[A-Z])\.$', re.IGNORECASE)
_SENTENCE_END = re.compile(r'[.!?][\"\'”’)\]]*(?=\s+[\"\'“‘(\[]?[A-Z0-9])|\n\s*\n')


def _sentence_spans(text: str) -> List[Tuple[int, int]]:
    """Sentence spans that together cover the whole text (each keeps its trailing space)."""
    spans, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        end = m.end()
        if m.group(0).startswith((".", "!", "?")) and _ABBREVIATIONS.search(text[max(start, end - 12):end]):
            continue
        while end < len(text) and text[end].isspace():
            end += 1
        if end > start:
            spans.append((start, end))
            start = end
    if start < len(text):
        spans.append((start, len(text)))
    # sentences too long to be passages (tables, lists) are split between words
    result = []
    for s, e in spans:
        while e - s > PASSAGE_MAX_CHARS:
            cut = text.rfind(" ", s + PASSAGE_TARGET_CHARS // 2, s + PASSAGE_TARGET_CHARS)
            cut = cut + 1 if cut > s else s + PASSAGE_TARGET_CHARS
            result.append((s, cut))
            s = cut
        result.append((s, e))
    return result


def split_passage_spans(text: str) -> List[Tuple[int, int]]:
    """
    Split text into (start, end) spans of about PASSAGE_TARGET_CHARS at sentence ends.
    Consecutive spans overlap by the previous span's last sentence when it is short.
    The spans cover every character of the text.
    """
    sentences = _sentence_spans(text)
    spans: List[Tuple[int, int]] = []
    i = 0
    while i < len(sentences):
        j = i
        while j + 1 < len(sentences) and sentences[j + 1][1] - sentences[i][0] <= PASSAGE_TARGET_CHARS:
            j += 1
        spans.append((sentences[i][0], sentences[j][1]))
        if j + 1 >= len(sentences):
            break
        last = sentences[j]
        # overlap: start the next passage with this one's last sentence if it is short
        i = j if j > i and last[1] - last[0] <= PASSAGE_OVERLAP_CHARS else j + 1
    return spans


def build_passages(pages: List[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Cleaned, split passages for a paper's pages, and the header/footer lines removed.
    A section's text runs on over page breaks, so a sentence crossing a page is never cut;
    each passage gets the section and the page it starts on.
    """
    cleaned, removed = strip_running_headers(pages)
    merged: List[Dict[str, Any]] = []  # {"section_name", "text", "page_starts": [(offset, page)]}
    for seg in split_into_sections(cleaned, keep_headings=True):
        if not seg["text"]:
            continue
        last = merged[-1] if merged else None
        if last and last["section_name"] == seg["section_name"]:
            last["text"] += "\n"
            last["page_starts"].append((len(last["text"]), seg["page_number"]))
            last["text"] += seg["text"]
        else:
            merged.append({"section_name": seg["section_name"], "text": seg["text"],
                           "page_starts": [(0, seg["page_number"])]})

    passages = []
    for sec in merged:
        text = sec["text"]
        for s, e in split_passage_spans(text):
            piece = text[s:e].strip()
            if not piece:
                continue
            first_char = s + (len(text[s:e]) - len(text[s:e].lstrip()))
            page = next(pg for off, pg in reversed(sec["page_starts"]) if off <= first_char)
            passages.append({"section_name": sec["section_name"], "page_number": page, "text": piece})
    return passages, removed


# ---------------------------------------------------------------------------
# Corpus versions
# ---------------------------------------------------------------------------
# The abstract heading, also when printed with spaced letters ("a b s t r a c t", "A B S T R A C T")
# at the start of a line, so the word inside a sentence ("an abstract representation") never counts
_ABSTRACT_HEADING = re.compile(r'(?im)^[ \t]*(?:abstract|a\s+b\s+s\s+t\s+r\s+a\s+c\s+t)\b[\s:.—–-]*')
# Lines that end the abstract
_ABSTRACT_END = re.compile(r'(?i)^\s*(?:key\s?words?\b|index\s+terms\b|©|\(c\)\s*\d{4}|copyright\b|ccs\s+concepts\b|'
                           r'additional\s+key\s+words\b|msc\b|https?://doi|publication\s+issue\b|'
                           r'(?:\d+\.?\s*|[ivx]+\.?\s*)?introduction\b)')
# Front-matter lines that can sit between the heading and the abstract text (journal side columns)
_ABSTRACT_FRONT_MATTER = re.compile(r'(?i)^\s*(?:article\s+history|history|received|revised|accepted|published|available\s+online|'
                                    r'rrevised|key\s?words?)\b')


def extract_abstract(text: str) -> str:
    """
    The abstract from a paper's first pages: the text after the "Abstract" heading up to
    Keywords / Index Terms / the copyright line / Introduction. Article-history and keyword
    blocks that some journals print between the heading and the text are skipped.
    Returns "" when the pages have no abstract heading.
    """
    m = _ABSTRACT_HEADING.search(text)
    if not m:
        return ""
    lines = text[m.end():].split("\n")
    body: List[str] = []
    in_front_matter = False
    for line in lines:
        stripped = line.strip()
        if not body:
            # before the first line of prose: skip blanks, history lines and a keyword list
            if not stripped:
                continue
            if _ABSTRACT_FRONT_MATTER.match(stripped):
                in_front_matter = True
                continue
            if in_front_matter and len(stripped.split()) < 8:
                continue
        elif _ABSTRACT_END.match(stripped):
            break
        if stripped:
            body.append(stripped)
    abstract = " ".join(body)
    abstract = re.sub(r'(\w)- (\w)', r'\1\2', abstract)  # words hyphenated across lines
    return re.sub(r'\s+', ' ', abstract).strip()[:3000]


def current_corpus_version(db: Session) -> Optional[CorpusVersion]:
    return db.query(CorpusVersion).order_by(CorpusVersion.version_id.desc()).first()


def record_corpus_version(db: Session, manifest_path: Path, force: bool = False) -> CorpusVersion:
    """
    Record a new corpus version if the collection changed since the last one (paper or
    passage count, or the manifest), or if force is set. Returns the current version.
    """
    manifest_sha = file_sha256(manifest_path) if Path(manifest_path).exists() else None
    papers = db.query(Paper).count()
    passages = db.query(PaperSectionChunk).count()
    last = current_corpus_version(db)
    if not force and last and (last.paper_count, last.passage_count, last.manifest_sha256) == (papers, passages, manifest_sha):
        return last
    version = CorpusVersion(paper_count=papers, passage_count=passages, manifest_sha256=manifest_sha)
    db.add(version)
    db.commit()
    return version


class PaperIngestionService:
    def __init__(self, data_dir: Optional[Path] = None, manifest_path: Optional[Path] = None):
        self.data_dir = Path(data_dir or settings.DATA_INPUT_DIR)
        # data/manifest.csv sits next to data/input
        self.manifest_path = Path(manifest_path) if manifest_path else self.data_dir.parent / "manifest.csv"
        # hand-fixed abstracts live next to the manifest and are keyed by the manifest's paper_id
        self.abstract_fixes_path = self.manifest_path.parent / "abstract_fixes.csv"

    def _manifest_index(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        entries = load_manifest(self.manifest_path)
        return {
            "by_file": {e["file_name"]: e for e in entries},
            "by_hash": {e["sha256"]: e for e in entries if e["sha256"]},
        }

    @staticmethod
    def _manifest_entry(index: Dict[str, Dict[str, Dict[str, Any]]], file_name: str, sha: str,
                        results: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """The manifest row for this exact file: matched by name, or by hash if the file was renamed."""
        entry = index["by_file"].get(file_name)
        if entry and entry["sha256"] and entry["sha256"] != sha:
            results["manifest_mismatches"].append({"file": file_name, "reason": "file content differs from the manifest's sha256; manifest row not used"})
            entry = None
        return entry or index["by_hash"].get(sha)

    def extract_paper(self, file_path: Path) -> Dict[str, Any]:
        """Extract metadata, sections, and structured claims from a single PDF using PyMuPDF or PyPDF."""
        filename = file_path.name
        blocks = []
        meta = {}
        
        if pymupdf:
            doc = pymupdf.open(file_path.as_posix())
            total_pages = len(doc)
            if total_pages == 0:
                raise ValueError(f"PDF {filename} is empty or unreadable.")
            first_page = doc[0]
            meta = doc.metadata or {}
            first_page_text = first_page.get_text()
            blocks = first_page.get_text("dict").get("blocks", [])
            second_page_text = doc[1].get_text() if total_pages > 1 else ""
        elif pypdf:
            reader = pypdf.PdfReader(file_path.as_posix())
            total_pages = len(reader.pages)
            if total_pages == 0:
                raise ValueError(f"PDF {filename} is empty or unreadable.")
            meta_raw = reader.metadata or {}
            meta = {str(k).lstrip("/").lower(): str(v) for k, v in meta_raw.items()}
            first_page_text = reader.pages[0].extract_text() or ""
            second_page_text = reader.pages[1].extract_text() if total_pages > 1 else ""
        else:
            raise RuntimeError("No PDF library available (neither pymupdf nor pypdf could be loaded).")

        # 1. Title extraction from fonts, metadata or text (data/manifest.csv overrides it)
        title = ""

        # Check fonts on page 0 if blocks available
        if not title and blocks:
            spans = []
            for b in blocks:
                if b.get("type") == 0:  # text block
                    for line in b.get("lines", []):
                        for s in line.get("spans", []):
                            txt = s.get("text", "").strip()
                            if txt and len(txt) > 2:
                                spans.append((s.get("size", 0), txt))
            
            if spans:
                max_size = max(s[0] for s in spans)
                title_candidates = [s[1] for s in spans if s[0] >= max_size - 1.5]
                cand = " ".join(title_candidates).strip()
                if len(cand.split()) >= 3 and not is_header_noise(cand):
                    title = clean_extracted_title(cand, filename)

        # Check metadata title if clean and valid
        meta_title = clean_ligatures(str(meta.get("title", "")).strip())
        if not title and is_valid_meta_title(meta_title):
            title = clean_extracted_title(meta_title, filename)

        # Extract from page text if still no title
        if not title:
            # Check if page 0 is an institutional cover page
            page_text = first_page_text
            if 'general rights' in page_text.lower() and second_page_text:
                page_text = second_page_text
                
            page_text = clean_ligatures(page_text)
            lines = [clean_ligatures(l.strip()) for l in page_text.splitlines() if l.strip()]
            
            title_lines = []
            started = False
            for l in lines:
                if not started:
                    if is_header_noise(l) or is_author_or_body(l):
                        continue
                    started = True
                    title_lines.append(l)
                else:
                    if is_author_or_body(l) or is_header_noise(l):
                        break
                    title_lines.append(l)
                    if len(title_lines) >= 4:
                        break
                        
            if title_lines:
                cand_text = " ".join(title_lines)
                cand_clean = clean_extracted_title(cand_text, filename)
                if len(cand_clean.split()) >= 3:
                    title = cand_clean

        if not title:
            title = clean_title_from_filename(filename)

        title = clean_extracted_title(title, filename)

        # 2. Year Extraction
        two_pages_text = first_page_text
        if second_page_text:
            two_pages_text += "\n" + second_page_text


        year = find_publication_year(two_pages_text)
        if not year:
            fn_year = re.search(r'\b(201[6-9]|202[0-6])\b', filename)
            if fn_year:
                year = int(fn_year.group(1))

        # 3. DOI Extraction
        doi_match = re.search(r'10\.\d{4,9}/[-._;()/:A-Za-z0-9]+', two_pages_text)
        doi = doi_match.group(0).rstrip(".,)") if doi_match else None

        # 4. Authors Extraction
        # Look at blocks between title and abstract on page 0
        authors = None
        author_lines = []
        for b in blocks:
            if b.get("type") == 0:
                txt = " ".join([s.get("text", "") for l in b.get("lines", []) for s in l.get("spans", [])]).strip()
                if txt and not any(w in txt.lower() for w in ["abstract", "issn", "volume", "journal", "doi", "received", "http"]):
                    if any(flag in txt.lower() for flag in ["university", "department", "faculty", "institute", "school"]):
                        continue
                    if len(txt.split()) in range(2, 8):
                        author_lines.append(txt)
        if author_lines:
            authors = ", ".join(author_lines[:2])

        # 5. Extract Full Text & Sections with Page Tracking
        full_sections: List[Dict[str, Any]] = []
        full_text = ""
        
        # Extract page by page; the section carries over page breaks
        page_texts = []
        for p_idx in range(total_pages):
            if pymupdf:
                p_text = doc[p_idx].get_text()
            else:
                p_text = reader.pages[p_idx].extract_text() or ""
            page_texts.append(p_text)
            full_text += f"\n--- Page {p_idx + 1} ---\n" + p_text
        # sections for the structured analysis (unchanged); passages come from the cleaned pages
        full_sections = split_into_sections(page_texts)
        passages, removed_lines = build_passages(page_texts)

        # 6. Extract Abstract text cleanly
        abstract = extract_abstract(two_pages_text)
        if not abstract and any(s["section_name"] == "Abstract" for s in full_sections):
            abs_chunks = [s["text"] for s in full_sections if s["section_name"] == "Abstract"]
            abstract = " ".join(abs_chunks)[:3000]

        # 7-8. The structured summary is built in save_summary, once the manifest's
        # paper type and datasets are known
        return {
            "title": title,
            "normalized_title": normalize_text(title),
            "authors": authors,
            "publication_year": year,
            "publication_month": None,
            "venue": None,
            "paper_type": None,
            "datasets_used": None,
            "keywords": None,
            "abstract": abstract,
            "doi": doi,
            "publisher_source_url": f"https://doi.org/{doi}" if doi else None,
            "local_file_path": str(file_path),
            "file_name": filename,
            "full_text_available": True,
            "access_status": "verified_local_pdf",
            "methodology_summary": None,
            "metadata_provenance": {
                "pages": total_pages,
                "sections_extracted": len(full_sections),
                "header_lines_removed": len(removed_lines),
                "extractor": "pymupdf_v2"
            },
            "sections": full_sections,
            "passages": passages,
            "pages": page_texts,
        }

    def _save_text(self, db: Session, paper_id: str, data: Dict[str, Any]) -> None:
        """Replace a paper's text passages and structured analysis with freshly extracted ones."""
        db.query(PaperSectionChunk).filter(PaperSectionChunk.paper_id == paper_id).delete()
        for c_idx, passage in enumerate(data["passages"]):
            txt = passage["text"]
            db.add(PaperSectionChunk(
                chunk_id=f"{paper_id}_chk_{c_idx+1:04d}",
                paper_id=paper_id,
                section_name=passage["section_name"],
                page_number=passage["page_number"],
                chunk_text=txt,
                token_count=len(txt.split()),
                extraction_status="success"
            ))

        self.save_summary(db, paper_id, data["pages"])

    def save_summary(self, db: Session, paper_id: str, pages: List[str]) -> None:
        """
        (Re)build a paper's structured summary from its page texts, using the paper's
        abstract, type and manifest datasets. Passages are not touched.
        """
        from backend.app.services.summary_fields import SUMMARY_VERSION, build_summary, methodology_summary

        paper = db.query(Paper).filter(Paper.paper_id == paper_id).one()
        fields = build_summary(pages, paper.abstract or "", paper.paper_type, paper.datasets_used or [], paper.title or "")
        paper.methodology_summary = methodology_summary(fields)

        evidence = []
        for key, value in fields.items():
            if value["refs"] and value["text"]:
                first = value["text"].split(". ")[0]
                evidence.append({"section_name": value["refs"][0]["section"], "page_number": value["refs"][0]["page"],
                                 "quote": first[:200], "field": key})

        db.query(PaperAnalysis).filter(PaperAnalysis.paper_id == paper_id).delete()
        db.add(PaperAnalysis(
            analysis_id=f"ana_{paper_id}",
            paper_id=paper_id,
            model_version=SUMMARY_VERSION,
            research_problem=fields["research_problem"]["text"],
            contribution=fields["contribution"]["text"],
            methodology=fields["methodology"]["text"],
            dataset=fields["datasets"]["text"],
            experimental_setup=fields["experimental_setup"]["text"],
            findings_results=fields["results"]["text"],
            limitations=fields["limitations"]["text"],
            future_scope=fields["future_work"]["text"],
            field_sources={k: {"refs": v["refs"], "needs_review": v["needs_review"], "review_reason": v["review_reason"]}
                           for k, v in fields.items()},
            citations_evidence=evidence,
        ))

    def rebuild_summaries(self, db: Session) -> Dict[str, Any]:
        """Re-create every paper's summary from its PDF. Metadata, paper_ids and passages stay as they are."""
        results = {"updated": 0, "failed": 0, "failures": []}
        for paper in db.query(Paper).order_by(Paper.paper_id).all():
            try:
                path = Path(paper.local_file_path)
                if not path.exists():
                    path = self.data_dir / paper.file_name
                with pymupdf.open(path.as_posix()) as doc:
                    pages = [page.get_text() for page in doc]
                self.save_summary(db, paper.paper_id, pages)
                db.commit()
                results["updated"] += 1
            except Exception as e:
                db.rollback()
                logger.error(f"Error rebuilding summary for {paper.file_name}: {str(e)}")
                results["failed"] += 1
                results["failures"].append({"file": paper.file_name, "error": str(e)})
        return results

    @staticmethod
    def passage_labels(pages: List[str], passage_texts: List[str]) -> List[Optional[str]]:
        """
        The section label of each stored passage (in reading order) under the current heading
        rules, without re-splitting: each passage is found in the paper's cleaned text
        (ignoring whitespace) and gets the label most of its characters carry.
        None for a passage that can't be found.
        """
        cleaned, _ = strip_running_headers(pages)
        chars: List[str] = []
        char_labels: List[str] = []
        for p_text, page_labels in zip(cleaned, label_lines(cleaned)):
            for line, (label, _) in zip(p_text.split("\n"), page_labels):
                for ch in line:
                    if not ch.isspace():
                        chars.append(ch)
                        char_labels.append(label)
        flat = "".join(chars)
        out: List[Optional[str]] = []
        cursor = 0
        for text in passage_texts:
            key = re.sub(r"\s+", "", text)
            at = flat.find(key, cursor) if key else -1
            if at < 0 and key:
                at = flat.find(key)  # out of order (should not happen)
            if at < 0:
                out.append(None)
                continue
            counts = Counter(char_labels[at:at + len(key)])
            out.append(counts.most_common(1)[0][0])
            cursor = at  # passages overlap by a sentence, so the next one starts at or after this one
        return out

    def relabel_passages(self, db: Session, dry_run: bool = False) -> Dict[str, Any]:
        """
        Re-label every stored passage with the current section rules. Only section_name
        changes: passage text, ids, pages and count stay as they are.
        """
        results = {"papers": 0, "passages": 0, "changed": 0, "not_found": [], "transitions": Counter()}
        for paper in db.query(Paper).order_by(Paper.paper_id).all():
            path = Path(paper.local_file_path)
            if not path.exists():
                path = self.data_dir / paper.file_name
            with pymupdf.open(path.as_posix()) as doc:
                pages = [page.get_text() for page in doc]
            chunks = (db.query(PaperSectionChunk).filter(PaperSectionChunk.paper_id == paper.paper_id)
                      .order_by(PaperSectionChunk.chunk_id).all())
            labels = self.passage_labels(pages, [c.chunk_text for c in chunks])
            results["papers"] += 1
            for chunk, label in zip(chunks, labels):
                results["passages"] += 1
                if label is None:
                    results["not_found"].append(chunk.chunk_id)
                    continue
                if label != chunk.section_name:
                    results["changed"] += 1
                    results["transitions"][(chunk.section_name, label)] += 1
                    if not dry_run:
                        chunk.section_name = label
        if not dry_run:
            db.commit()
        return results

    def reextract_text(self, db: Session) -> Dict[str, Any]:
        """
        Re-run section detection and summary extraction for every ingested paper.
        Keeps curated metadata (title, year, DOI, authors, abstract) untouched.
        """
        results = {"updated": 0, "failed": 0, "failures": []}
        for paper in db.query(Paper).order_by(Paper.paper_id).all():
            try:
                data = self.extract_paper(Path(paper.local_file_path))
                self._save_text(db, paper.paper_id, data)
                db.commit()
                results["updated"] += 1
            except Exception as e:
                db.rollback()
                logger.error(f"Error re-extracting {paper.file_name}: {str(e)}")
                results["failed"] += 1
                results["failures"].append({"file": paper.file_name, "error": str(e)})
        results["corpus_version"] = record_corpus_version(db, self.manifest_path).version_id
        return results

    _METADATA_FIELDS = ("title", "normalized_title", "authors", "publication_year", "publication_month", "venue",
                        "paper_type", "datasets_used", "keywords", "doi", "publisher_source_url")

    def ingest_dataset(self, db: Session, limit: Optional[int] = None, reprocess_existing: bool = False) -> Dict[str, Any]:
        """
        Ingest PDFs from data/input into the database.

        - New files get the next unused paper id; already-ingested files are skipped
          unless reprocess_existing is set.
        - Files listed in data/manifest.csv take their metadata from the manifest
          (it wins over PDF extraction).
        - A file whose sha256 or DOI is already in the collection is refused as a duplicate.
        - A paper whose publication year is outside 2016-2026 is refused and reported.
        - Every paper gets its file_hash saved (also back-filled for skipped papers).
        """
        if not self.data_dir.exists():
            return {"status": "error", "message": f"Data directory {self.data_dir} does not exist."}

        files = sorted(self.data_dir.glob("*.pdf"))
        if limit:
            files = files[:limit]

        results = {
            "total_found": len(files),
            "ingested": 0,
            "updated": 0,
            "skipped": 0,
            "failed": 0,
            "failures": [],
            "new_papers": [],
            "duplicates": [],
            "rejected_years": [],
            "missing_years": [],
            "manifest_mismatches": [],
            "from_manifest": 0,
        }
        manifest = self._manifest_index()
        abstract_fixes = load_abstract_fixes(self.abstract_fixes_path)

        # Ids only ever increase, so a new paper can never take over another paper's id
        existing_ids = [int(m.group(1)) for (pid,) in db.query(Paper.paper_id).all() if (m := re.match(r"paper_(\d+)$", pid))]
        next_number = max(existing_ids, default=0) + 1

        for file_path in files:
            try:
                sha = file_sha256(file_path)
                existing = db.query(Paper).filter(Paper.file_name == file_path.name).first()
                if existing and not reprocess_existing:
                    if not existing.file_hash:
                        existing.file_hash = sha
                        db.commit()
                    results["skipped"] += 1
                    continue

                others = db.query(Paper)
                if existing:
                    others = others.filter(Paper.paper_id != existing.paper_id)
                same_file = others.filter(Paper.file_hash == sha).first()
                if same_file:
                    results["duplicates"].append({"file": file_path.name, "duplicate_of": same_file.paper_id, "by": "sha256"})
                    continue

                data = self.extract_paper(file_path)
                entry = self._manifest_entry(manifest, file_path.name, sha, results)
                if entry:
                    apply_manifest(data, entry)
                    apply_abstract_fix(data, abstract_fixes.get(entry.get("paper_id") or ""))
                    results["from_manifest"] += 1

                doi = normalize_doi(data["doi"])
                if doi:
                    same_doi = next((p for p in others.filter(Paper.doi.isnot(None)).all() if normalize_doi(p.doi) == doi), None)
                    if same_doi:
                        results["duplicates"].append({"file": file_path.name, "duplicate_of": same_doi.paper_id, "by": "doi", "doi": data["doi"]})
                        continue

                year = data["publication_year"]
                if year is None:
                    results["missing_years"].append({"file": file_path.name})
                elif not year_in_range(year):
                    results["rejected_years"].append({
                        "file": file_path.name, "year": year,
                        "reason": f"publication year {year} is outside {MIN_PUBLICATION_YEAR}-{MAX_PUBLICATION_YEAR}; not saved",
                    })
                    continue

                if existing:
                    paper_id = existing.paper_id
                    for key in self._METADATA_FIELDS:
                        setattr(existing, key, data[key])
                    existing.abstract = data["abstract"]
                    existing.methodology_summary = data["methodology_summary"]
                    existing.metadata_provenance = data["metadata_provenance"]
                    existing.file_hash = sha
                    results["updated"] += 1
                else:
                    paper_id = f"paper_{next_number:03d}"
                    next_number += 1
                    db.add(Paper(
                        paper_id=paper_id,
                        **{key: data[key] for key in self._METADATA_FIELDS},
                        abstract=data["abstract"],
                        local_file_path=data["local_file_path"],
                        file_name=data["file_name"],
                        full_text_available=True,
                        access_status=data["access_status"],
                        methodology_summary=data["methodology_summary"],
                        metadata_provenance=data["metadata_provenance"],
                        file_hash=sha,
                    ))
                    results["ingested"] += 1
                    results["new_papers"].append({"paper_id": paper_id, "file": file_path.name})

                db.flush()

                self._save_text(db, paper_id, data)
                db.commit()

            except Exception as e:
                db.rollback()
                logger.error(f"Error ingesting {file_path.name}: {str(e)}")
                results["failed"] += 1
                results["failures"].append({"file": file_path.name, "error": str(e)})

        # a new version whenever papers were added (or the collection otherwise changed)
        results["corpus_version"] = record_corpus_version(db, self.manifest_path, force=results["ingested"] > 0).version_id
        return results

    def apply_manifest_to_existing(self, db: Session) -> Dict[str, Any]:
        """
        Copy data/manifest.csv values onto papers already in the database (matched by
        file name, keeping their paper_ids) and save every paper's file_hash.
        Passages and summaries are left alone. Returns each changed value (old -> new).
        """
        manifest = self._manifest_index()
        abstract_fixes = load_abstract_fixes(self.abstract_fixes_path)
        results = {"updated": 0, "unchanged": 0, "not_in_manifest": [], "manifest_mismatches": [],
                   "rejected_years": [], "duplicates": [], "changes": []}
        seen_hash: Dict[str, str] = {}
        seen_doi: Dict[str, str] = {}
        for paper in db.query(Paper).order_by(Paper.paper_id).all():
            path = Path(paper.local_file_path)
            if not path.exists():
                path = self.data_dir / paper.file_name
            sha = file_sha256(path) if path.exists() else None
            if sha and sha in seen_hash:
                results["duplicates"].append({"paper_id": paper.paper_id, "duplicate_of": seen_hash[sha], "by": "sha256"})
            if sha:
                seen_hash.setdefault(sha, paper.paper_id)

            changed = False
            if sha and paper.file_hash != sha:
                results["changes"].append({"paper_id": paper.paper_id, "field": "file_hash", "old": paper.file_hash, "new": sha})
                paper.file_hash = sha
                changed = True

            entry = self._manifest_entry(manifest, paper.file_name, sha, results) if sha else None
            if not entry:
                results["not_in_manifest"].append(paper.file_name)
            elif not year_in_range(entry["publication_year"]):
                results["rejected_years"].append({"paper_id": paper.paper_id, "year": entry["publication_year"]})
            else:
                data = apply_manifest({"metadata_provenance": paper.metadata_provenance, "abstract": paper.abstract}, entry)
                apply_abstract_fix(data, abstract_fixes.get(entry.get("paper_id") or ""))
                for key in self._METADATA_FIELDS + ("abstract", "metadata_provenance"):
                    old, new = getattr(paper, key), data.get(key)
                    if old != new:
                        if key not in ("normalized_title", "publisher_source_url", "metadata_provenance"):
                            results["changes"].append({"paper_id": paper.paper_id, "field": key, "old": old, "new": new})
                        setattr(paper, key, new)
                        changed = True

            doi = normalize_doi(paper.doi)
            if doi and doi in seen_doi:
                results["duplicates"].append({"paper_id": paper.paper_id, "duplicate_of": seen_doi[doi], "by": "doi"})
            if doi:
                seen_doi.setdefault(doi, paper.paper_id)
            results["updated" if changed else "unchanged"] += 1
        db.commit()
        return results
