import os
import sys
import json
from pathlib import Path

# Add backend directory to path so we can import app modules
backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.append(str(backend_dir))

from app.document_parser import parse_document
from app.chunker import chunk_document
from app.vector_store import VectorStore
from app.hybrid_retriever import HybridRetriever
from app.generator import Generator

def main():
    print("=" * 60)
    print("RAG SYSTEM EVALUATION HARNESS")
    print("=" * 60)
    
    # 1. Initialize Components
    data_dir = Path(__file__).resolve().parent.parent / "data"
    temp_db_path = Path(__file__).resolve().parent / "eval_vector_store.pkl"
    
    # Reinitialize a fresh database for evaluation
    if temp_db_path.exists():
        temp_db_path.unlink()
        
    print("\n[1/4] Initializing temporary vector store and models...")
    vector_store = VectorStore(temp_db_path)
    generator = Generator()
    
    # 2. Ingest Sample Documents
    print("\n[2/4] Ingesting sample documents from data/ directory...")
    sample_files = list(data_dir.glob("*.*"))
    if not sample_files:
        print("Error: No sample documents found in data/. Please run sample data generation first.")
        sys.exit(1)
        
    for file_path in sample_files:
        if file_path.suffix.lower() not in [".txt", ".md", ".pdf", ".docx"]:
            continue
        print(f"  - Parsing and indexing: {file_path.name}")
        pages = parse_document(file_path)
        chunks = chunk_document(pages, chunk_size=600, chunk_overlap=150)
        
        # Generate embeddings if not in local mode
        embeddings = None
        if generator.provider != "local":
            texts = [c["text"] for c in chunks]
            embeddings = generator.get_embeddings_batch(texts)
            
        vector_store.add_chunks(chunks, embeddings)
        
    # Rebuild hybrid retriever index
    retriever = HybridRetriever(vector_store)
    
    # 3. Load Ground Truth
    gt_path = Path(__file__).resolve().parent / "ground_truth.json"
    with open(gt_path, "r") as f:
        ground_truth = json.load(f)
        
    print(f"\n[3/4] Loaded {len(ground_truth)} evaluation test cases.")
    print(f"      Active Generator Provider: {generator.provider.upper()}")
    
    # 4. Run Evaluation
    print("\n[4/4] Executing test queries...")
    print("-" * 110)
    print(f"{'ID':<3} | {'Topic':<16} | {'Question':<50} | {'Expected Source':<22} | {'Hit?':<5} | {'Rank':<4}")
    print("-" * 110)
    
    hits = 0
    results_report = []
    
    for case in ground_truth:
        q_id = case["id"]
        question = case["question"]
        expected = case["expected_document"]
        topic = case["topic"]
        
        # Generate query embedding if needed
        query_embedding = None
        if generator.provider != "local":
            query_embedding = generator.get_embedding(question)
            
        # Retrieve chunks
        retrieved_chunks = retriever.retrieve(
            query=question,
            query_embedding=query_embedding,
            top_k=5
        )
        
        # Check for expected document in results
        hit = False
        hit_rank = -1
        for idx, chunk in enumerate(retrieved_chunks):
            source_name = chunk["metadata"].get("source_name", "")
            if source_name == expected:
                hit = True
                hit_rank = idx + 1
                break
                
        if hit:
            hits += 1
            hit_str = "YES"
        else:
            hit_str = "NO"
            
        rank_str = str(hit_rank) if hit_rank != -1 else "N/A"
        
        # Shorten question for display
        display_q = question[:47] + "..." if len(question) > 50 else question
        
        print(f"{q_id:<3} | {topic:<16} | {display_q:<50} | {expected:<22} | {hit_str:<5} | {rank_str:<4}")
        
        # If we have an LLM provider, test answer quality for the first 3 questions
        answer_preview = ""
        if generator.provider != "local" and q_id <= 3:
            ans, _, conf = generator.generate_answer(question, retrieved_chunks)
            answer_preview = ans[:120].replace("\n", " ") + "..."
            results_report.append({
                "id": q_id,
                "question": question,
                "expected": expected,
                "retrieved": hit,
                "rank": hit_rank,
                "answer": ans
            })
            
    print("-" * 110)
    
    # Calculate recall metric
    hit_rate = (hits / len(ground_truth)) * 100
    print(f"\nOVERALL RETRIEVAL RECALL (Hit@5): {hit_rate:.1f}% ({hits}/{len(ground_truth)})")
    
    # Print answer previews if generated
    if results_report:
        print("\n" + "=" * 60)
        print("SAMPLE GENERATED ANSWERS & CITATIONS")
        print("=" * 60)
        for res in results_report:
            print(f"\nQ: {res['question']}")
            print(f"A: {res['answer']}")
            print("-" * 40)
            
    # Clean up temp database
    if temp_db_path.exists():
        temp_db_path.unlink()
        
    print("\nEvaluation completed successfully.")
    print("=" * 60)

if __name__ == "__main__":
    main()
