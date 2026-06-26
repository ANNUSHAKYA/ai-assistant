import React, { useState, useEffect, useRef } from 'react';

const API_BASE = 'http://127.0.0.1:8000';

function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [activeCitation, setActiveCitation] = useState(null);
  
  // Settings keys
  const [geminiKey, setGeminiKey] = useState('');
  const [openaiKey, setOpenaiKey] = useState('');
  
  // System Health
  const [systemStatus, setSystemStatus] = useState({
    provider: 'local',
    gemini_active: false,
    openai_active: false,
    documents_count: 0
  });

  const chatEndRef = useRef(null);

  useEffect(() => {
    fetchHealth();
    fetchDocuments();
    fetchSettings();
  }, []);

  useEffect(() => {
    // Scroll to bottom on new messages
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const fetchHealth = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/health`);
      if (res.ok) {
        const data = await res.json();
        setSystemStatus(data);
      }
    } catch (e) {
      console.error("Health check failed:", e);
    }
  };

  const fetchDocuments = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/documents`);
      if (res.ok) {
        const data = await res.json();
        setDocuments(data);
      }
    } catch (e) {
      console.error("Failed to load documents:", e);
    }
  };

  const fetchSettings = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/settings`);
      if (res.ok) {
        const data = await res.json();
        // Don't display actual key, just check if loaded
        if (data.gemini_api_key_set) setGeminiKey('••••••••••••••••');
        if (data.openai_api_key_set) setOpenaiKey('••••••••••••••••');
      }
    } catch (e) {
      console.error("Failed to load settings:", e);
    }
  };

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    try {
      const res = await fetch(`${API_BASE}/api/settings`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          gemini_api_key: geminiKey === '••••••••••••••••' ? undefined : geminiKey,
          openai_api_key: openaiKey === '••••••••••••••••' ? undefined : openaiKey
        })
      });
      if (res.ok) {
        const data = await res.json();
        setSystemStatus(prev => ({
          ...prev,
          provider: data.provider,
          gemini_active: data.gemini_api_key_set,
          openai_active: data.openai_api_key_set
        }));
        setSettingsOpen(false);
        alert("Settings updated successfully!");
        fetchHealth();
      }
    } catch (error) {
      alert("Failed to update API settings.");
    }
  };

  const handleFileUpload = async (e) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    
    setUploading(true);
    const formData = new FormData();
    formData.append("file", files[0]);
    formData.append("chunk_size", "600");
    formData.append("chunk_overlap", "150");

    try {
      const res = await fetch(`${API_BASE}/api/upload`, {
        method: 'POST',
        body: formData
      });
      const data = await res.json();
      if (res.ok) {
        alert(`Successfully indexed "${data.filename}" into ${data.chunks_count} chunks.`);
        fetchDocuments();
        fetchHealth();
      } else {
        alert(`Ingestion failed: ${data.detail || "Unknown error"}`);
      }
    } catch (error) {
      alert("Error uploading file to server.");
    } finally {
      setUploading(false);
      // Reset input
      e.target.value = null;
    }
  };

  const handleDeleteDoc = async (name) => {
    if (!confirm(`Are you sure you want to remove "${name}" from the vector store?`)) return;
    try {
      const res = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(name)}`, {
        method: 'DELETE'
      });
      if (res.ok) {
        fetchDocuments();
        fetchHealth();
      }
    } catch (e) {
      alert("Failed to delete document.");
    }
  };

  const handleClearIndex = async () => {
    if (!confirm("Are you sure you want to delete ALL documents? This is irreversible.")) return;
    try {
      const res = await fetch(`${API_BASE}/api/documents`, {
        method: 'DELETE'
      });
      if (res.ok) {
        fetchDocuments();
        fetchHealth();
      }
    } catch (e) {
      alert("Failed to clear index.");
    }
  };

  const handleSend = async (textToSend) => {
    const question = textToSend || input;
    if (!question.trim()) return;

    // Append user message
    const userMsg = {
      role: 'user',
      content: question,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    // Prepare conversational history
    const history = messages.map(msg => ({
      role: msg.role,
      content: msg.content
    }));

    try {
      const res = await fetch(`${API_BASE}/api/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: question,
          history: history
        })
      });
      if (res.ok) {
        const data = await res.json();
        const assistantMsg = {
          role: 'assistant',
          content: data.answer,
          sources: data.sources,
          confidence: data.confidence,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
        };
        setMessages(prev => [...prev, assistantMsg]);
      } else {
        const errorData = await res.json();
        setMessages(prev => [...prev, {
          role: 'assistant',
          content: `Error asking question: ${errorData.detail || "Server error"}`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
        }]);
      }
    } catch (error) {
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: "Unable to connect to the knowledge assistant API. Ensure the backend is running.",
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      }]);
    } finally {
      setLoading(false);
    }
  };

  const handleExampleClick = (query) => {
    handleSend(query);
  };

  return (
    <div className="app-container">
      {/* Sidebar */}
      <aside className="sidebar">
        <div className="sidebar-header">
          <div className="logo-badge">KA</div>
          <h1>Knowledge Assistant</h1>
        </div>

        <div className="upload-container">
          <label className="upload-zone">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" y1="3" x2="12" y2="15" />
            </svg>
            <p>{uploading ? "Ingesting Document..." : "Upload Document"}</p>
            <span>PDF, DOCX, TXT or MD</span>
            <input 
              type="file" 
              className="file-input" 
              onChange={handleFileUpload} 
              accept=".pdf,.docx,.txt,.md"
              disabled={uploading} 
            />
          </label>
        </div>

        <div className="documents-section">
          <h2>
            <span>Documents ({documents.length})</span>
            {documents.length > 0 && (
              <button 
                onClick={handleClearIndex} 
                style={{ background: 'none', border: 'none', color: 'var(--error)', cursor: 'pointer', fontSize: '0.65rem', fontWeight: 'bold' }}
              >
                CLEAR ALL
              </button>
            )}
          </h2>
          
          {documents.length === 0 ? (
            <p className="no-docs">No documents ingested yet</p>
          ) : (
            <div className="document-list">
              {documents.map((doc, idx) => (
                <div key={idx} className="document-item">
                  <div className="doc-info">
                    <span className="doc-name" title={doc.source_name}>{doc.source_name}</span>
                    <span className="doc-meta">
                      {doc.chunks_count} chunks • {doc.pages_count} pages
                    </span>
                  </div>
                  <button className="delete-doc-btn" onClick={() => handleDeleteDoc(doc.source_name)}>
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <polyline points="3 6 5 6 21 6" />
                      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                      <line x1="10" y1="11" x2="10" y2="17" />
                      <line x1="14" y1="11" x2="14" y2="17" />
                    </svg>
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="sidebar-footer">
          <button className="footer-btn" onClick={() => setSettingsOpen(true)}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
            </svg>
            Configure
          </button>
          <div className="system-status">
            <div className={`status-dot ${systemStatus.provider === 'local' ? 'local' : ''}`}></div>
            <span>{systemStatus.provider === 'local' ? 'Local Mode' : 'Connected'}</span>
          </div>
        </div>
      </aside>

      {/* Main Panel */}
      <main className="main-content">
        <nav className="top-nav">
          <div className="nav-title">
            <span>Enterprise Knowledge Workspace</span>
            <div className={`nav-provider-badge ${systemStatus.provider === 'local' ? 'local' : ''}`}>
              {systemStatus.provider}
            </div>
          </div>
        </nav>

        <div className="chat-window">
          {messages.length === 0 ? (
            <div className="welcome-screen">
              <h2>Ask your knowledge base anything.</h2>
              <p>
                Ingest manuals, policies, and FAQs, and query them with semantic search accuracy. 
                Answers will cite direct sources with document pages or sections.
              </p>
              
              <div className="welcome-grid">
                <div className="welcome-card" onClick={() => handleExampleClick("What is the employee leave policy?")}>
                  <h4>Leave Policies</h4>
                  <p>"What is the employee leave policy?"</p>
                </div>
                <div className="welcome-card" onClick={() => handleExampleClick("What is the refund policy?")}>
                  <h4>Refund Procedures</h4>
                  <p>"What is the refund policy?"</p>
                </div>
                <div className="welcome-card" onClick={() => handleExampleClick("How is information security compliance verified?")}>
                  <h4>IT Compliance</h4>
                  <p>"How is information security compliance verified?"</p>
                </div>
                <div className="welcome-card" onClick={() => handleExampleClick("What documents are required for onboarding?")}>
                  <h4>HR Onboarding</h4>
                  <p>"What documents are required for onboarding?"</p>
                </div>
              </div>
            </div>
          ) : (
            messages.map((msg, index) => (
              <div key={index} className={`message-wrapper ${msg.role}`}>
                <div className="message-bubble">
                  {msg.content.split('\n').map((line, lIdx) => (
                    <p key={lIdx} style={{ marginBottom: line ? '8px' : '0' }}>{line}</p>
                  ))}
                  
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="citations-container">
                      {msg.sources.map((src, sIdx) => (
                        <div 
                          key={sIdx} 
                          className="citation-tag"
                          onClick={() => setActiveCitation(src)}
                        >
                          Source {sIdx + 1}: {src.ref_label}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                <div className="message-meta">
                  <span>{msg.timestamp}</span>
                  {msg.confidence !== undefined && (
                    <span>Confidence: {(msg.confidence * 100).toFixed(0)}%</span>
                  )}
                </div>
              </div>
            ))
          )}

          {loading && (
            <div className="typing-indicator">
              <div className="typing-dot"></div>
              <div className="typing-dot"></div>
              <div className="typing-dot"></div>
            </div>
          )}
          
          <div ref={chatEndRef} />
        </div>

        <div className="input-area">
          <form className="input-container" onSubmit={(e) => { e.preventDefault(); handleSend(); }}>
            <input 
              type="text" 
              className="chat-input"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={documents.length === 0 ? "Upload documents to get started..." : "Ask a question about the documents..."}
              disabled={loading}
            />
            <button className="send-btn" type="submit" disabled={loading || !input.trim()}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <line x1="22" y1="2" x2="11" y2="13" />
                <polygon points="22 2 15 22 11 13 2 9 22 2" />
              </svg>
            </button>
          </form>
        </div>
      </main>

      {/* Settings Modal */}
      {settingsOpen && (
        <div className="modal-overlay">
          <div className="modal-content">
            <div className="modal-header">
              <h3>Model Configurations</h3>
              <button className="close-btn" onClick={() => setSettingsOpen(false)}>×</button>
            </div>
            
            <form onSubmit={handleSaveSettings}>
              <div className="form-group">
                <label>GEMINI API KEY</label>
                <input 
                  type="password" 
                  className="form-input"
                  value={geminiKey}
                  onChange={(e) => setGeminiKey(e.target.value)}
                  placeholder="Paste Google Gemini API Key"
                />
              </div>

              <div className="form-group">
                <label>OPENAI API KEY</label>
                <input 
                  type="password" 
                  className="form-input"
                  value={openaiKey}
                  onChange={(e) => setOpenaiKey(e.target.value)}
                  placeholder="Paste OpenAI API Key"
                />
              </div>

              <button className="form-submit-btn" type="submit">Save settings</button>
            </form>
          </div>
        </div>
      )}

      {/* Citation Snippet Details Modal */}
      {activeCitation && (
        <div className="modal-overlay" onClick={() => setActiveCitation(null)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '600px' }}>
            <div className="modal-header">
              <h3>Document Excerpt</h3>
              <button className="close-btn" onClick={() => setActiveCitation(null)}>×</button>
            </div>
            <div style={{ marginBottom: '16px' }}>
              <span className="nav-provider-badge" style={{ display: 'inline-block', marginBottom: '8px' }}>
                {activeCitation.ref_label}
              </span>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.82rem', lineHeight: '1.4' }}>
                Document Name: <strong>{activeCitation.document}</strong>
                {activeCitation.page && <span> • Page: {activeCitation.page}</span>}
                {activeCitation.section && <span> • Section: {activeCitation.section}</span>}
              </p>
            </div>
            <div style={{ 
              background: 'var(--bg-primary)', 
              border: '1px solid var(--border-color)', 
              padding: '16px', 
              borderRadius: 'var(--radius-md)',
              fontSize: '0.9rem',
              lineHeight: '1.5',
              maxHeight: '250px',
              overflowY: 'auto',
              whiteSpace: 'pre-wrap'
            }}>
              {activeCitation.snippet}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
