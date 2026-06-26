import pickle
from pathlib import Path
import numpy as np

class VectorStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        # Internal store structure:
        # {
        #   "chunks": {chunk_id: {"text": str, "metadata": dict}},
        #   "embeddings": {chunk_id: np.ndarray},
        #   "files": {source_name: {"file_hash": str, "chunk_ids": list}}
        # }
        self.data = {
            "chunks": {},
            "embeddings": {},
            "files": {}
        }
        self.load()

    def load(self):
        """Load database from disk."""
        if self.db_path.exists():
            try:
                with open(self.db_path, "rb") as f:
                    self.data = pickle.load(f)
                # Verify structure
                if "chunks" not in self.data or "embeddings" not in self.data or "files" not in self.data:
                    raise ValueError("Invalid database format")
            except Exception as e:
                print(f"Error loading vector store: {e}. Reinitializing database.")
                self.clear()
        else:
            self.clear()

    def save(self):
        """Save database to disk."""
        # Ensure directories exist
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.db_path, "wb") as f:
            pickle.dump(self.data, f)

    def clear(self):
        """Clear all entries in the database."""
        self.data = {
            "chunks": {},
            "embeddings": {},
            "files": {}
        }
        self.save()

    def add_chunks(self, chunks: list[dict], embeddings: list[np.ndarray] = None):
        """
        Add chunks and optional embeddings.
        Each chunk: {"chunk_id": str, "text": str, "metadata": dict}
        Embeddings: list of numpy arrays corresponding to the chunks
        """
        if embeddings and len(chunks) != len(embeddings):
            raise ValueError("Size of chunks and embeddings must match")

        for idx, chunk in enumerate(chunks):
            cid = chunk["chunk_id"]
            text = chunk["text"]
            meta = chunk["metadata"]
            source = meta.get("source_name", "unknown")
            file_hash = meta.get("file_hash", "")

            # Store chunk
            self.data["chunks"][cid] = {
                "text": text,
                "metadata": meta
            }

            # Store embedding if provided
            if embeddings is not None:
                self.data["embeddings"][cid] = np.array(embeddings[idx], dtype=np.float32)

            # Store file associations
            if source not in self.data["files"]:
                self.data["files"][source] = {
                    "file_hash": file_hash,
                    "chunk_ids": []
                }
            if cid not in self.data["files"][source]["chunk_ids"]:
                self.data["files"][source]["chunk_ids"].append(cid)

        self.save()

    def remove_document(self, source_name: str):
        """Remove a document and its chunks from the store."""
        if source_name not in self.data["files"]:
            return False

        chunk_ids = self.data["files"][source_name]["chunk_ids"]
        for cid in chunk_ids:
            self.data["chunks"].pop(cid, None)
            self.data["embeddings"].pop(cid, None)

        self.data["files"].pop(source_name, None)
        self.save()
        return True

    def get_all_documents(self) -> list[dict]:
        """List all ingested documents with stats."""
        docs = []
        for name, info in self.data["files"].items():
            chunk_ids = info["chunk_ids"]
            # Find total pages or sections from chunk metadata
            pages = set()
            sections = set()
            for cid in chunk_ids:
                meta = self.data["chunks"][cid]["metadata"]
                if "page" in meta:
                    pages.add(meta["page"])
                if "section" in meta:
                    sections.add(meta["section"])
            
            docs.append({
                "source_name": name,
                "file_hash": info["file_hash"],
                "chunks_count": len(chunk_ids),
                "pages_count": len(pages) if pages else 1,
                "sections_count": len(sections) if sections else 0,
                "file_type": name.split(".")[-1] if "." in name else "unknown"
            })
        return docs

    def similarity_search(self, query_embedding: np.ndarray, top_k: int = 5) -> list[dict]:
        """Perform cosine similarity search against stored embeddings."""
        if not self.data["embeddings"]:
            return []

        cids = list(self.data["embeddings"].keys())
        # Convert all embeddings to matrix [N, D]
        matrix = np.vstack([self.data["embeddings"][cid] for cid in cids])
        
        # Normalize vectors for cosine similarity
        q_norm = np.linalg.norm(query_embedding)
        if q_norm == 0:
            return []
        
        matrix_norms = np.linalg.norm(matrix, axis=1)
        matrix_norms[matrix_norms == 0] = 1e-10  # Avoid division by zero
        
        # Dot product
        scores = np.dot(matrix, query_embedding) / (matrix_norms * q_norm)
        
        # Get top indices
        top_indices = np.argsort(scores)[::-1][:top_k]
        
        results = []
        for idx in top_indices:
            cid = cids[idx]
            results.append({
                "chunk_id": cid,
                "text": self.data["chunks"][cid]["text"],
                "metadata": self.data["chunks"][cid]["metadata"],
                "score": float(scores[idx])
            })
        return results

    def is_file_ingested(self, source_name: str, file_hash: str) -> bool:
        """Check if file with exact hash is already ingested."""
        if source_name in self.data["files"]:
            return self.data["files"][source_name]["file_hash"] == file_hash
        return False
