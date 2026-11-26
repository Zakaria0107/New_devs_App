from datetime import datetime
from decimal import Decimal
from typing import Dict, Any, List
from zoneinfo import ZoneInfo

# [BUG 2 FIX - Client A's March totals don't match]
# BEFORE: month boundaries were naive datetimes (effectively UTC midnight), so a
# booking at 2024-02-29 23:30 UTC (= March 1, 00:30 in Paris) was counted in
# February. The function also never received tenant_id and never ran the query.
#
# async def calculate_monthly_revenue(property_id: str, month: int, year: int, db_session=None) -> Decimal:
#     start_date = datetime(year, month, 1)
#     if month < 12:
#         end_date = datetime(year, month + 1, 1)
#     else:
#         end_date = datetime(year + 1, 1, 1)
#
#     print(f"DEBUG: Querying revenue for {property_id} from {start_date} to {end_date}")
#
#     query = """
#         SELECT SUM(total_amount) as total
#         FROM reservations
#         WHERE property_id = $1
#         AND tenant_id = $2
#         AND check_in_date >= $3
#         AND check_in_date < $4
#     """
#     # result = await db.fetch_val(query, property_id, tenant_id, start_date, end_date)
#     # return result or Decimal('0')
#
#     return Decimal('0') # Placeholder for now until DB connection is finalized
#
# AFTER: boundaries in the property's own time zone, filtered by tenant, query executed.
async def calculate_monthly_revenue(property_id: str, tenant_id: str, month: int, year: int) -> Decimal:
    """
    Calculates revenue for a calendar month in the property's local time zone.
    """
    from app.core.database_pool import DatabasePool
    from sqlalchemy import text

    db_pool = DatabasePool()
    await db_pool.initialize()

    async with db_pool.get_session() as session:
        # Each property has its own time zone (Europe/Paris, America/New_York, ...)
        row = (await session.execute(
            text("SELECT timezone FROM properties WHERE id = :pid AND tenant_id = :tid"),
            {"pid": property_id, "tid": tenant_id},
        )).fetchone()
        if not row:
            return Decimal("0")

        tz = ZoneInfo(row.timezone or "UTC")

        # Month boundaries in the property's local time, not UTC
        start_date = datetime(year, month, 1, tzinfo=tz)
        if month < 12:
            end_date = datetime(year, month + 1, 1, tzinfo=tz)
        else:
            end_date = datetime(year + 1, 1, 1, tzinfo=tz)

        total = (await session.execute(
            text("""
                SELECT COALESCE(SUM(total_amount), 0)
                FROM reservations
                WHERE property_id = :pid
                  AND tenant_id = :tid
                  AND check_in_date >= :start
                  AND check_in_date < :end
            """),
            {"pid": property_id, "tid": tenant_id, "start": start_date, "end": end_date},
        )).scalar()

        return Decimal(str(total))

async def calculate_total_revenue(property_id: str, tenant_id: str) -> Dict[str, Any]:
    """
    Aggregates revenue from database.
    """
    try:
        # Import database pool
        from app.core.database_pool import DatabasePool
        
        # Initialize pool if needed
        db_pool = DatabasePool()
        await db_pool.initialize()
        
        if db_pool.session_factory:
            async with db_pool.get_session() as session:
                # Use SQLAlchemy text for raw SQL
                from sqlalchemy import text
                
                query = text("""
                    SELECT 
                        property_id,
                        SUM(total_amount) as total_revenue,
                        COUNT(*) as reservation_count
                    FROM reservations 
                    WHERE property_id = :property_id AND tenant_id = :tenant_id
                    GROUP BY property_id
                """)
                
                result = await session.execute(query, {
                    "property_id": property_id, 
                    "tenant_id": tenant_id
                })
                row = result.fetchone()
                
                if row:
                    total_revenue = Decimal(str(row.total_revenue))
                    return {
                        "property_id": property_id,
                        "tenant_id": tenant_id,
                        "total": str(total_revenue),
                        "currency": "USD", 
                        "count": row.reservation_count
                    }
                else:
                    # No reservations found for this property
                    return {
                        "property_id": property_id,
                        "tenant_id": tenant_id,
                        "total": "0.00",
                        "currency": "USD",
                        "count": 0
                    }
        else:
            raise Exception("Database pool not available")
            
    except Exception as e:
        print(f"Database error for {property_id} (tenant: {tenant_id}): {e}")
        
        # Create property-specific mock data for testing when DB is unavailable
        # This ensures each property shows different figures
        mock_data = {
            'prop-001': {'total': '1000.00', 'count': 3},
            'prop-002': {'total': '4975.50', 'count': 4}, 
            'prop-003': {'total': '6100.50', 'count': 2},
            'prop-004': {'total': '1776.50', 'count': 4},
            'prop-005': {'total': '3256.00', 'count': 3}
        }
        
        mock_property_data = mock_data.get(property_id, {'total': '0.00', 'count': 0})
        
        return {
            "property_id": property_id,
            "tenant_id": tenant_id, 
            "total": mock_property_data['total'],
            "currency": "USD",
            "count": mock_property_data['count']
        }
