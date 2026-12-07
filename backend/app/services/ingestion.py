import os
import re
import uuid
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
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

_HEADING_NUMBER = r'(?:(?:\d+(?:\.\d+)*|[IVX]+|[A-H])[.):]?\s+)?'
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

# Curated ground-truth titles for PDFs with non-standard layout (e.g. cover pages, multi-column banners, stamps)
VERIFIED_TITLES = {
    '05_DD_An+Anomaly-Based+Deep+Learning+Model+for+Detecting+Known+and+Zero-Day+Attacks+in+Network+Traffic-1.pdf': "An Anomaly-Based Deep Learning Model for Detecting Known and Zero-Day Attacks in Network Traffic",
    '1-s2.0-S016740482300161X-main.pdf': "Towards DDoS attack detection using deep learning approach",
    '2014-Elsevier-hybrid intusion detection methid.pdf': "A novel hybrid intrusion detection method integrating anomaly detection with misuse detection",
    '20250724-50160-93w9ar.pdf': "Encrypted Network Traffic Classification Using Intelligent Techniques",
    '2509.07208v1.pdf': "A Hybrid CNN-LSTM Deep Learning Model for Intrusion Detection in Smart Grid",
    '40-50FormattedHybridCNNLSTMDeepLearningModel_Modified_2.0.edited.pdf': "Hybrid CNN-LSTM Deep Learning Model for Security Risk Detection in Industrial Internet of Things (IIoT) Networks",
    '4348-10915.pdf': "MLIDS22- IDS Design by Applying Hybrid CNN-LSTM Model on Mixed-Datasets",
    '5Vol103No1.pdf': "Hybrid Deep Learning Framework for Intrusion Detection: Integrating CNN, LSTM, and Attention Mechanisms to Enhance Cybersecurity",
    'A Hybrid CNN-LSTM Intrusion Detection.pdf': "A Hybrid CNN-LSTM Intrusion Detection Framework for Cybersecurity in Smart Renewable Energy Grids",
    'A-Hybrid-Random-Forest-and-LSTM-Based-Intrusion-Detection-System-Using-CICIDS2017-Network-Traffic-Data.pdf': "A Hybrid Random Forest and LSTM-Based Intrusion Detection System Using CICIDS2017 Network Traffic Data",
    'ACNN-BasedNetworkProfilingSystemforIntrusionDetectionAddressingEvolvingCyberThreats.pdf': "A CNN-Based Network Profiling System for Intrusion Detection: Addressing Evolving Cyber Threats",
    'AhmedIssa_Albayrak_131.pdf': "DDoS Attack Intrusion Detection System Based on Hybridization of CNN and LSTM",
    'AHybridCNN-LSTMModelWithAttentionMechanismforImprovedIntrusionDetectioninWirelessIoTSensorNetworks.pdf': "A Hybrid CNN-LSTM Model With Attention Mechanism for Improved Intrusion Detection in Wireless IoT Sensor Networks",
    'An Improved CNN-LSTM Based Intrusion Detection System for IoT Networks.pdf': "An Improved CNN-LSTM Based Intrusion Detection System for IoT Networks",
    'An improved CNN-LSTM Based Intrusion Detection system for IoT.pdf': "An Improved CNN-LSTM Based Intrusion Detection System for IoT Networks",
    'Anamoly based intrusion detection.pdf': "Anomaly-Based Intrusion Detection Model Using Deep Learning for IoT Networks",
    'Anamoly based intrusion detection2.pdf': "An anomaly-based intrusion detection system using recursive feature elimination technique for improved attack detection",
    'Anomaly-Based_Intrusion_Detection_From_Network_Flow_Features_Using_Variational_Autoencoder.pdf': "Anomaly-Based Intrusion Detection From Network Flow Features Using Variational Autoencoder",
    'An_Enhanced_Intrusion_Detection_System_Using_Atten.pdf': "An Enhanced Intrusion Detection System Using Attention-Based Stacked Sparse Autoencoder Feature Extraction",
    'Article_068_DeepLearningforNetworkIntrusionDetection.pdf': "Deep Learning for Network Intrusion Detection",
    'Autoencoder + CNN +CSTM.pdf': "Autoencoder-based Unsupervised Intrusion Detection using Multi-Scale Convolutional Recurrent Networks",
    'Autoencoder based anomaly detection for netwrok intrusion detection 3.pdf': "Anomaly Based Network Intrusion Detection Using Autoencoders",
    'Autoencoder based anomaly detection for netwrok intrusion detection.pdf': "Unsupervised Network Anomaly Detection with Autoencoders and Traffic Images",
    'A_Deep_Learning_Approach_to_Network_Intrusion_Detection_FINAL.pdf': "A Deep Learning Approach to Network Intrusion Detection",
    'A_REVIEW_STUDY_ON_THE_DEVELOPMENT_OF_LSTM-BASED_IN.pdf': "A Review Study on the Development of LSTM-Based Intrusion Detection System in Cloud Computing Environments",
    'CNN  based intrusion detection.pdf': "Lightweight CNN-Based DDoS Detection for Resource-Constrained Edge Networks",
    'CNN Based IDS Network Traffic.pdf': "Development of a CNN-Based IDS Model for Network Traffic Classification",
    'Deep Convolutional networks for large-scale image recognition.pdf': "Very Deep Convolutional Networks for Large-Scale Image Recognition",
    'Deep Learning Algorithms Used in Intrusion Detection Systems - A Review.pdf': "Deep Learning Algorithms Used in Intrusion Detection Systems - A Review",
    'Deep learning anomaly detection and log analysis for computer networks.pdf': "Deep Learning-based Anomaly Detection and Log Analysis for Computer Networks",
    'deep learning based anomaly detection.pdf': "Deep Learning-Based Anomaly and Intrusion Detection Using the CSE-CIC-IDS2018 Dataset",
    'Deep learning based intrusion detection system 4.pdf': "Deep Learning-Based Intrusion Detection in Computer Systems and Networks: Advances, Hybrids, and Challenges 2022-2026",
    'Deep learning based intrusion detection system.pdf': "Deep Learning Based Network Intrusion Detection",
    'Deep learning based intrusion detection system3.pdf': "A Deep learning based Network Intrusion Detection System",
    'Deep Learning-Based Fog-Cloud Approach Intrusion Detection System.pdf': "Deep Learning-Based Fog-Cloud Approach Intrusion Detection System in IoMT",
    'Deep Learning-based Intrusion Detection Systems- A Survey.pdf': "Deep Learning-based Intrusion Detection Systems: A Survey",
    'Deep Neural Network-Based IDS.pdf': "Early Detection of Network Attacks Using Deep Learning",
    'Deep_Learning-Based_Network_Intrusion_Detection_Sy.pdf': "Deep Learning-Based Network Intrusion Detection Systems",
    'Enhancing IoT Security with CNN and LSTM-Based Intrusion Detection Systems.pdf': "Enhancing IoT Security with CNN and LSTM-Based Intrusion Detection Systems",
    'ETASR_11173.pdf': "Deep Learning-Based Anomaly and Intrusion Detection Using the CSE-CIC-IDS2018 Dataset",
    'ETASR_11499.pdf': "A Deep Learning-Based Intrusion Detection System using Refined LSTM for DoS Attack Detection",
    'ETASR_13566.pdf': "Federated Intrusion Detection Using TabTransformer-TCN-BiGRU-Attention: A High-Accuracy Hybrid Deep Learning Approach",
    'ETASR_9417.pdf': "Improving Intrusion Detection Systems by Using Deep Learning Methods on Time Series Data",
    'frai-8-1625891 (1).pdf': "A deep learning/machine learning approach for anomaly based network intrusion detection",
    'frai-8-1625891.pdf': "A deep learning/machine learning approach for anomaly based network intrusion detection",
    'hkkr_09142203.pdf': "Hybrid Deep Learning: An Efficient Reconnaissance and Surveillance Detection Mechanism in SDN",
    'IJECE-V12I7P114.pdf': "Hybrid Ensemble Deep Neural Network for Intrusion Detection (HEDNN-ID)",
    'IJSRSET2513900.pdf': "Deep Learning-Based Cyber Attack Detection Using Hybrid CNN-RNN Architectures",
    'IJSRST25125248.pdf': "Deep Learning-Based Classification of IoT DDoS Attacks Using CNN-LSTM",
    'InfocomJournal_2024_1_1.pdf': "Deep Learning based DDoS Attack Detection in Internet of Things: An Optimized CNN-BiLSTM Architecture with Transfer Learning and Regularization Techniques",
    'Innovative_Defense_Deep_Learning-Powered_Intrusion_Detection_for_IoT_Networks.pdf': "Innovative Defense: Deep Learning-Powered Intrusion Detection for IoT Networks",
    'Intrusion Detection in Internet of Things using Convolutional Neural Networks.pdf': "Intrusion Detection in Internet of Things using Convolutional Neural Networks",
    'irjmets80500198349.pdf': "AI-Based Intrusion Detection Using Hybrid Deep Learning Models",
    'isi_30.05_10.pdf': "Phishing URL Detection Using Deep Learning: A Resilient Approach to Mitigating Emerging Cybersecurity Threats",
    'JAAFR2605861.pdf': "A Review of Deep Learning-Based Threat Detection Using NLP for Cybersecurity",
    'JAIT-V15N2-219.pdf': "Hybrid Deep Learning Network Intrusion Detection System Based on Convolutional Neural Network and Bidirectional Long Short-Term Memory",
    'Large Language Models for Network Intrusion Detection Systems.pdf': "Large Language Models for Network Intrusion Detection Systems: Foundations, Implementations, and Future Directions",
    'Lightweight CNN-Based DDoS Detection for Resource-Constrained Edge Networks.pdf': "Lightweight CNN-Based DDoS Detection for Resource-Constrained Edge Networks",
    'LSTM-Based Intrusion detection system for detecting network attacks.pdf': "A Hybrid CNN-LSTM-Based Intrusion Detection System Trained on UNSW- NB15 for Accurate Cyber Threat Detection",
    'Manuscript_IRJMS_03768_WS.pdf': "Deep Learning for Anomaly Detection in IoT Healthcare Systems",
    'Mapping the Evolution of Research Contributions .pdf': "Mapping the Evolution of Research Contributions using KnoVo",
    'network anamoly intusion detection system.pdf': "Network Anomaly Intrusion Detection Based on Deep Learning Approach",
    'network based intrusion detection system.pdf': "Network-based intrusion detection using deep learning technique",
    'Paper_11.pdf': "Web Phishing Detection System Based on Artificial Neural Networks Technology",
    's41598-025-13754-1.pdf': "DDoS classification of network traffic in software defined networking SDN using a hybrid convolutional and gated recurrent neural network",
    'TL-CNN-IDS_transfer_learning-.pdf': "TL-CNN-IDS: transfer learning-based intrusion detection system using convolutional neural network",
    'Transformer-Based Intrusion Detection.pdf': "Adaptive Intrusion Detection System using Transformer-Based Neural Networks and Continual Learning Approach with Adversarial Investigation",
    'v1_covered_a562f4ce-d94d-45ea-902d-caf3a5e8b9e4.pdf': "IDS Based on Deep Learning Algorithms: Design, Implementation, and Performance Evaluation"
}

NOT_FOUND = "Not found in the paper's text."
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


def build_analysis_fields(full_sections: List[Dict[str, Any]], abstract: str) -> Dict[str, str]:
    """
    Fill each summary field from the paper's matching section; when the paper has no such
    section, use its own sentences that carry the field's signals. Never invents text.
    """
    own = [s for s in full_sections if s["section_name"] not in _NOT_OWN_WORK and len(s["text"].strip()) > 30]

    def section(names: List[str], max_len: int) -> str:
        text = " ".join(_clean(s["text"]) for s in own if s["section_name"] in names)
        return text[:max_len].rsplit(" ", 1)[0] + "..." if len(text) > max_len else text

    def cue(kind: str, names: Optional[List[str]] = None, limit: int = 3, max_len: int = 900,
            about_this_work: bool = False, skip_other_work: bool = False) -> str:
        rx = re.compile(_CUES[kind], re.IGNORECASE)
        picked: List[str] = []
        for s in own:
            if names and s["section_name"] not in names:
                continue
            for sent in _sentences(s["text"]):
                if about_this_work and not _THIS_WORK.search(sent):
                    continue
                if skip_other_work and _OTHER_WORK.search(sent):
                    continue
                if rx.search(sent) and sent not in picked:
                    picked.append(sent)
                    if len(picked) >= limit:
                        return " ".join(picked)[:max_len]
        return " ".join(picked)[:max_len]

    def first(*options: str) -> str:
        return next((o for o in options if o and len(o) >= 40), NOT_FOUND)

    abstract_sents = _sentences(abstract)
    method_from_abstract = " ".join(x for x in abstract_sents if re.search(_CUES["method"], x, re.IGNORECASE))[:600]
    method = first(section(["Methodology"], 1200), cue("method", limit=3), method_from_abstract)

    # Datasets the paper itself uses: mentioned outside related work and references
    # (in the abstract, or mentioned at least twice), not ones named once in passing
    own_text = " ".join(_clean(s["text"]) for s in own)
    abstract_text = _clean(abstract)
    datasets = []
    for name, pat in KNOWN_DATASETS:
        rx = re.compile(rf'(?<![a-z0-9]){pat}(?![a-z0-9])', re.IGNORECASE)
        if rx.search(abstract_text) or len(rx.findall(own_text)) >= 2:
            datasets.append(name)
    dataset = ", ".join(datasets) if datasets else first(section(["Dataset"], 600))

    closing = ["Conclusion", "Future Scope", "Limitations"]
    late = closing + ["Results", "Experiments"]
    summary_sents = _sentences(section(["Methodology"], 1500)) or [x for x in abstract_sents if re.search(_CUES["method"], x, re.IGNORECASE)] or abstract_sents
    methodology_summary = " ".join(summary_sents[:2])[:400]

    return {
        "methodology_summary": methodology_summary or NOT_FOUND,
        "research_problem": first(_clean(abstract)[:800], section(["Introduction"], 800)),
        "methodology": method,
        "dataset": dataset,
        "experimental_setup": first(section(["Experiments"], 900), cue("setup", limit=4)),
        "findings_results": first(
            section(["Results"], 1200),
            cue("results", late + ["General Content", "Methodology"], limit=4, about_this_work=True),
            " ".join(x for x in abstract_sents if re.search(_CUES["results"], x, re.IGNORECASE)),
        ),
        "limitations": first(
            section(["Limitations"], 900),
            cue("limitations", closing, limit=3, skip_other_work=True),
            cue("limitations", ["Results", "Experiments"], limit=2, about_this_work=True, skip_other_work=True),
        ),
        "future_scope": first(cue("future", closing, limit=3, skip_other_work=True), section(["Future Scope"], 1000)),
    }


class PaperIngestionService:
    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = data_dir or settings.DATA_INPUT_DIR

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

        # 1. Title Extraction via Verified Mapping, Metadata, or Text Analysis
        title = ""
        
        # Check verified mapping first
        if filename in VERIFIED_TITLES:
            title = VERIFIED_TITLES[filename]
            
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


        year_match = re.search(r'(?:©|published|copyright|accepted|conference|journal|vol\.?\s*\d+)?\s*(201[2-9]|202[0-6])\b', two_pages_text, re.IGNORECASE)
        year = int(year_match.group(1)) if year_match else None
        if not year:
            fn_year = re.search(r'\b(201[2-9]|202[0-6])\b', filename)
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
        current_sec = "General Content"
        for p_idx in range(total_pages):
            page_num = p_idx + 1
            if pymupdf:
                p_text = doc[p_idx].get_text()
            else:
                p_text = reader.pages[p_idx].extract_text() or ""
            full_text += f"\n--- Page {page_num} ---\n" + p_text

            lines = p_text.split("\n")
            current_buffer = []

            for line in lines:
                matched_sec = detect_section_heading(line)
                if matched_sec:
                    if current_buffer:
                        full_sections.append({
                            "section_name": current_sec,
                            "page_number": page_num,
                            "text": "\n".join(current_buffer).strip()
                        })
                        current_buffer = []
                    current_sec = matched_sec
                else:
                    current_buffer.append(line)

            if current_buffer:
                full_sections.append({
                    "section_name": current_sec,
                    "page_number": page_num,
                    "text": "\n".join(current_buffer).strip()
                })

        # 6. Extract Abstract text cleanly
        abstract = ""
        abs_match = re.search(r'(?i)\babstract\b[:\s—–-]*([\s\S]*?)(?=(?:\b(?:1\.?\s+|I\.?\s+)?introduction\b|\bkeywords\b|\bindex terms\b))', two_pages_text)
        if abs_match:
            abstract = re.sub(r'\s+', ' ', abs_match.group(1)).strip()
            if len(abstract) > 3000:
                abstract = abstract[:3000]
        elif any(s["section_name"] == "Abstract" for s in full_sections):
            abs_chunks = [s["text"] for s in full_sections if s["section_name"] == "Abstract"]
            abstract = " ".join(abs_chunks)[:3000]

        # 7-8. Structured analysis fields, taken only from the paper's own text
        analysis_fields = build_analysis_fields(full_sections, abstract)
        methodology_summary = analysis_fields.pop("methodology_summary")
        problem = analysis_fields["research_problem"]
        method = analysis_fields["methodology"]
        dataset_str = analysis_fields["dataset"]
        setup_str = analysis_fields["experimental_setup"]
        results_str = analysis_fields["findings_results"]
        limitations_str = analysis_fields["limitations"]
        future_str = analysis_fields["future_scope"]

        # Citations / evidence references
        evidence_list = []
        for s in full_sections:
            if s["section_name"] in ["Methodology", "Results", "Limitations", "Future Scope"] and len(s["text"].strip()) > 50:
                first_sentence = s["text"].strip().split(".")[0]
                evidence_list.append({
                    "section_name": s["section_name"],
                    "page_number": s["page_number"],
                    "quote": first_sentence[:200]
                })

        return {
            "title": title,
            "normalized_title": normalize_text(title),
            "authors": authors,
            "publication_year": year,
            "abstract": abstract,
            "doi": doi,
            "publisher_source_url": f"https://doi.org/{doi}" if doi else None,
            "local_file_path": str(file_path),
            "file_name": filename,
            "full_text_available": True,
            "access_status": "verified_local_pdf",
            "methodology_summary": methodology_summary,
            "metadata_provenance": {
                "pages": total_pages,
                "sections_extracted": len(full_sections),
                "extractor": "pymupdf_v1"
            },
            "sections": full_sections,
            "analysis": {
                "research_problem": problem,
                "methodology": method,
                "dataset": dataset_str,
                "experimental_setup": setup_str,
                "findings_results": results_str,
                "limitations": limitations_str,
                "future_scope": future_str,
                "citations_evidence": evidence_list[:10]
            }
        }

    def _save_text(self, db: Session, paper_id: str, data: Dict[str, Any]) -> None:
        """Replace a paper's text passages and structured analysis with freshly extracted ones."""
        db.query(PaperSectionChunk).filter(PaperSectionChunk.paper_id == paper_id).delete()
        for c_idx, sec in enumerate(data["sections"]):
            txt = sec["text"].strip()
            if len(txt) > 20:
                db.add(PaperSectionChunk(
                    chunk_id=f"{paper_id}_chk_{c_idx+1:04d}",
                    paper_id=paper_id,
                    section_name=sec["section_name"],
                    page_number=sec["page_number"],
                    chunk_text=txt[:4000],
                    token_count=len(txt.split()),
                    extraction_status="success"
                ))

        db.query(PaperAnalysis).filter(PaperAnalysis.paper_id == paper_id).delete()
        a = data["analysis"]
        db.add(PaperAnalysis(
            analysis_id=f"ana_{paper_id}",
            paper_id=paper_id,
            model_version="grounded-v2",
            research_problem=a["research_problem"],
            methodology=a["methodology"],
            dataset=a["dataset"],
            experimental_setup=a["experimental_setup"],
            findings_results=a["findings_results"],
            limitations=a["limitations"],
            future_scope=a["future_scope"],
            citations_evidence=a["citations_evidence"]
        ))

    def reextract_text(self, db: Session) -> Dict[str, Any]:
        """
        Re-run section detection and summary extraction for every ingested paper.
        Keeps curated metadata (title, year, DOI, authors, abstract) untouched.
        """
        results = {"updated": 0, "failed": 0, "failures": []}
        for paper in db.query(Paper).order_by(Paper.paper_id).all():
            try:
                data = self.extract_paper(Path(paper.local_file_path))
                paper.methodology_summary = data["methodology_summary"]
                self._save_text(db, paper.paper_id, data)
                db.commit()
                results["updated"] += 1
            except Exception as e:
                db.rollback()
                logger.error(f"Error re-extracting {paper.file_name}: {str(e)}")
                results["failed"] += 1
                results["failures"].append({"file": paper.file_name, "error": str(e)})
        return results

    def ingest_dataset(self, db: Session, limit: Optional[int] = None, reprocess_existing: bool = False) -> Dict[str, Any]:
        """
        Ingest PDFs from data/input into the database.
        New files get the next unused paper id; already-ingested files are skipped
        unless reprocess_existing is set (which overwrites their titles and years).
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
            "new_papers": []
        }

        # Ids only ever increase, so a new paper can never take over another paper's id
        existing_ids = [int(m.group(1)) for (pid,) in db.query(Paper.paper_id).all() if (m := re.match(r"paper_(\d+)$", pid))]
        next_number = max(existing_ids, default=0) + 1

        for file_path in files:
            try:
                existing = db.query(Paper).filter(Paper.file_name == file_path.name).first()
                if existing and not reprocess_existing:
                    results["skipped"] += 1
                    continue
                if existing:
                    paper_id = existing.paper_id
                else:
                    paper_id = f"paper_{next_number:03d}"
                    next_number += 1

                data = self.extract_paper(file_path)

                if existing:
                    # Update
                    existing.title = data["title"]
                    existing.normalized_title = data["normalized_title"]
                    existing.authors = data["authors"]
                    existing.publication_year = data["publication_year"]
                    existing.abstract = data["abstract"]
                    existing.doi = data["doi"]
                    existing.publisher_source_url = data["publisher_source_url"]
                    existing.methodology_summary = data["methodology_summary"]
                    existing.metadata_provenance = data["metadata_provenance"]
                    paper_obj = existing
                    results["updated"] += 1
                else:
                    paper_obj = Paper(
                        paper_id=paper_id,
                        title=data["title"],
                        normalized_title=data["normalized_title"],
                        authors=data["authors"],
                        publication_year=data["publication_year"],
                        abstract=data["abstract"],
                        doi=data["doi"],
                        publisher_source_url=data["publisher_source_url"],
                        local_file_path=data["local_file_path"],
                        file_name=data["file_name"],
                        full_text_available=True,
                        access_status=data["access_status"],
                        methodology_summary=data["methodology_summary"],
                        metadata_provenance=data["metadata_provenance"]
                    )
                    db.add(paper_obj)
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

        return results
