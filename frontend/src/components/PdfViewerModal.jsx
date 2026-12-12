import React, { useEffect } from 'react';
import { X, ExternalLink, Download, ShieldCheck } from 'lucide-react';

export default function PdfViewerModal({ paperId, paperTitle, page, onClose }) {
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  if (!paperId) return null;

  const pdfUrl = `/api/papers/${paperId}/pdf`;
  const viewUrl = page ? `${pdfUrl}#page=${page}` : pdfUrl; // the browser's PDF viewer opens at that page

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="modal-title">
            <div className="modal-icon" style={{ background: 'var(--primary-soft)' }} aria-hidden="true">📄</div>
            <div style={{ minWidth: 0 }}>
              <h3 style={{ whiteSpace: 'nowrap' }}>{paperTitle || `Paper ${paperId}`}</h3>
              <div className="sub verified"><ShieldCheck size={12} /> Verified local document{page ? ` · page ${page}` : ''}</div>
            </div>
          </div>

          <div className="btn-row" style={{ flexWrap: 'nowrap' }}>
            <a href={viewUrl} target="_blank" rel="noopener noreferrer" className="btn btn-secondary btn-sm" title="Open in a new tab">
              <ExternalLink size={14} />
              <span>New tab</span>
            </a>
            <a href={pdfUrl} download className="btn btn-secondary btn-sm" title="Download PDF">
              <Download size={14} />
              <span>Save</span>
            </a>
            <button className="icon-btn" onClick={onClose} aria-label="Close PDF viewer">
              <X size={18} />
            </button>
          </div>
        </div>

        <iframe key={viewUrl} src={viewUrl} className="pdf-frame" title={`Full PDF for ${paperTitle}`} />
      </div>
    </div>
  );
}
