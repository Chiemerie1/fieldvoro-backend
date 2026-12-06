from datetime import date, datetime, time, timedelta
from math import radians, sin, cos, sqrt, atan2

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
import models
import options



def confirm_user(current_user_company_id, company_id):
    if current_user_company_id != company_id:
        raise HTTPException(
            status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
            detail="You are not a member of this company"
        )



def _resolve_date_range(date_range: options.DateRangeFilter, today: date) -> tuple[datetime, datetime]:
    """Resolves a DateRangeFilter enum to a (start, end) datetime tuple."""

    match date_range:
        case options.DateRangeFilter.TODAY:
            start = today
            end = today

        case options.DateRangeFilter.YESTERDAY:
            start = today - timedelta(days=1)
            end = start

        case options.DateRangeFilter.THIS_WEEK:
            start = today - timedelta(days=today.weekday())
            end   = today

        case options.DateRangeFilter.LAST_WEEK:
            start = today - timedelta(days=today.weekday() + 7)
            end   = start + timedelta(days=6)

        case options.DateRangeFilter.THIS_MONTH:
            start = today.replace(day=1)
            end   = today

        case options.DateRangeFilter.LAST_MONTH:
            first_of_this_month = today.replace(day=1)
            end   = first_of_this_month - timedelta(days=1)
            start = end.replace(day=1)

        case options.DateRangeFilter.THIS_YEAR:
            start = today.replace(month=1, day=1)
            end   = today

        case _:
            raise HTTPException(status_code=400, detail=f"Unknown date range filter: {date_range}")

    return datetime.combine(start, time.min), datetime.combine(end, time.max)



def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Returns distance in meters between two coordinates."""
    R = 6_371_000  # Earth radius in meters
    φ1, φ2 = radians(lat1), radians(lat2)
    Δφ = radians(lat2 - lat1)
    Δλ = radians(lon2 - lon1)

    a = sin(Δφ / 2) ** 2 + cos(φ1) * cos(φ2) * sin(Δλ / 2) ** 2
    return R * 2 * atan2(sqrt(a), sqrt(1 - a))


def is_outside_radius(attendance: models.Attendance, user_locations: list) -> bool:
    """Returns True if check-in coords don't fall within ANY of the user's assigned locations."""
    if attendance.latitude is None or attendance.longitude is None:
        return False
    if not user_locations:
        return False

    for location in user_locations:
        distance = haversine_distance(
            attendance.latitude, attendance.longitude,
            location.latitude, location.longitude
        )
        if distance <= location.geofence_radius:
            return False

    return True



def resolve_unit_price(db: Session, product: models.Product, region_id: int | None) -> float:
    """Return the region-specific price if one exists, else the base product price."""
    if region_id:
        regional_price = (
            db.query(models.ProductRegionalPrice)
            .filter_by(product_id=product.id, region_id=region_id)
            .first()
        )
        if regional_price:
            return regional_price.price
    return product.price



def send_text_via_temii():
    ...



# for item in payload.products:
#     product = db.query(models.Product).filter(models.Product.id == item.product_id).with_for_update().first()
#     if not product:
#         raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
    
#     if product.quantity < item.quantity:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail=f"{product.name} does not have enough stock to complete the sale"
#         )

#     sale_product = models.SalesProduct(
#         sales_id=sale.id,
#         product_id=item.product_id,
#         quantity=item.quantity,
#         price=product.price if item.price == 0.0 else item.price,
#         sales_product_total=item.quantity * item.price,
#     )
#     total += product.price * item.quantity if item.price == 0.0 else item.price * item.quantity
#     db.add(sale_product)


