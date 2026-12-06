from enum import Enum, StrEnum


class Role(StrEnum):
    ADMIN = "ADMIN"
    SALES_PERSON = "SALES_PERSON"
    SUPERUSER = "SUPERUSER"
    SUPERVISOR = "SUPERVISOR"

class CheckInStatus(StrEnum):
    ON_TIME = "ON_TIME"
    LATE = "LATE"
    OUT_OF_ZONE = "OUT_OF_ZONE"
    NOT_CHECKED_IN = "NOT_CHECKED_IN"
    CHECKED_OUT = "CHECKED_OUT"
    CHECKED_IN = "CHECKED_IN"


class SalesStatus(StrEnum):
    APPROVED = "Approved"
    PENDING = "Pending"
    DISAPPROVED = "Disapproved"


class Customertype(StrEnum):
    RETAILER = "Retailer"
    WHOLESALER = "Wholesaler"
    DISTRIBUTOR = "Distributor"


class PaymentMethod(StrEnum):
    CASH = "CASH"
    BANK_TRANSFER = "BANK_TRANSFER"
    CREDIT = "CREDIT"



class StockAvailability(StrEnum):
    IN_STOCK = "In Stock"
    OUT_OF_STOCK = "Out of Stock"
    LOW_STOCK = "Low Stock"


class DateRangeFilter(StrEnum):
    TODAY = "today"
    YESTERDAY = "yesterday"
    THIS_WEEK = "this_week"
    LAST_WEEK = "last_week"
    THIS_MONTH = "this_month"
    LAST_MONTH = "last_month"
    THIS_YEAR = "this_year"


class Action(StrEnum):
    CREATED = "CREATED"
    EDITED = "EDITED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DELETED = "DELETED"


class SalesTrend(StrEnum):
    DECLINING = "DECLINING"
    INCLINING = "INCLINING"
    STABLE = "STABLE"