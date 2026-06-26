import hashlib

class Chunker:
    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 100):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = ["\n\n", "\n", ". ", " ", ""]

    def split_text(self, text: str) -> list[str]:
        """Split text recursively using standard separators."""
        if len(text) <= self.chunk_size:
            return [text]

        # Find the best separator
        separator = self.separators[-1]
        for sep in self.separators:
            if sep in text:
                separator = sep
                break

        # Split text by separator
        if separator:
            splits = text.split(separator)
        else:
            splits = list(text)

        chunks = []
        current_chunk = []
        current_len = 0

        for split in splits:
            split_len = len(split)
            # If a single split is larger than chunk_size, split it recursively
            if split_len > self.chunk_size:
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                    current_chunk = []
                    current_len = 0
                
                # Recursive call on the oversized split
                sub_chunks = self.split_text(split)
                chunks.extend(sub_chunks)
                continue

            # Check if adding this split exceeds chunk_size
            # (including the separator length if there are items in current_chunk)
            sep_len = len(separator) if current_chunk else 0
            if current_len + sep_len + split_len > self.chunk_size:
                # Save the current chunk
                chunks.append(separator.join(current_chunk))
                
                # Rollback for overlap
                overlap_chunk = []
                overlap_len = 0
                # Keep adding elements from the end of current_chunk until overlap limit
                for item in reversed(current_chunk):
                    item_sep_len = len(separator) if overlap_chunk else 0
                    if overlap_len + item_sep_len + len(item) <= self.chunk_overlap:
                        overlap_chunk.insert(0, item)
                        overlap_len += item_sep_len + len(item)
                    else:
                        break
                
                current_chunk = overlap_chunk
                current_len = overlap_len

            current_chunk.append(split)
            current_len += (len(separator) if len(current_chunk) > 1 else 0) + split_len

        if current_chunk:
            chunks.append(separator.join(current_chunk))

        return chunks

def chunk_document(parsed_doc: list[dict], chunk_size: int = 500, chunk_overlap: int = 100) -> list[dict]:
    """Takes a list of parsed pages/sections and returns a list of chunks with metadata."""
    chunker = Chunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks_list = []
    
    for doc in parsed_doc:
        text = doc["text"]
        meta = doc["metadata"]
        
        splits = chunker.split_text(text)
        for idx, split in enumerate(splits):
            clean_split = split.strip()
            if not clean_split:
                continue
                
            # Create a unique ID based on source, page/section, and chunk index
            source = meta.get("source_name", "unknown")
            page_or_sec = meta.get("page", meta.get("section", "doc"))
            unique_str = f"{source}_{page_or_sec}_chunk_{idx}_{clean_split[:20]}"
            chunk_id = hashlib.md5(unique_str.encode("utf-8")).hexdigest()
            
            # Combine meta with chunk-specific info
            chunk_meta = meta.copy()
            chunk_meta.update({
                "chunk_index": idx,
                "chunk_id": chunk_id
            })
            
            chunks_list.append({
                "chunk_id": chunk_id,
                "text": clean_split,
                "metadata": chunk_meta
            })
            
    return chunks_list
