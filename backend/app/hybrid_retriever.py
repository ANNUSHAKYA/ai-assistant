import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from .vector_store import VectorStore

class HybridRetriever:
    def __init__(self, vector_store: VectorStore):
        self.vector_store = vector_store
        self.tfidf_vectorizer = None
        self.tfidf_matrix = None
        self.chunk_ids_mapping = []
        self.update_lexical_index()

    def update_lexical_index(self):
        """Fit TF-IDF on all currently stored text chunks."""
        chunks = self.vector_store.data["chunks"]
        if not chunks:
            self.tfidf_vectorizer = None
            self.tfidf_matrix = None
            self.chunk_ids_mapping = []
            return

        self.chunk_ids_mapping = list(chunks.keys())
        texts = [chunks[cid]["text"] for cid in self.chunk_ids_mapping]
        
        # Initialize and fit TF-IDF vectorizer
        self.tfidf_vectorizer = TfidfVectorizer(
            stop_words='english',
            token_pattern=r'(?u)\b\w\w+\b',
            ngram_range=(1, 2)
        )
        try:
            self.tfidf_matrix = self.tfidf_vectorizer.fit_transform(texts)
        except ValueError:
            # If vocabulary is empty (e.g. only stop words or tiny content)
            self.tfidf_vectorizer = None
            self.tfidf_matrix = None
            self.chunk_ids_mapping = []

    def lexical_search(self, query: str, top_k: int = 10) -> list[dict]:
        """Perform TF-IDF keyword search."""
        if self.tfidf_vectorizer is None or self.tfidf_matrix is None or not self.chunk_ids_mapping:
            return []

        try:
            query_vector = self.tfidf_vectorizer.transform([query])
            # Cosine similarity between query and all chunks
            similarities = cosine_similarity(query_vector, self.tfidf_matrix).flatten()
            
            # Get top indices
            top_indices = np.argsort(similarities)[::-1][:top_k]
            
            results = []
            for idx in top_indices:
                score = similarities[idx]
                if score <= 0:
                    continue  # Ignore zero match items
                cid = self.chunk_ids_mapping[idx]
                chunk_data = self.vector_store.data["chunks"][cid]
                results.append({
                    "chunk_id": cid,
                    "text": chunk_data["text"],
                    "metadata": chunk_data["metadata"],
                    "score": float(score)
                })
            return results
        except Exception as e:
            print(f"Error during TF-IDF search: {e}")
            return []

    def retrieve(self, query: str, query_embedding: np.ndarray = None, top_k: int = 5) -> list[dict]:
        """
        Perform hybrid search using Reciprocal Rank Fusion (RRF).
        If query_embedding is none, performs lexical search only.
        """
        # 1. Fetch lexical results (up to top 20 to fuse)
        lexical_results = self.lexical_search(query, top_k=20)
        
        # 2. Fetch semantic results
        semantic_results = []
        if query_embedding is not None and self.vector_store.data["embeddings"]:
            semantic_results = self.vector_store.similarity_search(query_embedding, top_k=20)

        # If both are empty, return nothing
        if not lexical_results and not semantic_results:
            return []

        # If one is empty, return the other (filtered to top_k)
        if not semantic_results:
            return lexical_results[:top_k]
        if not lexical_results:
            return semantic_results[:top_k]

        # 3. Reciprocal Rank Fusion (RRF)
        # RRF Score = Sum_m (1 / (60 + rank_m))
        rrf_scores = {}
        rrf_k = 60
        
        # Process semantic ranks
        for rank, res in enumerate(semantic_results):
            cid = res["chunk_id"]
            rrf_scores[cid] = {
                "chunk_id": cid,
                "text": res["text"],
                "metadata": res["metadata"],
                "semantic_score": res["score"],
                "lexical_score": 0.0,
                "rrf_score": 1.0 / (rrf_k + rank + 1)
            }

        # Process lexical ranks
        for rank, res in enumerate(lexical_results):
            cid = res["chunk_id"]
            if cid in rrf_scores:
                rrf_scores[cid]["rrf_score"] += 1.0 / (rrf_k + rank + 1)
                rrf_scores[cid]["lexical_score"] = res["score"]
            else:
                rrf_scores[cid] = {
                    "chunk_id": cid,
                    "text": res["text"],
                    "metadata": res["metadata"],
                    "semantic_score": 0.0,
                    "lexical_score": res["score"],
                    "rrf_score": 1.0 / (rrf_k + rank + 1)
                }

        # Sort by RRF score descending
        sorted_chunks = sorted(rrf_scores.values(), key=lambda x: x["rrf_score"], reverse=True)
        
        # Format output list
        final_results = []
        for item in sorted_chunks[:top_k]:
            # Normalize confidence indicator based on semantic and lexical inputs
            confidence = max(item["semantic_score"], item["lexical_score"])
            # Fallback if somehow scores are zero
            if confidence == 0:
                confidence = 0.5
                
            final_results.append({
                "chunk_id": item["chunk_id"],
                "text": item["text"],
                "metadata": item["metadata"],
                "rrf_score": item["rrf_score"],
                "confidence": confidence
            })
            
        return final_results
