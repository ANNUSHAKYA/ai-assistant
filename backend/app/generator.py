import os
import json
from typing import Optional, Tuple, List
import numpy as np

# Try importing SDKs safely
try:
    from google import genai
    from google.genai import errors as gemini_errors
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

from .config import settings

class Generator:
    def __init__(self):
        self.provider = settings.default_provider
        self.gemini_client = None
        self.openai_client = None
        self.initialize_clients()

    def initialize_clients(self):
        """Initialize LLM API clients based on settings and availability."""
        # 1. Google Gemini
        if settings.GEMINI_API_KEY and GEMINI_AVAILABLE:
            try:
                self.gemini_client = genai.Client(api_key=settings.GEMINI_API_KEY)
                print("Gemini API client initialized successfully.")
            except Exception as e:
                print(f"Failed to initialize Gemini client: {e}")
                
        # 2. OpenAI
        if settings.OPENAI_API_KEY and OPENAI_AVAILABLE:
            try:
                self.openai_client = OpenAI(api_key=settings.OPENAI_API_KEY)
                print("OpenAI API client initialized successfully.")
            except Exception as e:
                print(f"Failed to initialize OpenAI client: {e}")

        # Re-evaluate provider based on actual client success
        if self.gemini_client:
            self.provider = "gemini"
        elif self.openai_client:
            self.provider = "openai"
        else:
            self.provider = "local"
            print("No LLM API keys provided. Running in LOCAL fallback mode.")

    def get_embedding(self, text: str) -> Optional[np.ndarray]:
        """Generate embedding vector for text using the active provider."""
        if not text:
            return None

        # 1. Gemini Embedding
        if self.provider == "gemini" and self.gemini_client:
            try:
                # gemini-embedding-2 is the standard Google embedding model supported by this key
                response = self.gemini_client.models.embed_content(
                    model="gemini-embedding-2",
                    contents=text
                )
                # Handle single or batch results
                if hasattr(response, 'embedding'):
                    return np.array(response.embedding.values, dtype=np.float32)
                elif hasattr(response, 'embeddings') and len(response.embeddings) > 0:
                    return np.array(response.embeddings[0].values, dtype=np.float32)
            except Exception as e:
                print(f"Gemini embedding error: {e}. Attempting OpenAI fallback...")
                
        # 2. OpenAI Embedding
        if (self.provider == "openai" or self.openai_client) and self.openai_client:
            try:
                response = self.openai_client.embeddings.create(
                    model="text-embedding-3-small",
                    input=text
                )
                return np.array(response.data[0].embedding, dtype=np.float32)
            except Exception as e:
                print(f"OpenAI embedding error: {e}")

        # 3. Local Mode: Cannot generate dense embeddings without API key.
        # Fall back to None; retrieval will use TF-IDF.
        return None

    def get_embeddings_batch(self, texts: list[str]) -> list[np.ndarray]:
        """Batch embedding generation for faster document ingestion."""
        if not texts:
            return []

        embeddings = []
        
        # 1. Gemini batch
        if self.provider == "gemini" and self.gemini_client:
            try:
                results = []
                for text in texts:
                    emb = self.get_embedding(text)
                    if emb is not None:
                        results.append(emb)
                    else:
                        results.append(np.zeros(3072, dtype=np.float32))
                return results
            except Exception as e:
                print(f"Gemini batch embedding error: {e}, falling back to single queries...")

        # 2. OpenAI batch
        if (self.provider == "openai" or self.openai_client) and self.openai_client:
            try:
                response = self.openai_client.embeddings.create(
                    model="text-embedding-3-small",
                    input=texts
                )
                return [np.array(data.embedding, dtype=np.float32) for data in response.data]
            except Exception as e:
                print(f"OpenAI batch embedding error: {e}")

        # 3. Fallback: single queries
        for text in texts:
            emb = self.get_embedding(text)
            if emb is not None:
                embeddings.append(emb)
            else:
                # If local fallback, we represent with dummy zero arrays
                embeddings.append(np.zeros(1536, dtype=np.float32))
                
        return embeddings

    def rewrite_query(self, query: str, history: list[dict]) -> str:
        """
        Rewrite query for conversational context.
        Uses conversation memory to rephrase the question to be self-contained.
        """
        if not history:
            return query

        # Format history
        history_str = ""
        for msg in history[-4:]:  # last 4 messages
            role = "User" if msg["role"] == "user" else "Assistant"
            history_str += f"{role}: {msg['content']}\n"

        prompt = f"""Given the following conversation history and a follow-up question, rewrite the follow-up question to be a self-contained query that includes all necessary context (e.g. replacing pronouns with the subject they refer to).
Do NOT answer the question. Only output the rewritten question.

Conversation History:
{history_str}
Follow-up Question: {query}
Rewritten Question:"""

        # Call LLM
        if self.provider == "gemini" and self.gemini_client:
            try:
                response = self.gemini_client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt
                )
                rewritten = response.text.strip()
                if rewritten:
                    return rewritten
            except Exception:
                pass
        elif self.provider == "openai" and self.openai_client:
            try:
                response = self.openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.0
                )
                rewritten = response.choices[0].message.content.strip()
                if rewritten:
                    return rewritten
            except Exception:
                pass

        return query

    def generate_answer(self, query: str, chunks: list[dict], history: list[dict] = None) -> Tuple[str, list[dict], float]:
        """
        Construct prompt, run retrieval augmented generation, and cite sources.
        Returns: Tuple[Answer Text, Citation Source List, Confidence Score]
        """
        # If no chunks were retrieved
        if not chunks:
            return (
                "I'm sorry, but I couldn't find any documents in the knowledge base to answer your question.",
                [],
                0.0
            )

        # 1. Compile context and citations map
        context_str = ""
        sources = []
        seen_sources = set()
        
        for idx, chunk in enumerate(chunks):
            text = chunk["text"]
            meta = chunk["metadata"]
            source_name = meta.get("source_name", "Unknown Document")
            
            # Format label (e.g. "HR_Policy.pdf Page 12" or "Technical_Guide.docx Section Introduction")
            page = meta.get("page")
            section = meta.get("section")
            
            ref_label = source_name
            if page:
                ref_label += f" (Page {page})"
            elif section:
                ref_label += f" (Section: {section})"

            context_str += f"--- CONTEXT SNIPPET {idx+1} [{ref_label}] ---\n{text}\n\n"
            
            # Create citation details
            cit_key = f"{source_name}_{page or section}"
            if cit_key not in seen_sources:
                seen_sources.add(cit_key)
                sources.append({
                    "document": source_name,
                    "page": page,
                    "section": section,
                    "ref_label": ref_label,
                    "snippet": text[:150] + "..." if len(text) > 150 else text
                })

        # Calculate average retrieval confidence
        avg_confidence = float(np.mean([c.get("confidence", 0.5) for c in chunks]))

        # 2. Local Fallback Mode
        if self.provider == "local":
            local_ans = "### Local Context Viewer (API Key Missing)\n\n" \
                        "You are currently running in **Local Fallback Mode** (no API keys provided).\n" \
                        "Here are the top relevant snippets retrieved using keyword matching (TF-IDF):\n\n"
            for idx, src in enumerate(sources):
                local_ans += f"**{idx+1}. {src['ref_label']}**\n> {src['snippet']}\n\n"
            local_ans += "Please insert your `GEMINI_API_KEY` or `OPENAI_API_KEY` in settings to enable full LLM answers."
            return local_ans, sources, avg_confidence

        # 3. Compile prompt & chat history
        system_prompt = """You are the Enterprise Knowledge Assistant.
Your task is to answer user questions using ONLY the provided context snippets.
Strictly adhere to the following rules:
1. Base your answer only on the provided context snippets. Do NOT assume, extrapolate or use external facts.
2. If the context does not contain the answer, say exactly: "I'm sorry, but I couldn't find the answer to your question in the provided documentation."
3. Cite your sources directly. For every factual claim, append the source label in square brackets, e.g., "The refund window is 30 days [Customer_Policy.pdf (Page 5)]."
4. Keep the response concise, accurate, and professional.
"""

        messages = [
            {"role": "system", "content": system_prompt}
        ]

        # Add history if present
        if history:
            for msg in history[-6:]:  # Keep last 3 turns
                messages.append({"role": msg["role"], "content": msg["content"]})

        user_content = f"CONTEXT:\n{context_str}\n\nQUESTION: {query}\nANSWER:"
        messages.append({"role": "user", "content": user_content})

        # 4. Generate response from LLM
        answer = ""
        try:
            if self.provider == "gemini" and self.gemini_client:
                # Structure for Gemini
                contents = []
                # Map system instruction
                sys_instruction = system_prompt
                
                # Format history for Gemini
                gemini_contents = []
                if history:
                    for msg in history[-6:]:
                        role = "user" if msg["role"] == "user" else "model"
                        gemini_contents.append(
                            genai.types.Content(
                                role=role,
                                parts=[genai.types.Part.from_text(text=msg["content"])]
                            )
                        )
                gemini_contents.append(
                    genai.types.Content(
                        role="user",
                        parts=[genai.types.Part.from_text(text=user_content)]
                    )
                )

                response = self.gemini_client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=gemini_contents,
                    config=genai.types.GenerateContentConfig(
                        system_instruction=sys_instruction,
                        temperature=0.0
                    )
                )
                answer = response.text.strip()

            elif self.provider == "openai" and self.openai_client:
                # Open AI chat completion
                response = self.openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=messages,
                    temperature=0.0
                )
                answer = response.choices[0].message.content.strip()

        except Exception as e:
            print(f"LLM Generation Error: {e}")
            answer = f"Error generating answer using LLM: {str(e)}.\n\nRetrieved Context:\n"
            for src in sources:
                answer += f"- {src['ref_label']}\n"
            return answer, sources, avg_confidence

        # 5. Hallucination prevention double-check
        # If model hallucinated and returned nothing or ignored instructions
        if not answer:
            answer = "I'm sorry, but I couldn't find the answer to your question in the provided documentation."

        return answer, sources, avg_confidence
