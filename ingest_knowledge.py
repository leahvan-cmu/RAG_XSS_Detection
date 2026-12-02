"""Local Markdown -> Chroma ingestion and retrieval smoke test."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import chromadb
import yaml
from sentence_transformers import SentenceTransformer

BASE = Path(__file__).resolve().parent
MODEL = 'sentence-transformers/all-MiniLM-L6-v2'

def sections(text):
    """Split at headings outside fenced code; retain full heading ancestry."""
    path, body, fence = [], [], None
    for line in text.splitlines(keepends=True):
        marker = re.match(r'^\s{0,3}(`{3,}|~{3,})(.*)$', line.rstrip())
        if marker:
            run, rest = marker.groups()
            if fence is None:
                fence = run
            elif run[0] == fence[0] and len(run) >= len(fence) and not rest.strip():
                fence = None
        heading = re.match(r'^(#{1,6})\s+(.+?)\s*$', line) if fence is None else None
        if heading:
            if ''.join(body).strip():
                yield ' > '.join(t for _, t in path), ''.join(body).strip()
            depth, title = len(heading[1]), heading[2]
            path = [(d, t) for d, t in path if d < depth] + [(depth, title)]
            body = []
        else:
            body.append(line)
    if ''.join(body).strip():
        yield ' > '.join(t for _, t in path), ''.join(body).strip()

def windows(text, tokenizer):
    # Source-character slicing preserves original payload spelling and spacing.
    offsets = tokenizer(text, add_special_tokens=False,
                        return_offsets_mapping=True)['offset_mapping']
    for start in range(0, len(offsets), 180):
        end = min(start + 220, len(offsets))
        piece = text[offsets[start][0]:offsets[end-1][1]]
        if len(tokenizer(piece)['input_ids']) > 256:
            raise ValueError('Unexpected token overflow; reduce window size.')
        yield piece
        if end == len(offsets):
            break

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--knowledge', type=Path, default=BASE / 'knowledge')
    parser.add_argument('--db', type=Path, default=BASE / 'chroma_db')
    parser.add_argument('--collection', default='xsstreme_knowledge')
    parser.add_argument('--query', help='Search existing index instead of ingesting')
    args = parser.parse_args()
    model = SentenceTransformer(MODEL, device='cpu')
    client = chromadb.PersistentClient(path=str(args.db.resolve()))
    if args.query:
        collection = client.get_collection(args.collection, embedding_function=None)
        if collection.metadata.get('embedding_model') != MODEL:
            raise ValueError('Index uses a different embedding model.')
        if not collection.count():
            raise SystemExit('Collection is empty. Ingest first.')
        result = collection.query(
            query_embeddings=model.encode([args.query], normalize_embeddings=True).tolist(),
            n_results=min(5, collection.count()), include=['documents', 'metadatas'])
        seen = set()
        for chunk_id, text, meta in zip(result['ids'][0], result['documents'][0], result['metadatas'][0]):
            parent = (meta['source_file'], meta['section_index'])
            if parent in seen:
                continue
            seen.add(parent)
            print(f"\n[{chunk_id}] {meta['source_file']} | {meta['section']}\n{text}")
        return
    files = sorted(args.knowledge.glob('*.md'))
    if not files:
        raise SystemExit(f'No Markdown files found in {args.knowledge.resolve()}')
    ids, docs, metas, inputs = [], [], [], []
    for file in files:
        raw = file.read_text(encoding='utf-8-sig')
        header = re.match(r'\A---\s*\n(.*?)\n---\s*\n', raw, re.S)
        metadata = yaml.safe_load(header[1]) if header else {}
        metadata = metadata or {}
        metadata = {str(k): str(v) for k, v in metadata.items() if v is not None}
        body = raw[header.end():] if header else raw
        count = 0
        for section_index, (title, text) in enumerate(sections(body)):
            parent_text = title + '\n\n' + text
            for part, window in enumerate(windows(parent_text, model.tokenizer)):
                chunk_id = hashlib.sha256(f'{file.name}:{section_index}:{part}:{parent_text}'.encode()).hexdigest()
                ids.append(chunk_id)
                # Embed short windows but return full sections to preserve code context.
                inputs.append(window)
                docs.append(parent_text)
                metas.append({**metadata, 'source_file': file.name, 'section': title,
                              'section_index': section_index, 'window_index': part,
                              'file_sha256': hashlib.sha256(raw.encode()).hexdigest()})
                count += 1
        print(f'{file.name}: {count} embedding windows')
    if not ids:
        raise SystemExit('No text found; existing index unchanged.')
    collection = client.get_or_create_collection(
        args.collection, embedding_function=None,
        metadata={'embedding_model': MODEL, 'hnsw:space': 'cosine'})
    if collection.metadata.get('embedding_model') != MODEL:
        raise ValueError('Use a new collection name for a different embedding model.')
    previous = set(collection.get(include=[])['ids'])
    for start in range(0, len(ids), 32):
        end = start + 32
        vectors = model.encode(inputs[start:end], normalize_embeddings=True).tolist()
        collection.upsert(ids=ids[start:end], documents=docs[start:end],
                          metadatas=metas[start:end], embeddings=vectors)
    # Remove outdated records only after all current records were successfully stored.
    stale = list(previous - set(ids))
    for start in range(0, len(stale), 500):
        collection.delete(ids=stale[start:start+500])
    print(f'Indexed {len(files)} files / {collection.count()} windows at {args.db.resolve()}')
    print(f'Removed {len(stale)} outdated windows. Ingestion complete.')

if __name__ == '__main__':
    main()
