from typing import Dict, List, Any, Optional, Tuple
from sqlalchemy.orm import Session
from datetime import datetime
from decimal import Decimal
import re
import logging
from difflib import SequenceMatcher
from app.models.transaction import CapitalCall, Distribution, Adjustment

logger = logging.getLogger(__name__)

class TableParser:
    def __init__(self, db: Session):
        self.db = db

    async def parse_and_store_table(
        self,
        table: List[List[str]],
        fund_id: int,
        page_num: int
    ) -> int:
        """
        Parse and store table data
        Returns number of transactions created
        """
        if not table or len(table) < 2:
            return 0

        table_type = self._classify_table(table)

        if table_type == "capital_call":
            return await self._parse_capital_calls(table, fund_id, page_num)
        elif table_type == "distribution":
            return await self._parse_distributions(table, fund_id, page_num)
        elif table_type == "adjustment":
            return await self._parse_adjustments(table, fund_id, page_num)

        return 0

    def _normalize_text(self, text: str) -> str:
        """Normalize text for better matching."""
        text = text.lower()
        # Remove extra whitespace
        text = " ".join(text.split())
        # Remove special characters but keep spaces
        text = re.sub(r'[^\w\s-]', ' ', text)
        # Normalize multiple spaces
        text = " ".join(text.split())
        return text

    def _classify_table(self, table: List[List[str]]) -> Optional[str]:
        """
        Classify table type with fuzzy matching and comprehensive keywords.

        Improvements:
        - Multiple header variations per type
        - Fuzzy matching for typos
        - Confidence scoring
        - Logging for unrecognized tables
        - Text normalization
        """
        if not table:
            return None

        # Normalize text for better matching
        header = self._normalize_text(" ".join([str(cell) for cell in table[0] if cell]))

        # Also check first few rows for keywords (some tables have multi-row headers)
        first_rows = self._normalize_text(" ".join([
            " ".join([str(cell) for cell in row if cell])
            for row in table[:3]
        ]))

        # Comprehensive keyword sets with weighted variations
        capital_call_keywords = [
            # High confidence terms (exact matches)
            "capital call", "capital calls", "drawdown", "drawdowns",
            "capital contribution", "capital contributions",
            "funding", "funding request", "funding notice",

            # Medium confidence
            "call notice", "capital called", "commitment", "call number",
            "contribution", "contributions", "paid-in", "paid in",
            "investor contribution", "capital request", "call amount",
            "called capital", "subscription", "investor call",

            # Alternative terms
            "capital notice", "draw", "draws", "capital draw",
            "commitment draw", "fund call", "investor funding"
        ]

        distribution_keywords = [
            # High confidence (exact matches get full weight)
            "distribution", "distributions", "payout", "payouts",
            "return of capital", "dividend", "dividends",

            # Medium confidence
            "income distribution", "distribution paid", "cash distribution",
            "recallable", "recall", "disbursement", "returned",
            "distributed amount", "distribution date", "cash flow",
            "paid out", "payment", "payments",

            # Alternative terms
            "return", "returns", "proceeds", "redemption",
            "capital returned", "income paid", "cash returned"
        ]

        adjustment_keywords = [
            # High confidence
            "adjustment", "adjustments", "rebalance", "correction",
            "true-up", "true up", "clawback",

            # Medium confidence
            "recapture", "refund", "reallocation",
            "capital adjustment", "distribution adjustment",

            # Alternative terms
            "write-off", "write-down", "reclass", "reclassification"
        ]

        # Score each category
        scores = {
            "capital_call": self._score_keywords(first_rows, capital_call_keywords),
            "distribution": self._score_keywords(first_rows, distribution_keywords),
            "adjustment": self._score_keywords(first_rows, adjustment_keywords)
        }

        # Get best match
        best_type = max(scores, key=scores.get)
        best_score = scores[best_type]

        # Require minimum confidence (lowered to 0.05 for better recall)
        if best_score >= 0.05:
            logger.info(f"Table classified as '{best_type}' with confidence {best_score:.2f}")
            return best_type

        logger.warning(f"Table not classified. Scores: {scores}. Header: {header[:100]}")
        return None

    def _score_keywords(self, text: str, keywords: List[str]) -> float:
        """
        Score text against keywords with improved fuzzy matching.

        Improvements:
        - Higher weight for exact matches
        - Partial word matching
        - Better normalization
        """
        if not keywords:
            return 0.0

        total_score = 0.0
        max_possible = 0.0

        for keyword in keywords:
            keyword_weight = len(keyword.split())  # Multi-word = higher weight
            max_possible += keyword_weight

            # Exact match (full weight)
            if keyword in text:
                total_score += keyword_weight
                continue

            # Partial match - check if all words in keyword appear in text
            keyword_words = keyword.split()
            words_found = sum(1 for word in keyword_words if word in text)

            if words_found == len(keyword_words):
                # All words found but not consecutive
                total_score += keyword_weight * 0.7
                continue

            if words_found > 0:
                # Some words found
                total_score += keyword_weight * (words_found / len(keyword_words)) * 0.5
                continue

            # Fuzzy match for single words
            if len(keyword_words) == 1:
                text_words = text.split()
                best_similarity = 0.0
                for text_word in text_words:
                    similarity = SequenceMatcher(None, keyword, text_word).ratio()
                    best_similarity = max(best_similarity, similarity)

                if best_similarity > 0.75:
                    total_score += keyword_weight * best_similarity * 0.6

        # Normalize score
        return total_score / max_possible if max_possible > 0 else 0.0

    async def _parse_capital_calls(
        self,
        table: List[List[str]],
        fund_id: int,
        page_num: int
    ) -> int:
        """Parse capital call table with improved error logging."""
        count = 0
        failed = 0

        for idx, row in enumerate(table[1:], start=2):
            try:
                date_val, amount_val = self._extract_date_amount(row)

                if date_val and amount_val:
                    capital_call = CapitalCall(
                        fund_id=fund_id,
                        call_date=date_val.date() if hasattr(date_val, 'date') else date_val,
                        amount=amount_val
                    )
                    self.db.add(capital_call)
                    count += 1
                else:
                    failed += 1
                    logger.debug(f"Row {idx} skipped - date: {date_val}, amount: {amount_val}")
            except Exception as e:
                failed += 1
                logger.warning(f"Failed to parse capital call row {idx}: {e}")
                continue

        if count > 0:
            self.db.commit()
            logger.info(f"Parsed {count} capital calls (failed: {failed})")

        return count

    async def _parse_distributions(
        self,
        table: List[List[str]],
        fund_id: int,
        page_num: int
    ) -> int:
        """Parse distribution table with improved error logging."""
        count = 0
        failed = 0

        for idx, row in enumerate(table[1:], start=2):
            try:
                date_val, amount_val = self._extract_date_amount(row)
                is_recallable = self._check_recallable(row)

                if date_val and amount_val:
                    distribution = Distribution(
                        fund_id=fund_id,
                        distribution_date=date_val.date() if hasattr(date_val, 'date') else date_val,
                        amount=amount_val,
                        is_recallable=is_recallable
                    )
                    self.db.add(distribution)
                    count += 1
                else:
                    failed += 1
                    logger.debug(f"Row {idx} skipped - date: {date_val}, amount: {amount_val}")
            except Exception as e:
                failed += 1
                logger.warning(f"Failed to parse distribution row {idx}: {e}")
                continue

        if count > 0:
            self.db.commit()
            logger.info(f"Parsed {count} distributions (failed: {failed})")

        return count

    async def _parse_adjustments(
        self,
        table: List[List[str]],
        fund_id: int,
        page_num: int
    ) -> int:
        """Parse adjustment table"""
        count = 0

        for row in table[1:]:
            try:
                date_val, amount_val = self._extract_date_amount(row)
                adj_type = self._extract_adjustment_type(row)

                if date_val and amount_val:
                    adjustment = Adjustment(
                        fund_id=fund_id,
                        adjustment_date=date_val.date() if hasattr(date_val, 'date') else date_val,
                        amount=amount_val,
                        adjustment_type=adj_type
                    )
                    self.db.add(adjustment)
                    count += 1
            except Exception as e:
                continue

        if count > 0:
            self.db.commit()

        return count

    def _extract_date_amount(self, row: List[str]) -> Tuple[Optional[datetime], Optional[Decimal]]:
        """
        Extract date and amount from table row with improved detection.

        Improvements:
        - Check for amounts without currency symbols
        - Try parsing all cells for better detection
        """
        date_val = None
        amount_val = None

        for cell in row:
            if not cell:
                continue

            cell_str = str(cell).strip()

            # Try parse date if not found yet
            if not date_val:
                date_val = self._parse_date(cell_str)

            # Try parse amount - check for currency symbols OR numeric patterns
            if not amount_val:
                # Has currency symbol
                if any(symbol in cell_str for symbol in ['$', '€', '£', '¥', '₹']):
                    amount_val = self._parse_amount(cell_str)
                # Looks like number (contains digits and possible separators)
                elif re.search(r'\d+[,.]?\d*', cell_str):
                    # Avoid parsing dates as amounts
                    if not re.search(r'\d{4}', cell_str):  # No year
                        amount_val = self._parse_amount(cell_str)

        return date_val, amount_val

    def _parse_date(self, text: str) -> Optional[datetime]:
        """
        Parse date from text with multiple format support.

        Improvements:
        - Support DD-MM-YYYY (European format)
        - Better format detection logic
        - Try multiple formats per pattern
        """
        date_patterns_formats = [
            # Pattern, list of possible formats
            (r'\d{4}-\d{2}-\d{2}', ['%Y-%m-%d']),  # ISO: 2024-01-15
            (r'\d{1,2}/\d{1,2}/\d{4}', ['%m/%d/%Y', '%d/%m/%Y']),  # US/EU: 01/15/2024 or 15/01/2024
            (r'\d{1,2}-\d{1,2}-\d{4}', ['%m-%d-%Y', '%d-%m-%Y']),  # Dashed: 01-15-2024 or 15-01-2024
            (r'[A-Za-z]+\s+\d{1,2},?\s+\d{4}', ['%B %d, %Y', '%b %d, %Y', '%B %d %Y', '%b %d %Y']),  # January 15, 2024
            (r'\d{1,2}\s+[A-Za-z]+\s+\d{4}', ['%d %B %Y', '%d %b %Y']),  # 15 January 2024
        ]

        for pattern, formats in date_patterns_formats:
            match = re.search(pattern, text)
            if match:
                date_str = match.group()
                for fmt in formats:
                    try:
                        parsed = datetime.strptime(date_str, fmt)
                        # Validate reasonable date (between 1990 and 2050)
                        if 1990 <= parsed.year <= 2050:
                            return parsed
                    except ValueError:
                        continue

        return None

    def _parse_amount(self, text: str) -> Optional[Decimal]:
        """
        Parse monetary amount from text with international format support.

        Improvements:
        - Support multiple currency symbols ($, €, £, ¥)
        - Handle both comma and period as thousand/decimal separators
        - Support negative amounts in various formats
        - Better error handling with logging
        """
        if not text or not isinstance(text, str):
            return None

        original_text = text
        text = text.strip()

        # Check for parentheses first (accounting negative format)
        is_negative_parens = '(' in text and ')' in text

        # Remove parentheses and currency symbols
        text = re.sub(r'[()$€£¥₹]', '', text)
        text = text.strip()

        # Check for explicit negative
        is_negative_sign = text.startswith('-') or text.startswith('−')
        if is_negative_sign:
            text = text[1:].strip()

        # If no digits, not a valid amount
        if not re.search(r'\d', text):
            return None

        # Determine decimal vs thousand separator
        # Key insight: Decimal separator has 1-2 digits after it
        # Thousand separator has exactly 3 digits after it (or multiples of 3)

        last_period = text.rfind('.')
        last_comma = text.rfind(',')

        decimal_sep = None
        thousand_sep = None

        if last_period >= 0 and last_comma >= 0:
            # Both exist - which is last?
            if last_period > last_comma:
                # Period comes after comma: 1,000.50 (US format)
                # Check digits after period
                after_period = text[last_period+1:]
                if len(after_period) <= 2:
                    # 1-2 digits = decimal
                    decimal_sep = '.'
                    thousand_sep = ','
                else:
                    # 3+ digits = both are thousand separators
                    thousand_sep = ','
            else:
                # Comma comes after period: 1.000,50 (EU format)
                after_comma = text[last_comma+1:]
                if len(after_comma) <= 2:
                    # 1-2 digits = decimal
                    decimal_sep = ','
                    thousand_sep = '.'
                else:
                    # 3+ digits = both are thousand separators
                    thousand_sep = '.'

        elif last_period >= 0:
            # Only period - check digits after
            after = text[last_period+1:]
            if len(after) <= 2:
                decimal_sep = '.'
            else:
                # Must be thousands: 1.000
                thousand_sep = '.'

        elif last_comma >= 0:
            # Only comma - check digits after
            after = text[last_comma+1:]
            if len(after) <= 2:
                decimal_sep = ','
            else:
                # Must be thousands: 1,000
                thousand_sep = ','

        # Remove thousand separator
        if thousand_sep:
            text = text.replace(thousand_sep, '')

        # Normalize decimal separator to period
        if decimal_sep and decimal_sep != '.':
            text = text.replace(decimal_sep, '.')

        # Extract final numeric value
        match = re.search(r'\d+\.?\d*', text)
        if not match:
            return None

        try:
            amount_str = match.group()
            amount = Decimal(amount_str)

            # Apply negative if needed
            if is_negative_parens or is_negative_sign:
                amount = -abs(amount)

            return amount

        except Exception as e:
            logger.warning(f"Failed to parse amount '{original_text}': {e}")
            return None

    def _check_recallable(self, row: List[str]) -> bool:
        """Check if distribution is recallable"""
        row_text = " ".join([str(cell).lower() for cell in row if cell])
        return "recallable" in row_text or "recall" in row_text

    def _extract_adjustment_type(self, row: List[str]) -> str:
        """Extract adjustment type from row"""
        row_text = " ".join([str(cell).lower() for cell in row if cell])

        if "clawback" in row_text or "rebalance of distribution" in row_text:
            return "clawback"
        elif "refund" in row_text or "rebalance of capital" in row_text:
            return "refund"
        else:
            return "other"
