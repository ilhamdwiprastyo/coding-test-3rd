"""
Metrics API endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Dict, Any
from app.db.session import get_db
from app.models.fund import Fund
from app.tools.metrics_tool import MetricsTools
from app.core.auth import get_current_user

router = APIRouter()


@router.get("/funds/{fund_id}/metrics")
async def get_fund_metrics(
    fund_id: int,
    metric: str = Query(None, regex="^(dpi|irr|pic|all)$"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get fund metrics with optional breakdown"""

    fund = db.query(Fund).filter(Fund.id == fund_id).first()
    if not fund:
        raise HTTPException(status_code=404, detail="Fund not found")

    calculator = MetricsTools(db)

    if not metric or metric == "all":
        metrics = calculator.calculate_all_metrics(fund_id, as_dict=True)
        return {
            "fund_id": fund_id,
            "fund_name": fund.name,
            "metrics": metrics
        }
    else:
        if metric == "dpi":
            result = calculator.calculate_dpi(fund_id, as_dict=True)
        elif metric == "irr":
            result = calculator.calculate_irr(fund_id, as_dict=True)
        elif metric == "pic":
            result = calculator.calculate_pic(fund_id, as_dict=True)
        else:
            raise HTTPException(status_code=400, detail="Unsupported metric")

        return {
            "fund_id": fund_id,
            "fund_name": fund.name,
            "metric_name": metric.upper(),
            "result": result
        }
