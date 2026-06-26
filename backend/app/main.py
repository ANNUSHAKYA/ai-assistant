import shutil
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List

from .config import settings
from .document_parser import parse_document
from .chunker import chunk_document
from .vector_store import VectorStore
from .hybrid_retriever import HybridRetriever
from .generator import Generator

app = FastAPI(title=settings.PROJECT_NAME)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Core Instances
vector_store = VectorStore(settings.DB_PATH)
retriever = HybridRetriever(vector_store)
generator = Generator()

# Request Models
class AskRequest(BaseModel):
    question: str
    history: Optional[List[dict]] = []

class SettingsUpdateRequest(BaseModel):
    gemini_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None

# API Routes
@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "provider": generator.provider,
        "gemini_active": generator.gemini_client is not None,
        "openai_active": generator.openai_client is not None,
        "documents_count": len(vector_store.data["files"])
    }

@app.get("/api/settings")
def get_settings():
    return {
        "provider": generator.provider,
        "gemini_api_key_set": bool(settings.GEMINI_API_KEY),
        "openai_api_key_set": bool(settings.OPENAI_API_KEY)
    }

@app.post("/api/settings")
def update_settings(req: SettingsUpdateRequest):
    if req.gemini_api_key is not None:
        settings.GEMINI_API_KEY = req.gemini_api_key
        # Write back to .env if needed
        os_env_str = f"GEMINI_API_KEY={req.gemini_api_key}\n"
    else:
        os_env_str = ""
        
    if req.openai_api_key is not None:
        settings.OPENAI_API_KEY = req.openai_api_key
        os_env_str += f"OPENAI_API_KEY={req.openai_api_key}\n"

    # Save to .env file in backend directory
    env_file = settings.BASE_DIR / ".env"
    with open(env_file, "w") as f:
        f.write(os_env_str)

    # Re-initialize LLM clients
    generator.initialize_clients()
    return {
        "status": "success",
        "provider": generator.provider,
        "gemini_api_key_set": bool(settings.GEMINI_API_KEY),
        "openai_api_key_set": bool(settings.OPENAI_API_KEY)
    }

@app.get("/api/documents")
def list_documents():
    return vector_store.get_all_documents()

@app.delete("/api/documents/{source_name}")
def delete_document(source_name: str):
    success = vector_store.remove_document(source_name)
    if not success:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # Update TF-IDF lexical indices
    retriever.update_lexical_index()
    return {"status": "success", "message": f"Deleted document '{source_name}'"}

@app.delete("/api/documents")
def clear_all_documents():
    vector_store.clear()
    retriever.update_lexical_index()
    return {"status": "success", "message": "All documents deleted from index"}

@app.post("/api/upload")
async def upload_document(
    file: UploadFile = File(...),
    chunk_size: int = Form(settings.DEFAULT_CHUNK_SIZE),
    chunk_overlap: int = Form(settings.DEFAULT_CHUNK_OVERLAP)
):
    # Create target paths
    target_path = settings.UPLOAD_DIR / file.filename
    with open(target_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
        
    try:
        # 1. Parse document
        parsed_pages = parse_document(target_path)
        if not parsed_pages:
            raise HTTPException(status_code=400, detail="Failed to extract text from document")
            
        file_hash = parsed_pages[0]["metadata"]["file_hash"]
        
        # Check if already indexed
        if vector_store.is_file_ingested(file.filename, file_hash):
            return {
                "status": "ignored",
                "message": f"Document '{file.filename}' is already ingested with the same content.",
                "chunks_count": len(vector_store.data["files"][file.filename]["chunk_ids"])
            }
            
        # If document already exists but has different hash, remove old first
        if file.filename in vector_store.data["files"]:
            vector_store.remove_document(file.filename)
            
        # 2. Chunk text
        chunks = chunk_document(parsed_pages, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        
        # 3. Generate embeddings (if API clients are configured)
        embeddings = None
        if generator.provider != "local":
            texts = [c["text"] for c in chunks]
            embeddings = generator.get_embeddings_batch(texts)
            
        # 4. Add to Vector Store
        vector_store.add_chunks(chunks, embeddings)
        
        # 5. Refresh lexical indexing
        retriever.update_lexical_index()
        
        return {
            "status": "success",
            "filename": file.filename,
            "chunks_count": len(chunks),
            "pages_count": len(parsed_pages)
        }
    except Exception as e:
        # Remove uploaded file on error
        if target_path.exists():
            target_path.unlink()
        raise HTTPException(status_code=500, detail=f"Indexing failed: {str(e)}")

@app.post("/api/ask")
def ask_question(req: AskRequest):
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")
        
    # 1. Query rewriting using conversation memory
    search_query = generator.rewrite_query(question, req.history)
    
    # 2. Embedding generation for query (only if dense search is active)
    query_embedding = None
    if generator.provider != "local":
        query_embedding = generator.get_embedding(search_query)
        
    # 3. Retrieve documents
    retrieved_chunks = retriever.retrieve(
        query=search_query,
        query_embedding=query_embedding,
        top_k=settings.DEFAULT_TOP_K
    )
    
    # 4. Generate Answer
    answer, sources, confidence = generator.generate_answer(
        query=question,
        chunks=retrieved_chunks,
        history=req.history
    )
    
    return {
        "answer": answer,
        "sources": sources,
        "confidence": confidence,
        "search_query": search_query
    }
