"""
LightRAG verification service with polling and retry logic.

Ensures documents are successfully indexed before marking as completed.
"""
import asyncio
import time
from typing import Optional, Dict, Any
import httpx
from app.core.config import settings


class LightRAGVerifier:
    """
    Verify LightRAG document processing with status polling.

    Usage:
        verifier = LightRAGVerifier()
        result = await verifier.upload_and_verify(file_path, metadata)
    """

    def __init__(self, api_url: str = None, timeout: int = 180):
        self.api_url = api_url or settings.LIGHTRAG_API_URL
        self.timeout = timeout
        self.poll_interval = 3  # seconds

    async def upload_and_verify(
        self,
        file_path: str,
        metadata: Dict[str, Any],
        max_retries: int = 3
    ) -> Dict[str, Any]:
        """
        Upload document to LightRAG and verify processing completed.

        Args:
            file_path: Absolute path to PDF file
            metadata: Document metadata (fund_id, etc.)
            max_retries: Maximum upload retry attempts

        Returns:
            {
                "status": "success" | "failed",
                "track_id": "upload_xxx",
                "chunks_count": 2,
                "error": None | "error message"
            }

        Raises:
            Exception: If upload fails after retries or processing fails
        """
        # Step 1: Upload with retry
        track_id = await self._upload_with_retry(file_path, metadata, max_retries)

        if not track_id:
            return {
                "status": "failed",
                "track_id": None,
                "chunks_count": 0,
                "error": "Upload failed after retries"
            }

        # Step 2: Poll for completion
        result = await self._poll_processing_status(track_id)

        return result

    async def _upload_with_retry(
        self,
        file_path: str,
        metadata: Dict[str, Any],
        max_retries: int
    ) -> Optional[str]:
        """Upload file with exponential backoff retry."""

        for attempt in range(max_retries):
            try:
                async with httpx.AsyncClient(timeout=120.0) as client:
                    with open(file_path, "rb") as f:
                        files = {
                            "file": (file_path.split("/")[-1], f, "application/pdf")
                        }
                        data = {
                            "description": f"Fund {metadata.get('fund_id')} - {metadata.get('file_name', 'Document')}"
                        }

                        response = await client.post(
                            f"{self.api_url}/documents/upload",
                            files=files,
                            data=data
                        )

                        response.raise_for_status()
                        result = response.json()

                        track_id = result.get("track_id")
                        if track_id:
                            print(f"[LightRAG] Upload successful: {track_id}")
                            return track_id
                        else:
                            print(f"[LightRAG] No track_id in response: {result}")

            except Exception as e:
                print(f"[LightRAG] Upload attempt {attempt + 1}/{max_retries} failed: {e}")

                if attempt == max_retries - 1:
                    # Last attempt, give up
                    return None

                # Exponential backoff: 2s, 4s, 8s
                await asyncio.sleep(2 ** attempt)

        return None

    async def _poll_processing_status(
        self,
        track_id: str
    ) -> Dict[str, Any]:
        """
        Poll LightRAG for document processing status.

        Returns when status is 'processed' or 'failed', or timeout.
        """
        start_time = time.time()

        while time.time() - start_time < self.timeout:
            try:
                status_info = await self._check_status(track_id)

                if status_info["status"] == "processed":
                    print(f"[LightRAG] Document processed successfully: {track_id}")
                    return {
                        "status": "success",
                        "track_id": track_id,
                        "chunks_count": status_info.get("chunks_count", 0),
                        "error": None
                    }

                elif status_info["status"] == "failed":
                    error_msg = status_info.get("error_msg", "Unknown error")
                    print(f"[LightRAG] Document processing failed: {error_msg}")
                    return {
                        "status": "failed",
                        "track_id": track_id,
                        "chunks_count": 0,
                        "error": error_msg
                    }

                elif status_info["status"] in ["pending", "processing"]:
                    # Still processing, wait and retry
                    print(f"[LightRAG] Document {status_info['status']}, waiting...")
                    await asyncio.sleep(self.poll_interval)
                    continue

                else:
                    # Unknown status
                    print(f"[LightRAG] Unknown status: {status_info['status']}")
                    await asyncio.sleep(self.poll_interval)

            except Exception as e:
                print(f"[LightRAG] Error checking status: {e}")
                await asyncio.sleep(self.poll_interval)

        # Timeout
        print(f"[LightRAG] Processing timeout after {self.timeout}s for {track_id}")
        return {
            "status": "failed",
            "track_id": track_id,
            "chunks_count": 0,
            "error": f"Processing timeout after {self.timeout}s"
        }

    async def _check_status(self, track_id: str) -> Dict[str, Any]:
        """
        Query LightRAG API for document status.

        Returns:
            {
                "status": "pending" | "processing" | "processed" | "failed",
                "chunks_count": int,
                "error_msg": str | None
            }
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{self.api_url}/documents/track_status/{track_id}"
            )

            response.raise_for_status()
            data = response.json()

            # Handle empty documents array (usually means duplicate or no processing)
            documents = data.get("documents", [])
            total_count = data.get("total_count", 0)

            if not documents and total_count == 0:
                # Empty response means duplicate document or already processed
                print(f"[LightRAG] No documents found for {track_id}, likely duplicate")
                return {
                    "status": "processed",  # Treat as already processed
                    "chunks_count": 0,
                    "error_msg": "Document already indexed (duplicate)"
                }

            if not documents:
                return {"status": "unknown", "chunks_count": 0, "error_msg": None}

            doc = data["documents"][0]

            return {
                "status": doc.get("status", "unknown"),
                "chunks_count": doc.get("chunks_count", 0),
                "error_msg": doc.get("error_msg")
            }

    async def verify_existing_document(self, track_id: str) -> Dict[str, Any]:
        """
        Verify status of already uploaded document.

        Useful for checking documents that were uploaded but not verified.
        """
        return await self._poll_processing_status(track_id)
