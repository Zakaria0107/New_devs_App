from fastapi import APIRouter, Depends, HTTPException
from typing import Dict, Any
from app.services.cache import get_revenue_summary
from app.core.auth import authenticate_request as get_current_user
from decimal import Decimal, ROUND_HALF_UP  # [BUG 3 FIX] exact decimal math

router = APIRouter()

@router.get("/dashboard/summary")
async def get_dashboard_summary(
    property_id: str,
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    
    # [BUG 1 FIX - Data leak between clients]
    # BEFORE: users without a tenant all fell back to the same shared
    # "default_tenant", so they would share each other's cached data.
    # tenant_id = getattr(current_user, "tenant_id", "default_tenant") or "default_tenant"
    # AFTER: no tenant -> request is refused.
    tenant_id = getattr(current_user, "tenant_id", None)
    if not tenant_id:
        raise HTTPException(status_code=403, detail="No tenant associated with this user")
    
    revenue_data = await get_revenue_summary(property_id, tenant_id)
    
    # [BUG 3 FIX - Totals off by a few cents]
    # BEFORE: the exact NUMERIC(10,3) total was converted to a binary float and
    # never rounded to cents (e.g. 333.333 + 333.333 + 333.334).
    # total_revenue_float = float(revenue_data['total'])
    # AFTER: keep it as a Decimal and round ONCE to cents with half-up rounding.
    total_revenue = Decimal(revenue_data['total']).quantize(
        Decimal('0.01'), rounding=ROUND_HALF_UP
    )
    
    return {
        "property_id": revenue_data['property_id'],
        # BEFORE: "total_revenue": total_revenue_float,
        "total_revenue": float(total_revenue),  # AFTER: already rounded to cents
        "currency": revenue_data['currency'],
        "reservations_count": revenue_data['count']
    }
