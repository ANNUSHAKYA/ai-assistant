# Enterprise Knowledge Assistant (RAG)

An enterprise-grade Retrieval-Augmented Generation (RAG) system built with **FastAPI** and **React + Vite**. It allows employees to ingest business documents (PDFs, Word Docs, Markdown, Plain Text), query them in natural language, and receive context-rich answers with precise document page and section citations.

---

## 🌟 Key Features
- **Document Ingestion**: Support for PDF, DOCX, TXT, and MD file parsing.
- **Hybrid Search**: Fuses dense semantic search (Gemini/OpenAI embeddings) and sparse lexical search (TF-IDF keyword matching) using Reciprocal Rank Fusion (RRF).
- **Conversational Memory & Query Rewriting**: Maintains state across chats and rewrites follow-up queries using prior context to optimize retrieval.
- **Strict Hallucination Prevention**: Prompt templates force the LLM to output "I'm sorry, but I couldn't find the answer..." if no source data supports the claim.
- **Clickable Citations**: Generated responses provide precise document citations. Users can click citation tags to open a modal containing the source text snippet.
- **Local Fallback Mode**: Run the application immediately **without API keys**. It uses TF-IDF for search and displays context passages directly in the UI as a local document search.

---

## 🏗️ Architecture & Component Design
Please refer to the detailed [System Design Document](docs/system_design.md) for structural diagrams and components.

- **Frontend**: Single Page React App styled with a customized, responsive zinc-dark theme. It handles markdown logs, API configurations, and provides interactive document management.
- **Backend**: FastAPI web server hosting RAG endpoints.
- **Vector DB**: Lightweight pickle-serialized database supporting metadata filters and document deletions.

---

## 🚀 Getting Started

### Prerequisites
- **Python**: Version 3.9 or higher
- **Node.js**: Version 18.0 or higher
- **npm**: Version 9.0 or higher

### Automated Launch (Recommended)
We provide a unified startup script `start.sh` that checks requirements, creates the Python virtual environment, installs dependencies, and boots both servers concurrently:

```bash
chmod +x start.sh
./start.sh
```

Once loaded, access the interface at:
- **Frontend App**: [http://localhost:5173](http://localhost:5173)
- **Backend Docs**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### API Key Configuration
To enable LLM generation and dense vector embeddings:
1. Open the UI at [http://localhost:5173](http://localhost:5173).
2. Click **Configure** in the sidebar.
3. Enter your `GEMINI API KEY` or `OPENAI API KEY` and save settings.
*Note: The keys are written to a local `backend/.env` file. Do not commit this file to git.*

---

## 📊 Evaluation Harness
We have designed a standalone RAG evaluation suite to run quality tests against predefined enterprise test cases.

### Test Dataset
The test suite in `evaluation/ground_truth.json` covers 10 complex queries spanning:
- HR policies (leaves, medical clearances, parental allocations)
- Customer support SLAs (refund policies, severity levels)
- Technical guides (API bases, backup windows)
- Compliance controls (password complexity, document retention rules)

### Executing Evaluation
Ensure the backend virtual environment is configured, then run:

```bash
# Run from project root
backend/.venv/bin/python evaluation/evaluate.py
```

The script builds a temporary index, runs test questions, and evaluates **Retrieval Recall (Hit@5)**:
```
OVERALL RETRIEVAL RECALL (Hit@5): 100.0% (10/10)
```
If API keys are configured, it will also display sample LLM responses and their associated citations.

---

## ⚠️ Limitations & Future Enhancements
- **In-Memory Store**: Since the database is serialized in a single pickle file, it is limited to a few thousand documents. Migration to pgvector/Qdrant is planned for large corporative loads.
- **OCR Support**: Scanned images inside PDFs cannot currently be parsed. Integrating `pytesseract` or Google Document AI is a future goal.
- **Authentication**: The system currently runs locally and does not restrict file views. Production releases should incorporate JWT and Role-Based Access Control (RBAC) to partition document access levels.
