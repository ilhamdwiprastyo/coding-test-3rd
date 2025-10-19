"""
Document API endpoints
"""
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, BackgroundTasks, Request
from sqlalchemy.orm import Session
from typing import List
import os
import shutil
from datetime import datetime
from app.db.session import get_db
from app.models.document import Document
from app.schemas.document import (
    Document as DocumentSchema,
    DocumentUploadResponse,
    DocumentStatus
)
from app.services.document_processor import DocumentProcessor
from app.core.config import settings
from app.core.auth import get_current_user
from app.core.rate_limit import user_limiter

router = APIRouter()


@router.post("/upload", response_model=DocumentUploadResponse)
@user_limiter.limit("10/hour")
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    fund_id: int = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Upload and process a PDF document"""

    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)

    if file_size > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File size exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE} bytes"
        )

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_{file.filename}"
    file_path = os.path.join(settings.UPLOAD_DIR, filename)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    document = Document(
        fund_id=fund_id,
        file_name=file.filename,
        file_path=file_path,
        parsing_status="pending",
        uploaded_by=current_user["user_id"]
    )
    db.add(document)
    db.commit()
    db.refresh(document)

    background_tasks.add_task(
        process_document_task,
        document.id,
        file_path,
        fund_id or 1
    )

    return DocumentUploadResponse(
        document_id=document.id,
        task_id=None,
        status="pending",
        message="Document uploaded successfully. Processing started."
    )


async def process_document_task(document_id: int, file_path: str, fund_id: int):
    """
    Background task to process document with improved pipeline.

    Improvements:
    - Parallel table extraction and RAG indexing
    - Granular status tracking
    - Verified LightRAG upload
    - Transactional integrity
    """
    from app.db.session import SessionLocal

    db = SessionLocal()

    try:
        processor = DocumentProcessor(db)

        # Process document (handles all status updates internally)
        stats = await processor.process_pdf(
            file_path=file_path,
            fund_id=fund_id,
            document_id=document_id
        )

        print(f"[DocumentTask] Processing completed: {stats}")

    except Exception as e:
        print(f"[DocumentTask] Processing failed: {e}")
        # Error status is already set by processor
    finally:
        db.close()


@router.get("/{document_id}/status", response_model=DocumentStatus)
async def get_document_status(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Get document parsing status with granular tracking.

    Returns detailed status for both table extraction and RAG indexing.
    """
    document = db.query(Document).filter(Document.id == document_id).first()

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    return DocumentStatus(
        document_id=document.id,
        status=document.parsing_status,
        error_message=document.error_message,
        table_extraction_status=document.table_extraction_status,
        table_extraction_count=document.table_extraction_count,
        rag_indexing_status=document.rag_indexing_status,
        rag_track_id=document.rag_track_id,
        rag_chunks_count=document.rag_chunks_count
    )


@router.get("/{document_id}", response_model=DocumentSchema)
async def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Get document details"""
    document = db.query(Document).filter(Document.id == document_id).first()

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    return document


@router.get("/", response_model=List[DocumentSchema])
async def list_documents(
    fund_id: int = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """List all documents"""
    query = db.query(Document)

    if fund_id:
        query = query.filter(Document.fund_id == fund_id)

    documents = query.offset(skip).limit(limit).all()
    return documents


@router.delete("/{document_id}")
async def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Delete a document"""
    document = db.query(Document).filter(Document.id == document_id).first()

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    if document.file_path and os.path.exists(document.file_path):
        os.remove(document.file_path)

    db.delete(document)
    db.commit()

    return {"message": "Document deleted successfully"}
