import React from 'react';
import { Moon, Sun } from 'lucide-react';

export default function Navbar({ indexedCount, theme, toggleTheme }) {
  return (
    <header className="topbar">
      <div className="brand">
        <div className="brand-logo" aria-hidden="true">🔭</div>
        <div style={{ minWidth: 0 }}>
          <h1 className="brand-title">Research Gap <span>Validator</span></h1>
          <span className="brand-sub">Your friendly guide through Intrusion Detection literature</span>
        </div>
      </div>

      <div className="topbar-actions">
        <span className="chip" title="Papers in the local dataset">
          📄 {indexedCount} papers ready
        </span>

        <button
          className="icon-btn"
          onClick={toggleTheme}
          aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          title={theme === 'dark' ? 'Lights on' : 'Lights off'}
        >
          {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
        </button>

      </div>
    </header>
  );
}
