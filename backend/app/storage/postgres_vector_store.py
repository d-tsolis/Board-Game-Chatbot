"""PostgreSQL + pgvector implementation of VectorStore interface."""

import json
from typing import List, Dict, Any

import psycopg
from psycopg.rows import dict_row

from backend.app.settings import DATABASE_URL
from backend.app.storage.vector_store import VectorStore, RetrievedChunk


class PostgresVectorStore(VectorStore):
    """PostgreSQL + pgvector-based implementation of VectorStore."""
    
    def __init__(self, database_url: str | None = None):
        """
        Initialize PostgreSQL vector store.
        
        Args:
            database_url: Optional database URL (defaults to DATABASE_URL from settings)
        """
        self.database_url = database_url or DATABASE_URL
    
    def _get_connection(self):
        """Get a database connection with dict_row factory."""
        return psycopg.connect(self.database_url, row_factory=dict_row)
    
    def query(
        self,
        query_embedding: List[float],
        n_results: int,
        game: str | None = None
    ) -> List[RetrievedChunk]:
        """
        Query PostgreSQL for similar chunks using cosine similarity.
        
        Args:
            query_embedding: The query embedding vector (384 dimensions)
            n_results: Number of results to return
            game: Optional game filter
            
        Returns:
            List of RetrievedChunk objects ordered by relevance (cosine distance)
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                # Build WHERE clause for filters
                where_conditions = []
                
                if game:
                    where_conditions.append("c.game = %s")
                
                where_clause = ""
                if where_conditions:
                    where_clause = "WHERE " + " AND ".join(where_conditions)
                
                # Query using cosine distance
                # pgvector's <=> operator returns cosine distance
                # Format embedding as PostgreSQL array string for vector type
                # pgvector accepts array format: [1,2,3] or {1,2,3}
                embedding_array_str = "[" + ",".join(map(str, query_embedding)) + "]"
                
                query = f"""
                    SELECT 
                        c.chunk_id,
                        c.content as text,
                        c.game,
                        c.entity_type,
                        c.scope_key,
                        c.page,
                        c.chunk_index,
                        c.meta as chunk_meta,
                        d.source_type,
                        d.source_name,
                        d.version,
                        d.lang,
                        d.meta as doc_meta,
                        c.embedding <=> %s::vector as cosine_distance
                    FROM chunks c
                    JOIN documents d ON c.doc_id = d.doc_id
                    {where_clause}
                    ORDER BY c.embedding <=> %s::vector
                    LIMIT %s
                """
                # Parameters must match SQL placeholders in order:
                # $1: embedding (for cosine_distance calculation)
                # $2: game (if WHERE clause present)
                # $3: embedding (for ORDER BY)
                # $4: limit
                params = [embedding_array_str]
                if game:
                    params.append(game)
                params.append(embedding_array_str)
                params.append(n_results)
                
                cur.execute(query, params)
                rows = cur.fetchall()
                
                # Build RetrievedChunk objects
                chunks = []
                for row in rows:
                    # Reconstruct metadata dict
                    metadata = {
                        "game": row["game"],
                        "source_type": row["source_type"],
                        "source_name": row["source_name"],
                    }
                    
                    # Add optional fields if present
                    if row["entity_type"]:
                        metadata["entity_type"] = row["entity_type"]
                    if row["scope_key"]:
                        metadata["scope_key"] = row["scope_key"]
                    if row["page"] is not None:
                        metadata["page"] = row["page"]
                    if row["chunk_index"] is not None:
                        metadata["chunk_index"] = row["chunk_index"]
                    if row["version"]:
                        metadata["version"] = row["version"]
                    if row["lang"]:
                        metadata["lang"] = row["lang"]
                    
                    # Merge chunk and document meta JSONB fields
                    if row["chunk_meta"]:
                        metadata.update(row["chunk_meta"])
                    if row["doc_meta"]:
                        metadata.update(row["doc_meta"])
                    
                    # Use cosine_distance (0 = identical, 1 = orthogonal)
                    # Convert to float if it's a Decimal or other numeric type
                    distance = float(row["cosine_distance"]) if row["cosine_distance"] is not None else None
                    
                    chunks.append(
                        RetrievedChunk(
                            text=row["text"],
                            chunk_id=row["chunk_id"],
                            metadata=metadata,
                            distance=distance
                        )
                    )
                
                return chunks
    
    def get_by_metadata(
        self,
        *,
        game: str,
        where: Dict[str, Any],
        limit: int
    ) -> List[RetrievedChunk]:
        """
        Query PostgreSQL by metadata filters (no embedding similarity).
        
        Metadata filtering rules:
        - where['source_type'] -> documents.source_type = %s
        - where['entity_type'] -> chunks.entity_type = %s
        - where['scope_key'] -> chunks.scope_key = %s
        - where['game'] (if present) -> chunks.game = %s (overrides game parameter)
        - any other keys -> chunks.meta JSONB contains (c.meta @> %s::jsonb)
        
        Args:
            game: Game identifier to filter by (used if 'game' not in where)
            where: Dictionary of metadata filters (e.g., {"source_type": "umdb", "entity_type": "card"})
            limit: Maximum number of results to return
            
        Returns:
            List of RetrievedChunk objects matching the metadata filters
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                # Build WHERE clause
                where_conditions = []
                params = []
                
                # Handle game filter: use where['game'] if present, otherwise use game parameter
                game_filter = where.get("game", game)
                where_conditions.append("c.game = %s")
                params.append(game_filter)
                
                # Map metadata filters to database columns
                # Direct column mappings for specific fields
                column_map = {
                    "entity_type": "c.entity_type",
                    "scope_key": "c.scope_key",
                    "source_type": "d.source_type",
                    "source_name": "d.source_name",
                }
                
                # Process where clause filters
                for key, value in where.items():
                    # Skip 'game' as it's already handled above
                    if key == "game":
                        continue
                    
                    if key in column_map:
                        # Direct column mapping
                        where_conditions.append(f"{column_map[key]} = %s")
                        params.append(value)
                    elif key == "deck_slug":
                        # Special handling for deck_slug: check if value is in deck_slugs array
                        # c.meta->'deck_slugs' @> %s::jsonb where %s is ["deck_slug"]
                        where_conditions.append("c.meta->'deck_slugs' @> %s::jsonb")
                        params.append(json.dumps([value]))
                    else:
                        # JSONB meta filter: c.meta @> %s::jsonb
                        # Create a JSON object with the key-value pair
                        meta_filter = {key: value}
                        where_conditions.append("c.meta @> %s::jsonb")
                        params.append(json.dumps(meta_filter))
                
                where_clause = "WHERE " + " AND ".join(where_conditions)
                
                query = f"""
                    SELECT 
                        c.chunk_id,
                        c.content as text,
                        c.game,
                        c.entity_type,
                        c.scope_key,
                        c.page,
                        c.chunk_index,
                        c.meta as chunk_meta,
                        d.source_type,
                        d.source_name,
                        d.version,
                        d.lang,
                        d.meta as doc_meta
                    FROM chunks c
                    JOIN documents d ON c.doc_id = d.doc_id
                    {where_clause}
                    LIMIT %s
                """
                params.append(limit)
                
                cur.execute(query, params)
                rows = cur.fetchall()
                
                # Build RetrievedChunk objects (no distance for metadata queries)
                chunks = []
                for row in rows:
                    # Reconstruct metadata dict
                    metadata = {
                        "game": row["game"],
                        "source_type": row["source_type"],
                        "source_name": row["source_name"],
                    }
                    
                    # Add optional fields if present
                    if row["entity_type"]:
                        metadata["entity_type"] = row["entity_type"]
                    if row["scope_key"]:
                        metadata["scope_key"] = row["scope_key"]
                    if row["page"] is not None:
                        metadata["page"] = row["page"]
                    if row["chunk_index"] is not None:
                        metadata["chunk_index"] = row["chunk_index"]
                    if row["version"]:
                        metadata["version"] = row["version"]
                    if row["lang"]:
                        metadata["lang"] = row["lang"]
                    
                    # Merge chunk and document meta JSONB fields
                    if row["chunk_meta"]:
                        metadata.update(row["chunk_meta"])
                    if row["doc_meta"]:
                        metadata.update(row["doc_meta"])
                    
                    chunks.append(
                        RetrievedChunk(
                            text=row["text"],
                            chunk_id=row["chunk_id"],
                            metadata=metadata,
                            distance=None
                        )
                    )
                
                return chunks

