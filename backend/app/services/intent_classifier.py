"""
Intent classification system for routing queries to appropriate tools.

Improves tool selection accuracy and response speed by pre-analyzing query intent.
"""
import re
from typing import Dict, Any, Optional, List
from enum import Enum


class QueryIntent(str, Enum):
    """Query intent categories."""
    CALCULATION = "calculation"      # Metric calculations (DPI, IRR, etc.)
    DEFINITION = "definition"         # Definitions and explanations
    DATA_RETRIEVAL = "data_retrieval" # Transaction data queries
    TREND_ANALYSIS = "trend_analysis" # Time series and trends
    COMPARISON = "comparison"         # Compare funds/periods
    GENERAL = "general"              # General questions


class IntentClassifier:
    """
    Classify user queries to guide tool selection.

    Usage:
        classifier = IntentClassifier()
        intent = classifier.classify("What is the current DPI?", fund_id=1)
        # Returns: {"intent": "calculation", "tool": "MetricsTools", ...}
    """

    def __init__(self):
        # Keyword patterns for each intent
        self.calculation_keywords = [
            "calculate", "what is the", "current", "total", "sum",
            "dpi", "irr", "pic", "tvpi", "rvpi", "moic",
            "paid-in capital", "return on investment"
        ]

        self.definition_keywords = [
            "what does", "what is a", "define", "definition",
            "meaning of", "explain", "what are", "describe",
            "how does", "concept of"
        ]

        self.data_keywords = [
            "show me", "list", "get all", "find", "retrieve",
            "capital calls", "distributions", "transactions",
            "in 2024", "in 2023", "last quarter", "this year",
            "recent", "latest", "history"
        ]

        self.trend_keywords = [
            "trend", "over time", "changed", "growth", "decline",
            "increasing", "decreasing", "trajectory", "progression",
            "quarter", "quarterly", "annual", "monthly"
        ]

        self.comparison_keywords = [
            "compare", "versus", "vs", "difference between",
            "better than", "worse than", "relative to",
            "benchmark", "outperform", "underperform"
        ]

    def classify(
        self,
        query: str,
        fund_id: Optional[int] = None,
        conversation_context: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Classify query intent and suggest optimal tool/parameters.

        Args:
            query: User's natural language query
            fund_id: Current fund context (if available)
            conversation_context: Previous queries in session

        Returns:
            {
                "intent": QueryIntent,
                "confidence": 0.0-1.0,
                "primary_tool": "ToolName",
                "suggested_params": {},
                "query_type": "simple" | "complex",
                "requires_context": bool
            }
        """
        query_lower = query.lower()

        # Score each intent
        scores = {
            QueryIntent.CALCULATION: self._score_calculation(query_lower),
            QueryIntent.DEFINITION: self._score_definition(query_lower),
            QueryIntent.DATA_RETRIEVAL: self._score_data_retrieval(query_lower),
            QueryIntent.TREND_ANALYSIS: self._score_trend(query_lower),
            QueryIntent.COMPARISON: self._score_comparison(query_lower)
        }

        # Get highest scoring intent
        intent = max(scores, key=scores.get)
        confidence = scores[intent]

        # If confidence too low, mark as general
        if confidence < 0.3:
            intent = QueryIntent.GENERAL
            confidence = 0.5

        # Determine query complexity
        query_type = self._determine_complexity(query_lower, intent)

        # Build result
        result = {
            "intent": intent,
            "confidence": confidence,
            "primary_tool": self._get_primary_tool(intent),
            "suggested_params": self._extract_parameters(query_lower, intent, fund_id),
            "query_type": query_type,
            "requires_context": self._requires_context(query_lower),
            "fund_id": fund_id
        }

        return result

    def _score_calculation(self, query: str) -> float:
        """Score likelihood of calculation intent."""
        score = 0.0

        # Direct metric mentions
        if any(metric in query for metric in ["dpi", "irr", "pic", "tvpi", "rvpi"]):
            score += 0.6

        # Calculation verbs
        if any(kw in query for kw in ["calculate", "what is the", "current"]):
            score += 0.3

        # Numeric questions
        if any(kw in query for kw in ["total", "sum", "amount"]):
            score += 0.2

        return min(score, 1.0)

    def _score_definition(self, query: str) -> float:
        """Score likelihood of definition intent."""
        score = 0.0

        # Definition patterns
        if re.search(r'what (does|is a|are|is the meaning)', query):
            score += 0.7

        if any(kw in query for kw in ["define", "explain", "meaning", "concept"]):
            score += 0.4

        # Question marks without numbers (definitions don't usually have numbers)
        if '?' in query and not re.search(r'\d', query):
            score += 0.2

        return min(score, 1.0)

    def _score_data_retrieval(self, query: str) -> float:
        """Score likelihood of data retrieval intent."""
        score = 0.0

        # Data retrieval verbs
        if any(kw in query for kw in ["show", "list", "get", "find", "retrieve"]):
            score += 0.5

        # Specific data types
        if any(kw in query for kw in ["capital call", "distribution", "transaction"]):
            score += 0.4

        # Time filters
        if re.search(r'\b(20\d{2}|last|recent|latest|this)\b', query):
            score += 0.2

        return min(score, 1.0)

    def _score_trend(self, query: str) -> float:
        """Score likelihood of trend analysis intent."""
        score = 0.0

        # Trend keywords
        if any(kw in query for kw in ["trend", "over time", "changed", "growth"]):
            score += 0.6

        # Temporal comparisons
        if any(kw in query for kw in ["quarter", "annual", "monthly", "yearly"]):
            score += 0.3

        # Change indicators
        if any(kw in query for kw in ["increasing", "decreasing", "progression"]):
            score += 0.2

        return min(score, 1.0)

    def _score_comparison(self, query: str) -> float:
        """Score likelihood of comparison intent."""
        score = 0.0

        # Comparison keywords
        if any(kw in query for kw in ["compare", "versus", "vs", "difference"]):
            score += 0.7

        # Relative terms
        if any(kw in query for kw in ["better", "worse", "outperform", "benchmark"]):
            score += 0.3

        return min(score, 1.0)

    def _get_primary_tool(self, intent: QueryIntent) -> str:
        """Map intent to primary tool."""
        tool_mapping = {
            QueryIntent.CALCULATION: "MetricsTools",
            QueryIntent.DEFINITION: "LightRAGTools",
            QueryIntent.DATA_RETRIEVAL: "SQLQueryTools",
            QueryIntent.TREND_ANALYSIS: "SQLQueryTools",  # Then MetricsTools
            QueryIntent.COMPARISON: "MetricsTools",
            QueryIntent.GENERAL: None
        }
        return tool_mapping.get(intent)

    def _extract_parameters(
        self,
        query: str,
        intent: QueryIntent,
        fund_id: Optional[int]
    ) -> Dict[str, Any]:
        """
        Extract parameters using pattern-based NER (lightweight, no external library).

        Improvements:
        - Extract fund_ids (single and multiple)
        - Extract time ranges (Q1 to Q4, Jan-Dec, 2023-2024)
        - Extract month names
        - Context-aware extraction (fund ID after "fund", "for fund")
        - Multiple entity support
        """
        params = {}
        query_lower = query.lower()

        # 1. Extract Fund IDs with context awareness
        fund_ids = self._extract_fund_ids(query, query_lower)
        if fund_ids:
            if len(fund_ids) == 1:
                params["fund_id"] = fund_ids[0]
            else:
                params["fund_ids"] = fund_ids
        elif fund_id:
            params["fund_id"] = fund_id

        # 2. Extract metric names
        for metric in ["dpi", "irr", "pic", "tvpi", "rvpi", "moic"]:
            if metric in query_lower:
                params["metric"] = metric.upper()
                break

        # 3. Extract year(s)
        years = self._extract_years(query)
        if len(years) == 1:
            params["year"] = years[0]
        elif len(years) > 1:
            params["year_range"] = {"start": years[0], "end": years[-1]}

        # 4. Extract quarter(s)
        quarters = self._extract_quarters(query, query_lower)
        if quarters:
            if len(quarters) == 1:
                params["quarter"] = quarters[0]
            else:
                params["quarter_range"] = {"start": quarters[0], "end": quarters[-1]}

        # 5. Extract month(s)
        months = self._extract_months(query, query_lower)
        if months:
            if len(months) == 1:
                params["month"] = months[0]
            else:
                params["month_range"] = {"start": months[0], "end": months[-1]}

        # 6. Extract transaction type
        if "capital call" in query_lower or "contribution" in query_lower:
            params["transaction_type"] = "capital_call"
        elif "distribution" in query_lower or "payout" in query_lower:
            params["transaction_type"] = "distribution"
        elif "adjustment" in query_lower:
            params["transaction_type"] = "adjustment"

        # 7. Extract limit/count
        limit = self._extract_limit(query, query_lower)
        if limit:
            params["limit"] = limit

        # 8. RAG mode for definitions
        if intent == QueryIntent.DEFINITION:
            params["mode"] = "hybrid"

        return params

    def _extract_fund_ids(self, query: str, query_lower: str) -> List[int]:
        """Extract fund IDs with context awareness (Pattern-based NER)"""
        fund_ids = []

        # Pattern 1: "fund 123", "for fund 456", "from fund 789"
        pattern1 = re.findall(r'(?:fund|for fund|from fund|of fund)\s+(\d+)', query_lower)
        fund_ids.extend([int(fid) for fid in pattern1])

        # Pattern 2: "fund ID 123", "fund #123"
        pattern2 = re.findall(r'fund\s*(?:id|#|number)\s*(\d+)', query_lower)
        fund_ids.extend([int(fid) for fid in pattern2])

        # Pattern 3: "compare fund 1 vs fund 2", "fund 1 and fund 2"
        if any(word in query_lower for word in ["compare", "vs", "versus", "and"]):
            pattern3 = re.findall(r'fund\s+(\d+)', query_lower)
            fund_ids.extend([int(fid) for fid in pattern3])

        # Remove duplicates while preserving order
        seen = set()
        result = []
        for fid in fund_ids:
            if fid not in seen:
                seen.add(fid)
                result.append(fid)

        return result

    def _extract_years(self, query: str) -> List[int]:
        """Extract years from query"""
        years = re.findall(r'\b(20\d{2})\b', query)
        return sorted([int(y) for y in years])

    def _extract_quarters(self, query: str, query_lower: str) -> List[int]:
        """Extract quarters (Q1-Q4) from query"""
        quarters = []

        # Pattern 1: Q1, Q2, Q3, Q4
        pattern1 = re.findall(r'\b[Qq]([1-4])\b', query)
        quarters.extend([int(q) for q in pattern1])

        # Pattern 2: "first quarter", "second quarter"
        quarter_words = {
            "first quarter": 1, "second quarter": 2,
            "third quarter": 3, "fourth quarter": 4,
            "1st quarter": 1, "2nd quarter": 2,
            "3rd quarter": 3, "4th quarter": 4
        }
        for phrase, q in quarter_words.items():
            if phrase in query_lower and q not in quarters:
                quarters.append(q)

        return sorted(quarters)

    def _extract_months(self, query: str, query_lower: str) -> List[str]:
        """Extract month names from query"""
        months_map = {
            "january": "January", "jan": "January",
            "february": "February", "feb": "February",
            "march": "March", "mar": "March",
            "april": "April", "apr": "April",
            "may": "May",
            "june": "June", "jun": "June",
            "july": "July", "jul": "July",
            "august": "August", "aug": "August",
            "september": "September", "sep": "September", "sept": "September",
            "october": "October", "oct": "October",
            "november": "November", "nov": "November",
            "december": "December", "dec": "December"
        }

        found_months = []
        for month_key, month_name in months_map.items():
            if re.search(r'\b' + month_key + r'\b', query_lower):
                if month_name not in found_months:
                    found_months.append(month_name)

        return found_months

    def _extract_limit(self, query: str, query_lower: str) -> Optional[int]:
        """Extract limit/count from query (e.g., 'show me 10 capital calls')"""
        limit_patterns = [
            r'(?:show|get|list|fetch)\s+(?:me\s+)?(?:the\s+)?(\d+)',
            r'(?:first|last|top)\s+(\d+)',
            r'(?:limit|max)\s+(\d+)'
        ]

        for pattern in limit_patterns:
            match = re.search(pattern, query_lower)
            if match:
                return int(match.group(1))

        return None

    def _determine_complexity(self, query: str, intent: QueryIntent) -> str:
        """Determine if query is simple or complex."""

        # Complex indicators
        complex_indicators = [
            "and", "then", "also", "compare", "trend",
            "breakdown", "detailed", "comprehensive"
        ]

        if any(indicator in query for indicator in complex_indicators):
            return "complex"

        # Trend and comparison are inherently complex
        if intent in [QueryIntent.TREND_ANALYSIS, QueryIntent.COMPARISON]:
            return "complex"

        # Multiple questions
        if query.count('?') > 1:
            return "complex"

        return "simple"

    def _requires_context(self, query: str) -> bool:
        """Check if query requires conversation context."""

        context_indicators = [
            "it", "this", "that", "these", "those",
            "previous", "earlier", "above", "mentioned"
        ]

        return any(indicator in query for indicator in context_indicators)

    def get_routing_instructions(self, classification: Dict[str, Any]) -> str:
        """
        Generate routing instructions for the agent.

        Returns natural language instructions to guide tool selection.
        """
        intent = classification["intent"]
        tool = classification["primary_tool"]
        params = classification["suggested_params"]

        if intent == QueryIntent.CALCULATION:
            metric = params.get("metric", "metric")
            return f"Use {tool} to calculate {metric} for fund {params.get('fund_id', 'ID')}."

        elif intent == QueryIntent.DEFINITION:
            return f"Use {tool} to search for definitions in mode '{params.get('mode', 'hybrid')}'."

        elif intent == QueryIntent.DATA_RETRIEVAL:
            filters = ", ".join([f"{k}={v}" for k, v in params.items() if k != "fund_id"])
            return f"Use {tool} to retrieve transactions with filters: {filters}."

        elif intent == QueryIntent.TREND_ANALYSIS:
            return f"Use SQLQueryTools to get historical data, then MetricsTools to analyze trends."

        elif intent == QueryIntent.COMPARISON:
            return f"Use {tool} to calculate metrics for comparison."

        else:
            return "Analyze the query and select the most appropriate tool."
