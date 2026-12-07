import React, { useState, useEffect, useCallback, useRef } from 'react';
import Navbar from './components/Navbar';
import SearchHero from './components/SearchHero';
import AmbiguityModal from './components/AmbiguityModal';
import RelatedPapersTable from './components/RelatedPapersTable';
import PdfViewerModal from './components/PdfViewerModal';
import PaperSummaryModal from './components/PaperSummaryModal';
import ComparisonView from './components/ComparisonView';
import GapValidationView from './components/GapValidationView';
import ChatbotDrawer from './components/ChatbotDrawer';
import AllPapersView from './components/AllPapersView';
import { Confetti, Toast } from './components/Fun';
import { X, ArrowRight } from 'lucide-react';

function getInitialTheme() {
  try {
    const saved = localStorage.getItem('theme');
    if (saved === 'light' || saved === 'dark') return saved;
  } catch {
    // storage unavailable — fall through to system preference
  }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export default function App() {
  const [activeTab, setActiveTab] = useState('search'); // 'search', 'browse', 'comparison', 'gap-validation'
  const [papers, setPapers] = useState([]);
  const [indexedCount, setIndexedCount] = useState(0);

  // Search state
  const [isSearching, setIsSearching] = useState(false);
  const [seedPaper, setSeedPaper] = useState(null);
  const [relatedPapers, setRelatedPapers] = useState([]);
  const [ambiguousCandidates, setAmbiguousCandidates] = useState([]);
  const [selectedPaperIds, setSelectedPaperIds] = useState([]);
  const [searchError, setSearchError] = useState(null);
  const [noMatchMessage, setNoMatchMessage] = useState(null);

  // Modals state
  const [pdfModal, setPdfModal] = useState({ isOpen: false, paperId: null, title: '' });
  const [summaryModal, setSummaryModal] = useState({ isOpen: false, paperId: null });
  const [isChatOpen, setIsChatOpen] = useState(false);

  // Gap validation preload state
  const [gapPreload, setGapPreload] = useState({ sourcePaperId: '', gapStatement: '' });

  // Delight state
  const [theme, setTheme] = useState(getInitialTheme);
  const [toast, setToast] = useState(null);
  const [confettiKey, setConfettiKey] = useState(0);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem('theme', theme); } catch { /* ignore */ }
  }, [theme]);

  const showToast = useCallback((emoji, text) => {
    setToast({ id: Date.now(), emoji, text });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 2600);
    return () => clearTimeout(t);
  }, [toast]);

  const celebrate = useCallback(() => setConfettiKey((k) => k + 1), []);

  useEffect(() => {
    if (!confettiKey) return;
    const t = setTimeout(() => setConfettiKey(0), 3500);
    return () => clearTimeout(t);
  }, [confettiKey]);

  // Load papers on mount
  useEffect(() => {
    fetch('/api/papers?limit=100')
      .then((res) => res.json())
      .then((data) => {
        setPapers(data);
        setIndexedCount(data.length);
      })
      .catch((err) => console.error("Failed to load papers:", err));
  }, []);

  // Search handler
  const handleSearch = (title) => {
    setIsSearching(true);
    setSearchError(null);
    setNoMatchMessage(null);
    setAmbiguousCandidates([]);
    setSeedPaper(null);
    setRelatedPapers([]);
    setSelectedPaperIds([]);

    fetch('/api/research/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ paperTitle: title })
    })
      .then((res) => {
        if (!res.ok) throw new Error("Search request failed.");
        return res.json();
      })
      .then((data) => {
        setIsSearching(false);
        if (data.status === 'ambiguous') {
          setAmbiguousCandidates(data.ambiguous_candidates || []);
        } else if (data.status === 'matched') {
          setSeedPaper(data.seed_paper);
          setRelatedPapers(data.related_papers || []);
          showToast('🎯', `Found it! ${(data.related_papers || []).length} related papers lined up.`);
        } else {
          setNoMatchMessage(data.message || `No relevant papers found for "${title}".`);
        }
      })
      .catch((err) => {
        setIsSearching(false);
        setSearchError(err.message);
      });
  };

  // Ambiguity resolution handler
  const handleSelectAmbiguousCandidate = (cand) => {
    setAmbiguousCandidates([]);
    handleSearch(cand.title);
  };

  // Toggle for multi-paper comparison
  const handleToggleSelect = (paperId) => {
    if (!selectedPaperIds.includes(paperId) && selectedPaperIds.length >= 4) {
      showToast('✋', 'Four is the max — unpick one to swap it out.');
      return;
    }
    setSelectedPaperIds((prev) => {
      if (prev.includes(paperId)) return prev.filter((id) => id !== paperId);
      if (prev.length >= 4) return prev;
      return [...prev, paperId];
    });
  };

  const selectedCount = selectedPaperIds.length;
  const prevSelectedCount = useRef(0);
  useEffect(() => {
    if (selectedCount === 2 && prevSelectedCount.current < 2) {
      showToast('⚖️', 'Ready to compare! Add up to 2 more or hit Compare.');
    }
    prevSelectedCount.current = selectedCount;
  }, [selectedCount, showToast]);

  const handleOpenPdf = (paperId, title) => {
    setPdfModal({ isOpen: true, paperId, title });
  };

  const handleOpenSummary = (paperId) => {
    setSummaryModal({ isOpen: true, paperId });
  };

  const handleStartGapValidation = (sourcePaperId, gapStatement) => {
    setGapPreload({ sourcePaperId, gapStatement });
    setActiveTab('gap-validation');
  };

  const handleTriggerCompare = () => {
    if (selectedPaperIds.length >= 2 && selectedPaperIds.length <= 4) {
      setActiveTab('comparison');
    }
  };

  const selectedPapers = selectedPaperIds
    .map((id) => relatedPapers.find((p) => p.paper_id === id))
    .filter(Boolean);

  const tabs = [
    { id: 'search', emoji: '🔍', label: 'Discover', long: ' papers' },
    { id: 'comparison', emoji: '⚖️', label: 'Compare', count: selectedPaperIds.length, disabled: selectedPaperIds.length < 2 },
    { id: 'gap-validation', emoji: '🧪', label: 'Validate', long: ' a gap' },
    { id: 'browse', emoji: '📚', label: 'Library', count: indexedCount },
  ];

  return (
    <div className="app-shell">
      <Navbar
        indexedCount={indexedCount}
        toggleChat={() => setIsChatOpen(!isChatOpen)}
        isChatOpen={isChatOpen}
        theme={theme}
        toggleTheme={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
      />

      <nav className="tabs" aria-label="Main Navigation">
        {tabs.map((t) => (
          <button
            key={t.id}
            className={`tab ${activeTab === t.id ? 'active' : ''}`}
            onClick={() => setActiveTab(t.id)}
            disabled={t.disabled}
            title={t.disabled ? 'Pick 2–4 papers from your search results first' : undefined}
            aria-current={activeTab === t.id ? 'page' : undefined}
          >
            <span className="tab-emoji" aria-hidden="true">{t.emoji}</span>
            <span>{t.label}<span className="tab-label-long">{t.long}</span></span>
            {t.count !== undefined && <span className="tab-count">{t.count}</span>}
          </button>
        ))}
      </nav>

      <main>
        {activeTab === 'search' && (
          <div>
            <SearchHero
              onSearch={handleSearch}
              isLoading={isSearching}
              papers={papers}
              hasResults={Boolean(seedPaper || noMatchMessage || searchError || ambiguousCandidates.length)}
              onGoTo={setActiveTab}
              onOpenChat={() => setIsChatOpen(true)}
            />

            <AmbiguityModal
              candidates={ambiguousCandidates}
              onSelectCandidate={handleSelectAmbiguousCandidate}
              onCancel={() => setAmbiguousCandidates([])}
            />

            {noMatchMessage && (
              <div className="alert alert-info">
                <span className="alert-emoji" aria-hidden="true">🔎</span>
                <div>
                  <div className="alert-title">No relevant papers found</div>
                  <p>{noMatchMessage}</p>
                  <button className="btn btn-secondary btn-sm" style={{ marginTop: '0.6rem' }} onClick={() => setActiveTab('browse')}>
                    Browse the library
                  </button>
                </div>
              </div>
            )}

            {searchError && (
              <div className="alert alert-error">
                <span className="alert-emoji" aria-hidden="true">🙈</span>
                <div>
                  <div className="alert-title">Search failed</div>
                  <p>{searchError}</p>
                </div>
              </div>
            )}

            {(seedPaper || relatedPapers.length > 0) && (
              <RelatedPapersTable
                seedPaper={seedPaper}
                relatedPapers={relatedPapers}
                selectedPaperIds={selectedPaperIds}
                onToggleSelect={handleToggleSelect}
                onOpenPdf={handleOpenPdf}
                onOpenSummary={handleOpenSummary}
              />
            )}
          </div>
        )}

        {activeTab === 'comparison' && (
          <ComparisonView
            selectedPaperIds={selectedPaperIds}
            onBack={() => setActiveTab('search')}
            onOpenPdf={handleOpenPdf}
          />
        )}

        {activeTab === 'gap-validation' && (
          <GapValidationView
            initialSourcePaperId={gapPreload.sourcePaperId}
            initialGapStatement={gapPreload.gapStatement}
            allPapers={papers}
            onOpenPdf={handleOpenPdf}
            onCelebrate={celebrate}
          />
        )}

        {activeTab === 'browse' && (
          <AllPapersView
            papers={papers}
            onSelectAsSeed={(title) => {
              setActiveTab('search');
              handleSearch(title);
            }}
            onOpenPdf={handleOpenPdf}
            onOpenSummary={handleOpenSummary}
          />
        )}
      </main>

      {/* Floating compare tray */}
      {activeTab === 'search' && selectedPapers.length > 0 && (
        <div className="compare-tray" role="region" aria-label="Papers picked for comparison">
          <span className="tray-label">{selectedPapers.length}/4 picked</span>
          <div className="tray-chips">
            {selectedPapers.map((p) => (
              <span className="tray-chip" key={p.paper_id} title={p.title}>
                <span>{p.title}</span>
                <button onClick={() => handleToggleSelect(p.paper_id)} aria-label={`Remove ${p.title}`}>
                  <X size={11} />
                </button>
              </span>
            ))}
          </div>
          <button
            className="btn btn-primary btn-sm"
            disabled={selectedPapers.length < 2}
            onClick={handleTriggerCompare}
            title={selectedPapers.length < 2 ? 'Pick at least one more paper' : 'Compare side-by-side'}
          >
            <span>{selectedPapers.length < 2 ? 'Pick 1 more' : 'Compare'}</span>
            <ArrowRight size={14} />
          </button>
        </div>
      )}

      {!isChatOpen && (
        <button
          className="chat-fab"
          onClick={() => setIsChatOpen(true)}
          aria-label="Open AI Research Chatbot"
        >
          <span aria-hidden="true">🤖</span>
          <span className="chat-fab-hint">Ask the research bot</span>
        </button>
      )}

      <ChatbotDrawer
        isOpen={isChatOpen}
        onClose={() => setIsChatOpen(false)}
        onOpenPdf={handleOpenPdf}
        indexedCount={indexedCount}
      />

      {pdfModal.isOpen && (
        <PdfViewerModal
          paperId={pdfModal.paperId}
          paperTitle={pdfModal.title}
          onClose={() => setPdfModal({ isOpen: false, paperId: null, title: '' })}
        />
      )}

      {summaryModal.isOpen && (
        <PaperSummaryModal
          paperId={summaryModal.paperId}
          onClose={() => setSummaryModal({ isOpen: false, paperId: null })}
          onOpenPdf={handleOpenPdf}
          onStartGapValidation={handleStartGapValidation}
        />
      )}

      <Toast toast={toast} />
      {confettiKey > 0 && <Confetti key={confettiKey} />}
    </div>
  );
}
