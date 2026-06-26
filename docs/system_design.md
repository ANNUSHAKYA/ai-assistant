# System Design Document: Enterprise Knowledge Assistant

## 1. High-Level Architecture
The Enterprise Knowledge Assistant is designed as a modular, lightweight, and local-first Retrieval-Augmented Generation (RAG) platform. The system operates on a client-server architecture consisting of:
- **Frontend App**: React application built with Vite, styled with a modern zinc-dark theme. It communicates with the backend via REST endpoints.
- **Backend Service**: FastAPI application that manages document processing, indexes files, handles vector similarity search, and controls the generation pipeline.
- **Data Persistence**: Python pickle-based vector repository (`vector_store.pkl`) storing chunk mappings, embeddings, and metadata.

```mermaid
graph TD
    User([User Client]) <-->|REST API| API[FastAPI Server]
    
    subgraph Ingestion Pipeline
        Doc[File Upload] --> Parser[Document Parser]
        Parser --> Chunker[Text Chunker]
        Chunker --> Embedding[Embedding Service]
        Embedding --> Store[Vector Store]
    end
    
    subgraph Query QA Pipeline
        Question[User Question] --> QueryRewrite[Query Rewriter]
        QueryRewrite --> QueryEmbedding[Embedding Service]
        QueryEmbedding --> DenseSearch[Semantic Search]
        QueryRewrite --> SparseSearch[Lexical TF-IDF Search]
        DenseSearch --> Fusion[RRF Fusion]
        SparseSearch --> Fusion
        Fusion --> Prompt[Prompt Constructor]
        Prompt --> LLM[LLM Generator]
        LLM --> Answer[Context-Cited Answer]
    end
    
    API <--> IngestionPipeline
    API <--> QueryQAPipeline
    Store <--> DenseSearch
    Store <--> SparseSearch
```

---

## 2. Component Explanation

### Document Parser (`document_parser.py`)
Directs document loading by routing files based on extension:
- **PDF**: Uses `pypdf` to extract text page-by-page, capturing page numbers.
- **DOCX**: Uses `python-docx` to group paragraphs by heading sections, capturing section names.
- **TXT/MD**: Performs raw text extraction.

### Text Chunker (`chunker.py`)
Utilizes a custom recursive text splitter. It splits text using logical boundaries (`\n\n`, `\n`, `. `, ` `) to yield chunks within the maximum chunk size (default: 600 characters) while maintaining a text overlap (default: 150 characters) to preserve contextual boundaries. Each chunk is tagged with its source file, page/section number, and a unique MD5 hash.

### Vector Store (`vector_store.py`)
A custom, standalone vector database that holds:
1. Document chunks and associated metadata.
2. 1536-dimensional dense embedding vectors (Gemini / OpenAI).
3. Document-to-chunk file mappings.
It serializes directly to a file (`vector_store.pkl`) using Python's `pickle` library, providing zero-latency file storage.

### Hybrid Retriever (`hybrid_retriever.py`)
Implements two search strategies to maximize search relevance:
1. **Semantic Search**: Computes Cosine Similarity between the query vector and all chunk embeddings.
2. **Lexical Search**: Employs Scikit-Learn's `TfidfVectorizer` to perform TF-IDF keyword searching.
3. **Reciprocal Rank Fusion (RRF)**: Fuses both rankings using RRF with a constant $k=60$. RRF scores prioritize chunks that rank high in either keyword or semantic dimensions.

### Generator (`generator.py`)
Controls conversational state and generation:
1. **Query Rewriter**: Translates pronouns and shorthand statements in follow-up queries using the last 3 conversational turns into a self-contained query.
2. **Citation Injection**: Builds prompts that strictly bind context snippets and force citation output formats (e.g. `[Document.pdf (Page 5)]`).
3. **Hallucination Guardrails**: Prompts are structured to enforce the LLM to output "I'm sorry, but I couldn't find the answer..." if the retrieved context is insufficient.
4. **Local Fallback Mode**: If no API keys are provided, it operates on a fallback context viewer mode displaying raw TF-IDF retrieved passages directly in the UI.

---

## 3. Data Flow

### Ingestion Flow
1. User uploads a document (`PDF`, `DOCX`, `TXT`, `MD`) via the UI.
2. The file is saved to `/uploads` and read by the document parser.
3. The parser extracts raw text along with page/section numbers.
4. Text is chunked with a configured overlap.
5. If API keys are loaded, dense embedding vectors are created via Google's `text-embedding-004` (or OpenAI's `text-embedding-3-small`).
6. Chunks and embeddings are saved in the database, and the TF-IDF vectorizer is re-fit on all corpus chunks.

### Question-Answering Flow
1. User submits a natural language question.
2. If chat history is present, the LLM rewrites the query for self-contained context.
3. Dense embeddings are generated for the search query.
4. The hybrid retriever executes Cosine Similarity on dense vectors and TF-IDF search on keyword matrices.
5. Search rankings are merged using RRF, yielding the top-K chunks.
6. The prompt is assembled using system guidelines, retrieved context, and the rewritten question.
7. The LLM generates a cited answer.
8. The UI renders the answer and extracts citations into clickable reference cards.

---

## 4. Scalability Considerations
While the current configuration is optimal for up to a few thousand enterprise documents, scaling to millions of documents requires several structural changes:

1. **Vector Storage**: Replace the pickle-based vector store with a production-grade vector database such as **Qdrant**, **Milvus**, or **pgvector (PostgreSQL)** to support millions of vectors, HNSW index partitioning, and asynchronous commits.
2. **Asynchronous Ingestion**: Offload document parsing and embedding generation to an asynchronous job queue (e.g. **Celery** with **Redis** or RabbitMQ) so that large file uploads do not block the web API.
3. **Parsing Speed**: Utilize parallel CPU workers for parsing large volumes of PDF/Word documents, and cache parsed document segments.
4. **Keyword Searching**: Swap out scikit-learn's TF-IDF for a dedicated inverted index engine like **Elasticsearch** or **Apache Solr** to perform robust BM25 keyword matching at scale.
5. **Caching**: Implement semantic caching (e.g. GPTCache) to store and instantly retrieve identical or highly similar user queries and answers, saving LLM execution fees and lowering latency.
