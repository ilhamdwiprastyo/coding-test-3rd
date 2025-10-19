from sqlalchemy.orm import Session
from sqlalchemy import func
from decimal import Decimal
import numpy_financial as npf
import numpy as np
from agno.tools import Toolkit

from app.models.transaction import CapitalCall, Distribution, Adjustment

class MetricsTools(Toolkit):
    def __init__(self, db_session: Session):
        super().__init__(name="metrics_tools")
        self.db = db_session
        self.register(self.calculate_pic)
        self.register(self.calculate_dpi)
        self.register(self.calculate_irr)
        self.register(self.calculate_all_metrics)

    def _get_pic_value(self, fund_id: int) -> Decimal:
        """Internal method to get PIC as Decimal"""
        total_calls = self.db.query(
            func.sum(CapitalCall.amount)
        ).filter(
            CapitalCall.fund_id == fund_id
        ).scalar() or Decimal(0)

        total_adjustments = self.db.query(
            func.sum(Adjustment.amount)
        ).filter(
            Adjustment.fund_id == fund_id,
            Adjustment.is_contribution_adjustment == True
        ).scalar() or Decimal(0)

        return total_calls - total_adjustments

    def calculate_pic(self, fund_id: int, as_dict: bool = False):
        """Calculate Paid-In Capital (PIC) for a fund.

        PIC is the total capital called from investors minus any contribution adjustments.

        Args:
            fund_id: The ID of the fund to calculate PIC for
            as_dict: If True, return dict for API; if False, return formatted string for Agent

        Returns:
            Formatted string or dict with PIC value and calculation breakdown
        """
        total_calls = self.db.query(
            func.sum(CapitalCall.amount)
        ).filter(
            CapitalCall.fund_id == fund_id
        ).scalar() or Decimal(0)

        total_adjustments = self.db.query(
            func.sum(Adjustment.amount)
        ).filter(
            Adjustment.fund_id == fund_id,
            Adjustment.is_contribution_adjustment == True
        ).scalar() or Decimal(0)

        pic = total_calls - total_adjustments

        if as_dict:
            return {
                "pic": float(pic),
                "total_calls": float(total_calls),
                "total_adjustments": float(total_adjustments)
            }

        return f"**Paid-In Capital (PIC):** ${float(pic):,.2f}\n\n**Calculation:**\n- Total Capital Calls: ${float(total_calls):,.2f}\n- Less Adjustments: ${float(total_adjustments):,.2f}\n- Net PIC: ${float(pic):,.2f}"

    def calculate_dpi(self, fund_id: int, as_dict: bool = False):
        """Calculate DPI (Distribution to Paid-In) ratio for a fund.

        DPI measures how much cash has been returned to investors relative to their total contributions.
        - DPI < 1.0x: Fund has not yet returned all invested capital
        - DPI = 1.0x: Fund has returned exactly the invested capital
        - DPI > 1.0x: Fund has returned more than invested capital (profitable)

        Args:
            fund_id: The ID of the fund to calculate DPI for
            as_dict: If True, return dict for API; if False, return formatted string for Agent

        Returns:
            Formatted string or dict with DPI value, calculation, and interpretation
        """
        pic = self._get_pic_value(fund_id)

        total_distributions = self.db.query(
            func.sum(Distribution.amount)
        ).filter(
            Distribution.fund_id == fund_id
        ).scalar() or Decimal(0)

        if pic == 0:
            if as_dict:
                return {
                    "dpi": 0.0,
                    "pic": 0.0,
                    "total_distributions": float(total_distributions),
                    "error": "No capital called yet"
                }
            return "**DPI Calculation Error:** No capital has been called yet. DPI cannot be calculated without paid-in capital."

        dpi = float(total_distributions) / float(pic)

        if as_dict:
            return {
                "dpi": round(dpi, 4),
                "pic": float(pic),
                "total_distributions": float(total_distributions),
                "explanation": f"DPI = {float(total_distributions):,.2f} / {float(pic):,.2f} = {dpi:.4f}"
            }

        interpretation = ""
        if dpi < 1.0:
            interpretation = f"The fund has returned {dpi*100:.1f}% of invested capital to LPs."
        elif dpi == 1.0:
            interpretation = "The fund has returned exactly 100% of invested capital (break-even)."
        else:
            profit_multiple = dpi
            interpretation = f"The fund has returned {profit_multiple:.2f}x the invested capital, representing a {(profit_multiple-1)*100:.1f}% gain."

        return f"**DPI (Distribution to Paid-In):** {dpi:.4f}x\n\n**Calculation:**\n- Total Distributions: ${float(total_distributions):,.2f}\n- Paid-In Capital: ${float(pic):,.2f}\n- DPI = ${float(total_distributions):,.2f} / ${float(pic):,.2f} = {dpi:.4f}x\n\n**Interpretation:** {interpretation}"

    def calculate_irr(self, fund_id: int, as_dict: bool = False):
        """Calculate IRR (Internal Rate of Return) for a fund.

        IRR is the annualized rate of return that makes the net present value of all cash flows equal to zero.

        Args:
            fund_id: The ID of the fund to calculate IRR for
            as_dict: If True, return dict for API; if False, return formatted string for Agent

        Returns:
            Formatted string or dict with IRR percentage and calculation details
        """
        cash_flows = []

        calls = self.db.query(CapitalCall).filter(
            CapitalCall.fund_id == fund_id
        ).order_by(CapitalCall.call_date).all()

        for call in calls:
            cash_flows.append({
                "date": call.call_date,
                "amount": -float(call.amount),
                "type": "Capital Call"
            })

        distributions = self.db.query(Distribution).filter(
            Distribution.fund_id == fund_id
        ).order_by(Distribution.distribution_date).all()

        for dist in distributions:
            cash_flows.append({
                "date": dist.distribution_date,
                "amount": float(dist.amount),
                "type": "Distribution"
            })

        if len(cash_flows) < 2:
            if as_dict:
                return {
                    "irr": None,
                    "error": "Insufficient cash flows for IRR calculation"
                }
            return "**IRR Calculation Error:** Insufficient cash flows. At least one capital call and one distribution are required to calculate IRR."

        cash_flows.sort(key=lambda x: x["date"])
        amounts = [cf["amount"] for cf in cash_flows]

        try:
            irr = npf.irr(amounts)

            if irr is None or np.isnan(irr) or np.isinf(irr):
                if as_dict:
                    return {
                        "irr": None,
                        "error": "Cannot calculate IRR (no valid solution)"
                    }
                return "**IRR Calculation Error:** Cannot calculate IRR - no valid solution exists for this cash flow pattern."

            irr_pct = float(irr) * 100

            if as_dict:
                return {
                    "irr": round(irr_pct, 2),
                    "cash_flows_count": len(cash_flows),
                    "explanation": f"IRR = {irr_pct:.2f}% annualized"
                }

            interpretation = ""
            if irr_pct > 0:
                interpretation = f"The fund is generating positive returns at an annualized rate of {irr_pct:.2f}%."
            elif irr_pct == 0:
                interpretation = "The fund is breaking even (0% return)."
            else:
                interpretation = f"The fund is generating negative returns at an annualized rate of {irr_pct:.2f}%."

            return f"**IRR (Internal Rate of Return):** {irr_pct:.2f}%\n\n**Cash Flows:** {len(cash_flows)} transactions\n- Capital Calls: {len(calls)}\n- Distributions: {len(distributions)}\n\n**Interpretation:** {interpretation}"

        except Exception as e:
            if as_dict:
                return {
                    "irr": None,
                    "error": f"IRR calculation failed: {str(e)}"
                }
            return f"**IRR Calculation Error:** {str(e)}"

    def calculate_all_metrics(self, fund_id: int, as_dict: bool = False):
        """Calculate all fund performance metrics at once.

        Provides a comprehensive overview of fund performance including PIC, DPI, and IRR.

        Args:
            fund_id: The ID of the fund to analyze
            as_dict: If True, return dict for API; if False, return formatted string for Agent

        Returns:
            Formatted string or dict with all metrics and their explanations
        """
        if as_dict:
            dpi_data = self.calculate_dpi(fund_id, as_dict=True)
            irr_data = self.calculate_irr(fund_id, as_dict=True)

            return {
                "fund_id": fund_id,
                "dpi": dpi_data.get("dpi"),
                "irr": irr_data.get("irr"),
                "pic": dpi_data.get("pic"),
                "total_distributions": dpi_data.get("total_distributions"),
                "dpi_explanation": dpi_data.get("explanation"),
                "irr_explanation": irr_data.get("explanation")
            }

        pic_result = self.calculate_pic(fund_id)
        dpi_result = self.calculate_dpi(fund_id)
        irr_result = self.calculate_irr(fund_id)

        return f"# Fund Performance Metrics\n\n{pic_result}\n\n---\n\n{dpi_result}\n\n---\n\n{irr_result}"
