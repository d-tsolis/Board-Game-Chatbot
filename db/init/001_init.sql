-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Documents table: stores metadata about source documents
CREATE TABLE IF NOT EXISTS documents (
    doc_id text PRIMARY KEY,
    game text NOT NULL,
    source_type text NOT NULL,
    source_name text NOT NULL,
    version text NULL,
    lang text NULL,
    meta jsonb NOT NULL DEFAULT '{}'::jsonb
);

-- Chunks table: stores document chunks with embeddings
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id text PRIMARY KEY,
    doc_id text NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    game text NOT NULL,
    entity_type text NOT NULL,
    scope_key text NULL,
    page int NULL,
    chunk_index int NULL,
    content text NOT NULL,
    embedding vector(384),
    meta jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz DEFAULT now()
);

-- Indexes for efficient querying

-- Foreign key index for chunks -> documents relationship
CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks(doc_id);

-- Index for filtering documents by game
CREATE INDEX IF NOT EXISTS idx_documents_game ON documents(game);

-- Composite index for filtering chunks by game, entity_type, and scope_key
CREATE INDEX IF NOT EXISTS idx_chunks_game_entity_scope ON chunks(game, entity_type, scope_key);

-- GIN indexes for JSONB metadata queries
CREATE INDEX IF NOT EXISTS idx_chunks_meta_gin ON chunks USING gin(meta);
CREATE INDEX IF NOT EXISTS idx_documents_meta_gin ON documents USING gin(meta);

-- HNSW index for vector similarity search (cosine distance)
CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);

