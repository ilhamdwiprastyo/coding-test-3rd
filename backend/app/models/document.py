"""
Document database model
"""
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base import Base


class Document(Base):
    """
    Document model with granular processing status tracking.

    Status flow:
    1. Upload: status='pending'
    2. Table extraction: table_extraction_status='processing' -> 'completed'/'failed'
    3. RAG indexing: rag_indexing_status='processing' -> 'completed'/'failed'
    4. Overall: status='completed'/'partial'/'failed'
    """

    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    fund_id = Column(Integer, ForeignKey("funds.id"))
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(500))
    upload_date = Column(DateTime, default=datetime.utcnow)
    uploaded_by = Column(String(255))

    # Overall processing status
    parsing_status = Column(String(50), default="pending")
    # Values: pending | processing | completed | partial | failed

    # Granular status tracking
    table_extraction_status = Column(String(50), default="pending")
    table_extraction_count = Column(Integer, default=0)

    rag_indexing_status = Column(String(50), default="pending")
    rag_track_id = Column(String(255))
    rag_chunks_count = Column(Integer, default=0)

    # Error tracking
    error_message = Column(Text)

    # Processing metadata
    processing_stats = Column(JSON)
    # Example: {"total_pages": 10, "tables_found": 3, "parser_used": "pdfplumber"}

    fund = relationship("Fund", back_populates="documents")
