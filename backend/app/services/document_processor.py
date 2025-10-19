from typing import Dict, List, Any, Optional, Tuple
import asyncio
import pdfplumber
from sqlalchemy.orm import Session
from app.core.config import settings
from app.services.table_parser import TableParser
from app.services.lightrag_verifier import LightRAGVerifier
from app.models.document import Document

try:
    from docling.document_converter import DocumentConverter
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    DOCLING_AVAILABLE = True
except ImportError:
    DOCLING_AVAILABLE = False

class DocumentProcessor:
    def __init__(self, db: Session):
        self.db = db
        self.table_parser = TableParser(db)
        self.lightrag_verifier = LightRAGVerifier()

    async def process_pdf(
        self,
        file_path: str,
        fund_id: int,
        document_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Process PDF with parallel table extraction and RAG indexing.

        Improvements:
        - Parallel processing (asyncio.gather)
        - Transactional integrity for table storage
        - Verified LightRAG upload with polling
        - Granular document status updates
        - Retry mechanisms
        """
        stats = {
            "total_pages": 0,
            "tables_found": 0,
            "transactions_created": 0,
            "parser_used": "unknown",
            "table_extraction_status": "pending",
            "rag_indexing_status": "pending",
            "rag_track_id": None,
            "rag_chunks_count": 0,
            "errors": []
        }

        try:
            # Update document status to processing
            if document_id:
                self._update_document_status(document_id, parsing_status="processing")

            # Step 1: Extract tables and text from PDF
            tables, file_name = await self._extract_tables(file_path, fund_id, stats)

            # Step 2: Process in parallel with error isolation
            tasks = [
                self._store_tables_transactional(tables, fund_id, stats),
                self._upload_to_lightrag_verified(file_path, fund_id, file_name, stats)
            ]

            # Execute in parallel, capture exceptions
            results = await asyncio.gather(*tasks, return_exceptions=True)

            table_result, rag_result = results

            # Check results
            table_success = not isinstance(table_result, Exception)
            rag_success = not isinstance(rag_result, Exception)

            if isinstance(table_result, Exception):
                stats["errors"].append(f"Table storage: {str(table_result)}")
                stats["table_extraction_status"] = "failed"
            else:
                stats["table_extraction_status"] = "completed"

            if isinstance(rag_result, Exception):
                stats["errors"].append(f"RAG indexing: {str(rag_result)}")
                stats["rag_indexing_status"] = "failed"
            else:
                stats["rag_indexing_status"] = "completed"

            # Determine overall status
            if table_success and rag_success:
                overall_status = "completed"
            elif table_success or rag_success:
                overall_status = "partial"
            else:
                overall_status = "failed"

            # Update document with final status
            if document_id:
                self._update_document_final_status(document_id, stats, overall_status)

            return stats

        except Exception as e:
            stats["errors"].append(f"PDF processing failed: {str(e)}")
            if document_id:
                self._update_document_status(
                    document_id,
                    parsing_status="failed",
                    error_message=str(e)
                )
            raise

    async def _extract_tables(
        self,
        file_path: str,
        fund_id: int,
        stats: Dict[str, Any]
    ) -> Tuple[List[Tuple[List[List[str]], int]], str]:
        """
        Extract tables from PDF without storing them.

        Returns:
            Tuple of (tables_with_pages, file_name)
            tables_with_pages: List[(table_data, page_num), ...]
        """
        file_name = file_path.split("/")[-1]

        if DOCLING_AVAILABLE:
            tables = await self._extract_with_docling(file_path, stats)
        else:
            tables = await self._extract_with_pdfplumber(file_path, stats)

        return tables, file_name

    async def _extract_with_docling(
        self,
        file_path: str,
        stats: Dict[str, Any]
    ) -> List[Tuple[List[List[str]], int]]:
        """Extract tables using Docling."""
        stats["parser_used"] = "docling"
        tables_with_pages = []

        try:
            pipeline_options = PdfPipelineOptions()
            pipeline_options.do_table_structure = True
            pipeline_options.do_ocr = False

            converter = DocumentConverter(
                format_options={InputFormat.PDF: pipeline_options}
            )

            result = converter.convert(file_path)
            doc = result.document

            if hasattr(doc, 'pages'):
                stats["total_pages"] = len(doc.pages)

            if hasattr(doc, 'tables') and doc.tables:
                stats["tables_found"] = len(doc.tables)

                for table in doc.tables:
                    table_data = self._docling_table_to_list(table)
                    page_num = getattr(table, 'page', 1)
                    tables_with_pages.append((table_data, page_num))

            return tables_with_pages

        except Exception as e:
            stats["errors"].append(f"Docling extraction failed: {str(e)}, falling back to pdfplumber")
            return await self._extract_with_pdfplumber(file_path, stats)

    async def _extract_with_pdfplumber(
        self,
        file_path: str,
        stats: Dict[str, Any]
    ) -> List[Tuple[List[List[str]], int]]:
        """Extract tables using pdfplumber."""
        stats["parser_used"] = "pdfplumber"
        tables_with_pages = []

        with pdfplumber.open(file_path) as pdf:
            stats["total_pages"] = len(pdf.pages)

            for page_num, page in enumerate(pdf.pages, 1):
                tables = page.extract_tables()

                if tables:
                    stats["tables_found"] += len(tables)
                    for table in tables:
                        tables_with_pages.append((table, page_num))

        return tables_with_pages

    async def _store_tables_transactional(
        self,
        tables_with_pages: List[Tuple[List[List[str]], int]],
        fund_id: int,
        stats: Dict[str, Any]
    ) -> None:
        """
        Store tables in database with transactional integrity.

        If any table fails, all are rolled back.
        """
        if not tables_with_pages:
            return

        try:
            for table_data, page_num in tables_with_pages:
                transactions = await self.table_parser.parse_and_store_table(
                    table_data,
                    fund_id,
                    page_num
                )
                stats["transactions_created"] += transactions

            self.db.commit()
            print(f"[TableStorage] Stored {stats['transactions_created']} transactions from {len(tables_with_pages)} tables")

        except Exception as e:
            self.db.rollback()
            print(f"[TableStorage] Failed, rolling back: {e}")
            raise

    async def _upload_to_lightrag_verified(
        self,
        file_path: str,
        fund_id: int,
        file_name: str,
        stats: Dict[str, Any]
    ) -> None:
        """
        Upload document to LightRAG with verification polling.

        Waits until LightRAG confirms processing completed.
        """
        try:
            metadata = {
                "fund_id": fund_id,
                "file_name": file_name,
                "total_pages": stats["total_pages"]
            }

            result = await self.lightrag_verifier.upload_and_verify(
                file_path=file_path,
                metadata=metadata,
                max_retries=3
            )

            if result["status"] == "success":
                stats["rag_track_id"] = result["track_id"]
                stats["rag_chunks_count"] = result["chunks_count"]
                print(f"[LightRAG] Upload verified: {result['track_id']}, {result['chunks_count']} chunks")
            else:
                raise Exception(result["error"])

        except Exception as e:
            print(f"[LightRAG] Upload failed: {e}")
            raise

    def _update_document_status(
        self,
        document_id: int,
        parsing_status: Optional[str] = None,
        table_extraction_status: Optional[str] = None,
        rag_indexing_status: Optional[str] = None,
        error_message: Optional[str] = None
    ) -> None:
        """Update document status fields."""
        doc = self.db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            return

        if parsing_status:
            doc.parsing_status = parsing_status
        if table_extraction_status:
            doc.table_extraction_status = table_extraction_status
        if rag_indexing_status:
            doc.rag_indexing_status = rag_indexing_status
        if error_message:
            doc.error_message = error_message

        self.db.commit()

    def _update_document_final_status(
        self,
        document_id: int,
        stats: Dict[str, Any],
        overall_status: str
    ) -> None:
        """Update document with final processing results."""
        doc = self.db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            return

        doc.parsing_status = overall_status
        doc.table_extraction_status = stats["table_extraction_status"]
        doc.table_extraction_count = stats["transactions_created"]
        doc.rag_indexing_status = stats["rag_indexing_status"]
        doc.rag_track_id = stats.get("rag_track_id")
        doc.rag_chunks_count = stats.get("rag_chunks_count", 0)

        doc.processing_stats = {
            "total_pages": stats["total_pages"],
            "tables_found": stats["tables_found"],
            "parser_used": stats["parser_used"],
            "errors": stats["errors"]
        }

        if stats["errors"]:
            doc.error_message = "; ".join(stats["errors"])

        self.db.commit()

    async def _process_with_docling(
        self,
        file_path: str,
        fund_id: int,
        stats: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Process PDF using Docling for better table extraction"""
        stats["parser_used"] = "docling"

        try:
            pipeline_options = PdfPipelineOptions()
            pipeline_options.do_table_structure = True
            pipeline_options.do_ocr = False

            converter = DocumentConverter(
                format_options={
                    InputFormat.PDF: pipeline_options
                }
            )

            result = converter.convert(file_path)
            doc = result.document

            if hasattr(doc, 'pages'):
                stats["total_pages"] = len(doc.pages)

            if hasattr(doc, 'tables') and doc.tables:
                stats["tables_found"] = len(doc.tables)

                for idx, table in enumerate(doc.tables):
                    try:
                        table_data = self._docling_table_to_list(table)

                        page_num = getattr(table, 'page', 1)

                        transactions = await self.table_parser.parse_and_store_table(
                            table_data,
                            fund_id,
                            page_num
                        )
                        stats["transactions_created"] += transactions
                    except Exception as e:
                        stats["errors"].append(f"Table {idx}: {str(e)}")

            return stats

        except Exception as e:
            stats["errors"].append(f"Docling processing failed: {str(e)}, falling back to pdfplumber")
            return await self._process_with_pdfplumber(file_path, fund_id, stats)

    async def _process_with_pdfplumber(
        self,
        file_path: str,
        fund_id: int,
        stats: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Fallback: Process PDF using pdfplumber"""
        stats["parser_used"] = "pdfplumber"

        with pdfplumber.open(file_path) as pdf:
            stats["total_pages"] = len(pdf.pages)

            for page_num, page in enumerate(pdf.pages, 1):
                tables = page.extract_tables()

                if tables:
                    stats["tables_found"] += len(tables)

                    for table in tables:
                        try:
                            transactions = await self.table_parser.parse_and_store_table(
                                table,
                                fund_id,
                                page_num
                            )
                            stats["transactions_created"] += transactions
                        except Exception as e:
                            stats["errors"].append(f"Page {page_num}: {str(e)}")

        return stats

    def _docling_table_to_list(self, table) -> List[List[str]]:
        """Convert Docling table object to list of lists"""
        result = []

        if hasattr(table, 'data') and isinstance(table.data, list):
            return table.data

        if hasattr(table, 'grid'):
            for row in table.grid:
                result.append([str(cell) for cell in row])
            return result

        if hasattr(table, 'to_dict'):
            table_dict = table.to_dict()
            if 'data' in table_dict:
                return table_dict['data']

        return []

    async def process_document(self, file_path: str, document_id: int, fund_id: int) -> Dict[str, Any]:
        return await self.process_pdf(file_path, fund_id, document_id)
