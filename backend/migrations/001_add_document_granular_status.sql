-- Migration: Add granular status tracking to documents table
-- Date: 2025-10-18
-- Description: Adds separate status fields for table extraction and RAG indexing

-- Add new columns for granular status tracking
ALTER TABLE documents
ADD COLUMN IF NOT EXISTS table_extraction_status VARCHAR(50) DEFAULT 'pending',
ADD COLUMN IF NOT EXISTS table_extraction_count INTEGER DEFAULT 0,
ADD COLUMN IF NOT EXISTS rag_indexing_status VARCHAR(50) DEFAULT 'pending',
ADD COLUMN IF NOT EXISTS rag_track_id VARCHAR(255),
ADD COLUMN IF NOT EXISTS rag_chunks_count INTEGER DEFAULT 0,
ADD COLUMN IF NOT EXISTS processing_stats JSON;

-- Update existing documents to have default values
UPDATE documents
SET
    table_extraction_status = CASE
        WHEN parsing_status = 'completed' THEN 'completed'
        WHEN parsing_status = 'failed' THEN 'failed'
        ELSE 'pending'
    END,
    rag_indexing_status = CASE
        WHEN parsing_status = 'completed' THEN 'completed'
        WHEN parsing_status = 'failed' THEN 'failed'
        ELSE 'pending'
    END
WHERE table_extraction_status IS NULL OR rag_indexing_status IS NULL;

-- Create indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_documents_table_extraction_status
ON documents(table_extraction_status);

CREATE INDEX IF NOT EXISTS idx_documents_rag_indexing_status
ON documents(rag_indexing_status);

CREATE INDEX IF NOT EXISTS idx_documents_rag_track_id
ON documents(rag_track_id);

-- Add comment to table
COMMENT ON COLUMN documents.table_extraction_status IS 'Status of table extraction: pending, processing, completed, failed';
COMMENT ON COLUMN documents.table_extraction_count IS 'Number of transactions extracted from tables';
COMMENT ON COLUMN documents.rag_indexing_status IS 'Status of RAG indexing: pending, processing, completed, failed';
COMMENT ON COLUMN documents.rag_track_id IS 'LightRAG upload tracking ID';
COMMENT ON COLUMN documents.rag_chunks_count IS 'Number of chunks indexed in LightRAG';
COMMENT ON COLUMN documents.processing_stats IS 'JSON stats: total_pages, tables_found, parser_used, errors';
