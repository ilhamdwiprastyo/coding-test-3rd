from sqlalchemy.orm import Session
from agno.tools import Toolkit
from app.models.transaction import CapitalCall, Distribution, Adjustment
from app.models.fund import Fund

class SQLQueryTools(Toolkit):
    def __init__(self, db_session: Session):
        super().__init__(name="sql_query_tools")
        self.db = db_session
        self.register(self.get_capital_calls)
        self.register(self.get_distributions)
        self.register(self.get_adjustments)
        self.register(self.get_fund_info)

    def get_capital_calls(
        self,
        fund_id: int,
        limit: int = 20
    ) -> str:
        """Get capital call transactions for a fund.

        Use this when users ask about capital calls, contributions, or when capital was called.

        Args:
            fund_id: The ID of the fund
            limit: Maximum number of records to return (default: 20)

        Returns:
            Formatted list of capital call transactions with dates and amounts
        """
        calls = self.db.query(CapitalCall).filter(
            CapitalCall.fund_id == fund_id
        ).order_by(
            CapitalCall.call_date.desc()
        ).limit(limit).all()

        if not calls:
            return f"No capital calls found for fund {fund_id}."

        result = f"**Capital Calls for Fund {fund_id}:**\n\n"
        total = 0

        for i, call in enumerate(calls, 1):
            result += f"{i}. **Date:** {call.call_date.strftime('%Y-%m-%d')}\n"
            result += f"   - Amount: ${float(call.amount):,.2f}\n"
            if call.call_type:
                result += f"   - Type: {call.call_type}\n"
            if call.description:
                result += f"   - Description: {call.description}\n"
            result += "\n"
            total += float(call.amount)

        result += f"**Total Capital Called:** ${total:,.2f} (from {len(calls)} call{'s' if len(calls) > 1 else ''})"

        return result

    def get_distributions(
        self,
        fund_id: int,
        limit: int = 20
    ) -> str:
        """Get distribution transactions for a fund.

        Use this when users ask about distributions, returns, or cash distributed back to investors.

        Args:
            fund_id: The ID of the fund
            limit: Maximum number of records to return (default: 20)

        Returns:
            Formatted list of distribution transactions with dates, amounts, and recallable status
        """
        distributions = self.db.query(Distribution).filter(
            Distribution.fund_id == fund_id
        ).order_by(
            Distribution.distribution_date.desc()
        ).limit(limit).all()

        if not distributions:
            return f"No distributions found for fund {fund_id}."

        result = f"**Distributions for Fund {fund_id}:**\n\n"
        total = 0
        recallable_total = 0

        for i, dist in enumerate(distributions, 1):
            result += f"{i}. **Date:** {dist.distribution_date.strftime('%Y-%m-%d')}\n"
            result += f"   - Amount: ${float(dist.amount):,.2f}\n"
            if dist.is_recallable:
                result += f"   - Status: Recallable\n"
                recallable_total += float(dist.amount)
            if dist.distribution_type:
                result += f"   - Type: {dist.distribution_type}\n"
            if dist.description:
                result += f"   - Description: {dist.description}\n"
            result += "\n"
            total += float(dist.amount)

        result += f"**Total Distributed:** ${total:,.2f} (from {len(distributions)} distribution{'s' if len(distributions) > 1 else ''})\n"
        if recallable_total > 0:
            result += f"**Recallable Amount:** ${recallable_total:,.2f}"

        return result

    def get_adjustments(
        self,
        fund_id: int,
        limit: int = 20
    ) -> str:
        """Get adjustment transactions for a fund.

        Use this when users ask about adjustments, rebalancing, or corrections to fund transactions.

        Args:
            fund_id: The ID of the fund
            limit: Maximum number of records to return (default: 20)

        Returns:
            Formatted list of adjustment transactions
        """
        adjustments = self.db.query(Adjustment).filter(
            Adjustment.fund_id == fund_id
        ).order_by(
            Adjustment.adjustment_date.desc()
        ).limit(limit).all()

        if not adjustments:
            return f"No adjustments found for fund {fund_id}."

        result = f"**Adjustments for Fund {fund_id}:**\n\n"
        total = 0

        for i, adj in enumerate(adjustments, 1):
            result += f"{i}. **Date:** {adj.adjustment_date.strftime('%Y-%m-%d')}\n"
            result += f"   - Amount: ${float(adj.amount):,.2f}\n"
            if adj.adjustment_type:
                result += f"   - Type: {adj.adjustment_type}\n"
            if adj.category:
                result += f"   - Category: {adj.category}\n"
            if adj.description:
                result += f"   - Description: {adj.description}\n"
            result += "\n"
            total += float(adj.amount)

        result += f"**Total Adjustments:** ${total:,.2f} (from {len(adjustments)} adjustment{'s' if len(adjustments) > 1 else ''})"

        return result

    def get_fund_info(self, fund_id: int) -> str:
        """Get basic information about a fund.

        Use this when users ask about fund details, fund name, GP, or general fund information.

        Args:
            fund_id: The ID of the fund

        Returns:
            Formatted fund information including name, GP, type, and vintage year
        """
        fund = self.db.query(Fund).filter(Fund.id == fund_id).first()

        if not fund:
            return f"Fund with ID {fund_id} not found."

        result = f"**Fund Information:**\n\n"
        result += f"- **Name:** {fund.name}\n"
        if fund.gp_name:
            result += f"- **General Partner:** {fund.gp_name}\n"
        if fund.fund_type:
            result += f"- **Type:** {fund.fund_type}\n"
        if fund.vintage_year:
            result += f"- **Vintage Year:** {fund.vintage_year}\n"
        result += f"- **Created:** {fund.created_at.strftime('%Y-%m-%d')}\n"

        return result
