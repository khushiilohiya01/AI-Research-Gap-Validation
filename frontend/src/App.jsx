import React, { useState, useEffect, useCallback, useRef } from 'react';
import Navbar from './components/Navbar';
import SearchHero from './components/SearchHero';
import SearchResults from './components/SearchResults';
import { EMPTY_FILTERS, hasActiveFilters } from './components/SearchFilters';
import PdfViewerModal from './components/PdfViewerModal';
import PaperSummaryModal from './components/PaperSummaryModal';
import ComparisonView from './components/ComparisonView';
import GapValidationView from './components/GapValidationView';
import ChatbotDrawer from './components/ChatbotDrawer';
import AllPapersView from './components/AllPapersView';
import PaperChatView from './components/PaperChatView';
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
  const [queryText, setQueryText] = useState(''); // what is in the search box right now
  const [hasSearched, setHasSearched] = useState(false);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [filterOptions, setFilterOptions] = useState(null);
  // results and their count always come from the same response, so they change together
  const [searchResult, setSearchResult] = useState(null); // { results, meta }
  const [selectedPaperIds, setSelectedPaperIds] = useState([]);
  // how many papers a comparison takes, from the backend config (MIN/MAX_COMPARISON_PAPERS)
  const [compareLimits, setCompareLimits] = useState({ min_papers: 2, max_papers: 4 });
  const selectedPapersCache = useRef({});
  const [searchError, setSearchError] = useState(null);
  const [noMatchMessage, setNoMatchMessage] = useState(null);

  // Modals state
  const [pdfModal, setPdfModal] = useState({ isOpen: false, paperId: null, title: '', page: null });
  // the paper chat page: which paper, and which tab to go back to
  const [paperChat, setPaperChat] = useState({ paperId: null, title: '', returnTab: 'search' });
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

  // Load papers and filter menus on mount
  useEffect(() => {
    fetch('/api/comparisons/limits')
      .then((res) => res.json())
      .then(setCompareLimits)
      .catch((err) => console.error("Failed to load comparison limits:", err));

    fetch('/api/research/filters')
      .then((res) => res.json())
      .then(setFilterOptions)
      .catch((err) => console.error("Failed to load search filters:", err));

    fetch('/api/papers?limit=500')
      .then((res) => res.json())
      .then((data) => {
        setPapers(data);
        setIndexedCount(data.length);
      })
      .catch((err) => console.error("Failed to load papers:", err));
  }, []);

  // Search handler: topic, title or author, plus the filter bar
  const requestId = useRef(0);
  const runSearch = useCallback((query, activeFilters) => {
    const id = ++requestId.current;
    setIsSearching(true);
    setSearchError(null);
    setNoMatchMessage(null);
    setHasSearched(true);

    fetch('/api/research/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query,
        year_from: activeFilters.year_from,
        year_to: activeFilters.year_to,
        author: activeFilters.author.trim() || null,
        dataset: activeFilters.dataset || null,
        paper_type: activeFilters.paper_type || null,
        sort: activeFilters.sort,
      })
    })
      .then((res) => {
        if (!res.ok) throw new Error("Search request failed.");
        return res.json();
      })
      .then((data) => {
        if (id !== requestId.current) return; // a newer search has started
        setIsSearching(false);
        setSearchResult({
          results: data.results || [],
          meta: { total: data.total, message: data.message, matchType: data.match_type, query: data.query },
        });
        if (data.status === 'matched') {
          (data.results || []).forEach((p) => { selectedPapersCache.current[p.paper_id] = p; });
        } else {
          setNoMatchMessage(data.message || 'No relevant papers found in this collection.');
        }
      })
      .catch((err) => {
        if (id !== requestId.current) return;
        setIsSearching(false);
        setSearchError(err.message);
      });
  }, []);

  const handleSearch = (query) => runSearch(query.trim(), filters);

  // Changing a filter searches for the text that is in the search box now (not the last
  // submitted query); typing in the author box waits a moment
  const queryTextRef = useRef(queryText);
  queryTextRef.current = queryText;
  const filtersRef = useRef(filters);
  useEffect(() => {
    const prev = filtersRef.current;
    filtersRef.current = filters;
    if (prev === filters) return;
    if (!hasSearched && !queryTextRef.current.trim() && !hasActiveFilters(filters)) return;
    const delay = prev.author !== filters.author ? 400 : 0;
    const t = setTimeout(() => runSearch(queryTextRef.current.trim(), filters), delay);
    return () => clearTimeout(t);
  }, [filters, hasSearched, runSearch]);

  // Toggle for multi-paper comparison
  const handleToggleSelect = (paperId) => {
    const { max_papers: maxPapers } = compareLimits;
    if (!selectedPaperIds.includes(paperId) && selectedPaperIds.length >= maxPapers) {
      showToast('✋', `${maxPapers} is the max — unpick one to swap it out.`);
      return;
    }
    setSelectedPaperIds((prev) => {
      if (prev.includes(paperId)) return prev.filter((id) => id !== paperId);
      if (prev.length >= maxPapers) return prev;
      return [...prev, paperId];
    });
  };

  const selectedCount = selectedPaperIds.length;
  const prevSelectedCount = useRef(0);
  useEffect(() => {
    const { min_papers: minPapers, max_papers: maxPapers } = compareLimits;
    if (selectedCount === minPapers && prevSelectedCount.current < minPapers) {
      const more = maxPapers - minPapers;
      showToast('⚖️', more > 0 ? `Ready to compare! Add up to ${more} more or hit Compare.` : 'Ready to compare!');
    }
    prevSelectedCount.current = selectedCount;
  }, [selectedCount, showToast, compareLimits]);

  const handleOpenPdf = (paperId, title, page = null) => {
    setPdfModal({ isOpen: true, paperId, title, page });
  };

  const handleOpenPaperChat = (paperId, title) => {
    setSummaryModal({ isOpen: false, paperId: null });
    setIsChatOpen(false); // one chatbot at a time: the paper chat page hides the dataset-wide one
    setPaperChat({ paperId, title: title || '', returnTab: activeTab === 'paper-chat' ? paperChat.returnTab : activeTab });
    setActiveTab('paper-chat');
  };

  const handleOpenSummary = (paperId) => {
    setSummaryModal({ isOpen: true, paperId });
  };

  const handleStartGapValidation = (sourcePaperId, gapStatement) => {
    setGapPreload({ sourcePaperId, gapStatement });
    setActiveTab('gap-validation');
  };

  const handleTriggerCompare = () => {
    if (selectedPaperIds.length >= compareLimits.min_papers && selectedPaperIds.length <= compareLimits.max_papers) {
      setActiveTab('comparison');
    }
  };

  // Picks survive a new search, so papers from different searches can be compared
  const selectedPapers = selectedPaperIds
    .map((id) => selectedPapersCache.current[id])
    .filter(Boolean);

  const tabs = [
    { id: 'search', emoji: '🔍', label: 'Discover', long: ' papers' },
    { id: 'comparison', emoji: '⚖️', label: 'Compare', count: selectedPaperIds.length, disabled: selectedPaperIds.length < compareLimits.min_papers },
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
        showChatButton={activeTab !== 'paper-chat'}
      />

      <nav className="tabs" aria-label="Main Navigation">
        {tabs.map((t) => (
          <button
            key={t.id}
            className={`tab ${activeTab === t.id ? 'active' : ''}`}
            onClick={() => setActiveTab(t.id)}
            disabled={t.disabled}
            title={t.disabled ? `Pick ${compareLimits.min_papers}–${compareLimits.max_papers} papers from your search results first` : undefined}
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
              hasResults={Boolean(searchResult || noMatchMessage || searchError)}
              queryText={queryText}
              onQueryTextChange={setQueryText}
              onGoTo={setActiveTab}
              onOpenChat={() => setIsChatOpen(true)}
              filters={filters}
              filterOptions={filterOptions}
              onFiltersChange={setFilters}
              compareLimits={compareLimits}
            />

            {noMatchMessage && (
              <div className="alert alert-info">
                <span className="alert-emoji" aria-hidden="true">🔎</span>
                <div>
                  <div className="alert-title">No relevant papers found</div>
                  <p>{noMatchMessage}</p>
                  {hasActiveFilters(filters) && <p>Try clearing some filters.</p>}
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

            {!noMatchMessage && !searchError && searchResult && searchResult.results.length > 0 && (
              <SearchResults
                results={searchResult.results}
                meta={searchResult.meta}
                selectedPaperIds={selectedPaperIds}
                compareLimits={compareLimits}
                onToggleSelect={handleToggleSelect}
                onOpenPdf={handleOpenPdf}
                onOpenSummary={handleOpenSummary}
                onOpenChat={handleOpenPaperChat}
              />
            )}
          </div>
        )}

        {activeTab === 'paper-chat' && paperChat.paperId && (
          <PaperChatView
            key={paperChat.paperId}
            paperId={paperChat.paperId}
            paperTitle={paperChat.title}
            onBack={() => setActiveTab(paperChat.returnTab)}
            onOpenPdf={handleOpenPdf}
          />
        )}

        {activeTab === 'comparison' && (
          <ComparisonView
            selectedPaperIds={selectedPaperIds}
            compareLimits={compareLimits}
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
            onSearchTitle={(title) => {
              setActiveTab('search');
              handleSearch(title);
            }}
            onOpenPdf={handleOpenPdf}
            onOpenSummary={handleOpenSummary}
            onOpenChat={handleOpenPaperChat}
          />
        )}
      </main>

      {/* Floating compare tray */}
      {activeTab === 'search' && selectedPapers.length > 0 && (
        <div className="compare-tray" role="region" aria-label="Papers picked for comparison">
          <span className="tray-label">{selectedPapers.length}/{compareLimits.max_papers} picked</span>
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
            disabled={selectedPapers.length < compareLimits.min_papers}
            onClick={handleTriggerCompare}
            title={selectedPapers.length < compareLimits.min_papers ? 'Pick at least one more paper' : 'Compare side-by-side'}
          >
            <span>{selectedPapers.length < compareLimits.min_papers
              ? `Pick ${compareLimits.min_papers - selectedPapers.length} more` : 'Compare'}</span>
            <ArrowRight size={14} />
          </button>
        </div>
      )}

      {!isChatOpen && activeTab !== 'paper-chat' && (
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
          page={pdfModal.page}
          onClose={() => setPdfModal({ isOpen: false, paperId: null, title: '', page: null })}
        />
      )}

      {summaryModal.isOpen && (
        <PaperSummaryModal
          paperId={summaryModal.paperId}
          onClose={() => setSummaryModal({ isOpen: false, paperId: null })}
          onOpenPdf={handleOpenPdf}
          onStartGapValidation={handleStartGapValidation}
          onOpenChat={handleOpenPaperChat}
        />
      )}

      <Toast toast={toast} />
      {confettiKey > 0 && <Confetti key={confettiKey} />}
    </div>
  );
}
