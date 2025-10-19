from typing import Optional
import httpx
from agno.tools import Toolkit
from app.core.config import settings


class LightRAGTools(Toolkit):
    """
    Optimized LightRAG toolkit with intelligent mode selection and retry logic.

    Improvements:
    - Auto-selects optimal search mode based on query
    - Dynamic top_k based on query complexity
    - Fund filtering support
    - Retry with fallback on low-quality results
    """

    def __init__(self):
        super().__init__(name="lightrag_tools")
        self.api_url = settings.LIGHTRAG_API_URL
        self.register(self.search_documents)
        self.register(self.add_document)

    async def search_documents(
        self,
        query: str,
        fund_id: Optional[int] = None,
        mode: str = "auto"
    ) -> str:
        """
        Search fund documents with optimized parameters.

        Use this tool for:
        - Definitions: "What does DPI mean?"
        - Explanations: "Explain IRR calculation"
        - Concepts: "What is Paid-In Capital?"

        Args:
            query: User's question
            fund_id: Filter by specific fund (recommended)
            mode: 'auto' (recommended), 'local', 'global', 'hybrid', or 'mix'

        Returns:
            Relevant information with source citations
        """
        try:
            # Auto-select optimal mode
            if mode == "auto":
                mode = self._select_optimal_mode(query)

            # Auto-select optimal top_k
            top_k = self._select_optimal_top_k(query)

            # Execute search
            result = await self._execute_search(
                query=query,
                mode=mode,
                top_k=top_k,
                fund_id=fund_id
            )

            # Check result quality
            if self._is_low_quality(result):
                # Retry with more comprehensive mode
                print(f"[LightRAG] Low quality result, retrying with mix mode")
                result = await self._execute_search(
                    query=query,
                    mode="mix",
                    top_k=10,
                    fund_id=fund_id
                )

            return self._format_response(result)

        except Exception as e:
            return f"Error searching documents: {str(e)}"

    async def _execute_search(
        self,
        query: str,
        mode: str,
        top_k: int,
        fund_id: Optional[int] = None
    ) -> dict:
        """Execute search with specified parameters."""
        async with httpx.AsyncClient() as client:
            payload = {
                "query": query,
                "mode": mode,
                "top_k": top_k,
                "only_need_context": False
            }

            # Note: LightRAG API might not support fund_id filtering directly
            # If needed, filter in post-processing
            if fund_id:
                payload["metadata_filter"] = {"fund_id": fund_id}

            response = await client.post(
                f"{self.api_url}/query",
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            return response.json()

    def _select_optimal_mode(self, query: str) -> str:
        """
        Select optimal search mode based on query characteristics.

        Improvements:
        - Better detection for "in this fund" → hybrid
        - Sub-question counting for mix mode
        - Specific fact vs concept differentiation

        Returns: 'local', 'global', 'hybrid', or 'mix'
        """
        query_lower = query.lower()
        word_count = len(query_lower.split())

        # Priority 1: Multiple sub-questions → mix mode
        sub_questions = query_lower.count("?") + query_lower.count(" and ") + query_lower.count(",")
        has_comparison = any(word in query_lower for word in ["compare", "versus", "vs", "how do they"])

        if (sub_questions >= 3 and word_count > 15) or (has_comparison and sub_questions >= 2):
            return "mix"

        # Priority 2: Fund-specific context → hybrid (not global!)
        fund_specific_indicators = [
            "in this fund", "for this fund", "this fund's",
            "our fund", "the fund", "fund specific"
        ]
        if any(ind in query_lower for ind in fund_specific_indicators):
            return "hybrid"

        # Priority 3: Specific definitions/formulas → local (fastest)
        local_indicators = [
            "what is the formula", "define ", "meaning of",
            "what does", "specific", "exactly", "precisely"
        ]
        # Short definition queries
        if any(ind in query_lower for ind in local_indicators) and word_count < 10:
            return "local"

        # Priority 4: High-level overviews → global
        global_indicators = [
            "overview", "summary", "generally", "typically",
            "in general", "broad", "overall perspective"
        ]
        # Only use global for truly high-level queries without fund context
        if any(ind in query_lower for ind in global_indicators) and word_count < 15:
            if not any(word in query_lower for word in ["this fund", "our fund", "the fund"]):
                return "global"

        # Priority 5: Very long/complex queries → mix
        if word_count > 20 or query_lower.count("?") > 1:
            return "mix"

        # Default → hybrid (balanced, works for most cases)
        return "hybrid"

    def _select_optimal_top_k(self, query: str) -> int:
        """
        Select number of results based on query complexity and intent.

        Returns: 3-10 (number of results to retrieve)
        """
        query_lower = query.lower()
        words = query.split()
        word_count = len(words)

        # High priority: Comparisons always need more results
        has_comparison = any(word in query_lower for word in ["compare", "versus", "vs", "difference between", "compared to"])
        if has_comparison:
            return 10

        # Complexity indicators
        has_multiple_questions = query_lower.count("?") > 1
        has_aggregation = any(word in query_lower for word in ["all", "total", "sum", "average"])
        has_trend = any(word in query_lower for word in ["trend", "over time", "history", "timeline", "changes"])
        has_timeframe = any(word in query_lower for word in ["period", "quarter", "year", "2024", "2023"])

        # Intent indicators - simple definition (not trend/complex explanation)
        is_simple_definition = (
            any(phrase in query_lower for phrase in ["what is", "what does", "define ", "meaning of"]) and
            word_count <= 6 and
            not has_trend
        )

        # Simple metric calculation
        is_calculation = any(word in query_lower for word in ["calculate", "compute", "current", "latest"])
        has_specific_metric = any(word in query_lower for word in ["dpi", "irr", "tvpi", "pic", "moic"])

        # Simple definitions need fewer results
        if is_simple_definition:
            return 3

        # Simple calculations with specific metrics
        if is_calculation and has_specific_metric and word_count < 8:
            return 3

        # Trend analysis needs more context
        if has_trend:
            return 7

        # Aggregation queries need medium-high results
        if has_aggregation and has_timeframe:
            return 7
        elif has_aggregation:
            return 7

        # Multiple questions or very long queries
        if has_multiple_questions or word_count > 20:
            return 10

        # Long queries need more context
        if word_count > 12:
            return 7

        # Short queries
        if word_count < 8:
            return 4

        # Default for medium queries
        return 5

    def _is_low_quality(self, result: dict) -> bool:
        """
        Check if search results are low quality.

        Returns: True if results should be retried with better mode
        """
        response = result.get("response", "")

        # No response
        if not response or response == "No results found":
            return True

        # Response too short (likely incomplete)
        if len(response) < 50:
            return True

        # No references
        if not result.get("references"):
            return True

        return False

    def _format_response(self, data: dict) -> str:
        """Format search results with citations."""
        result = data.get("response", "No results found")
        references = data.get("references", [])

        if references:
            result += "\n\n**Sources:**\n"
            for ref in references:
                file_path = ref.get('file_path', 'Unknown source')
                result += f"- {file_path}\n"

        return result

    async def add_document(
        self,
        file_path: str,
        metadata: dict
    ) -> str:
        """Upload a document file to LightRAG storage for indexing.

        This is used internally during document processing, not typically called by users.

        Args:
            file_path: Absolute path to the PDF file
            metadata: Document metadata including fund_id and doc_id

        Returns:
            Success message with tracking ID
        """
        try:
            async with httpx.AsyncClient() as client:
                with open(file_path, "rb") as f:
                    files = {"file": (file_path.split("/")[-1], f, "application/pdf")}
                    data = {
                        "description": f"Fund {metadata.get('fund_id')} - Document {metadata.get('doc_id')}"
                    }
                    response = await client.post(
                        f"{self.api_url}/documents/upload",
                        files=files,
                        data=data,
                        timeout=120.0
                    )
                    response.raise_for_status()
                    result = response.json()
                    return f"Document uploaded successfully. Track ID: {result.get('track_id', 'N/A')}"
        except Exception as e:
            return f"Error uploading document: {str(e)}"
