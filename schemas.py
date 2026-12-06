from pydantic import BaseModel, EmailStr, computed_field, field_validator, ConfigDict, Field, BaseModel, ConfigDict, model_validator
from typing import Optional, List, Generic, TypeVar, Sequence
from datetime import datetime, time
import options
# from fastapi_mail import NameEmail
from pydantic_settings import BaseSettings, SettingsConfigDict
from enum import Enum
from datetime import date




class Settings(BaseSettings):
    access_token_expire_in_minutes: int = 720
    jwt_secret_key: str
    algorithm: str
    alchemy_database_url: str

    model_config = SettingsConfigDict(env_file=".env")


class DBBaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # id: Optional[int] = None
    # is_active: Optional[bool] = True
    # date_created: Optional[datetime] = None

class PaginationMeta(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_previous: bool


class ApprovalBase(DBBaseSchema):
    attendance_exceptions: bool = False
    can_edit_records: bool = False
    stock_adjustments: bool = False


class RegionBase(BaseModel):
    name: str
    # company_id: int


class RegionCreate(RegionBase):
    pass


class RegionUpdate(BaseModel):
    name: Optional[str] = None


class RegionOut(RegionBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # created_at: datetime | None = None
    # updated_at: datetime | None = None


class LocationBase(DBBaseSchema):
    name: str
    type: Optional[str] = None
    address: str
    latitude: float
    longitude: float
    geofence_radius: float
    user_id: Optional[int] = None
    company_id: Optional[int] = None
    region_id: Optional[int]

class LocationCreate(LocationBase):
    pass

class LocationRead(LocationBase):
    id: int
    region: Optional[RegionOut] = None


class LocationUpdate(DBBaseSchema):
    name: Optional[str] = None
    type: Optional[str]= None
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    geofence_radius: Optional[float] = None
    # user_id: Optional[int] = None
    region_id: Optional[int]= None


class UserBase(BaseModel): #ApprovalBase
    email: EmailStr
    phone: Optional[str] = None
    first_name: str
    last_name: str
    role: options.Role
    company_id: Optional[int] = None
    staff_id: Optional[str] = None
    supervisor_id: Optional[int] = None
    region_id: Optional[int] = None
    user_location: Optional[str] = None
    is_active: Optional[bool] = None
    

class UserCreate(UserBase):
    password: str = Field(min_length=8)
    location_id: Optional[int] = None

class UserOut(UserBase):
    id: int
    last_login: Optional[datetime] = None
    region: Optional[RegionOut] = None
    staff_id: Optional[str] = None
    # locations: list[LocationRead] = []


class UserPaginatedResponse(BaseModel):
    data: list[UserOut] = []
    date_filtered_data: Optional[list[UserOut]] = []
    pagination: PaginationMeta
    total: int
    active_users: int
    inactive_users: int

    
class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: Optional[options.Role] = None
    staff_id: Optional[str] = None
    company_id: Optional[int] = None
    supervisor_id: Optional[int] = None
    password: Optional[str] = Field(default=None, min_length=8)
    location_id: Optional[list[int]] = None
    region_id: Optional[int] = None
    is_active: Optional[bool] = None
    user_location: Optional[str] = None


class CategoryBase(DBBaseSchema):
    name: str
    # company_id: int

class CategoryCreate(CategoryBase):
    pass

class CategoryRead(CategoryBase):
    id: int
    company_id: int
    
class ProductBase(DBBaseSchema):
    name: str
    sku: str
    category_id: int
    price: float
    discription: str
    quantity: float


class ProductCreate(ProductBase):
    pass

class ProductRead(ProductBase):
    id: int
    company_id: int
    category: CategoryRead
    availabilty: options.StockAvailability


class ProductSummary(DBBaseSchema):
    count_of_product: int | None
    total_value: float | None
    outflow_today_percentage: float | None
    low_stock_items: int | None
    out_of_stock: int | None

class ProductPaginatedResponse(BaseModel):
    data: list[ProductRead]
    date_filtered_data: Optional[list[ProductRead]] = []
    pagination: PaginationMeta
    # total_products: int
    # low_stock_items: int
    # out_of_stock: int
    # total_value: float


# class ProductPaginatedResponse(BaseModel):
#     total: int
#     skip: int
#     limit: int
#     has_next: bool
#     has_previous: bool
#     results: list[ProductRead]


class ProductUpdate(DBBaseSchema):
    name: Optional[str] = None
    sku: Optional[str] = None
    category_id: Optional[int] = None
    price: Optional[float] = None
    discription: Optional[str] = None
    quantity: Optional[float] = None


class PolicyBase(DBBaseSchema):
    # working_hours_start: Optional[time] = None
    # working_hours_end: Optional[time] = None
    # late_threshold: Optional[int]
    geofence_tolerance: Optional[int] = None
    company_id: int

class PolicyCreate(PolicyBase):
    pass

class PolicyRead(PolicyBase):
    id: int
    

# class PolicyReadWeb(PolicyBase):
#     id: int


class PolicyUpdate(DBBaseSchema):
    working_hours_start: Optional[time] = None
    working_hours_end: Optional[time] = None
    late_threshold: Optional[int] = None
    geofence_tolerance: Optional[int] = None
    # company_id: Optional[int] = None



class CompanyBase(DBBaseSchema):
    name: str
    size: int
    industry_id: int | None = None
    domain_name: str

class CompanyCreate(CompanyBase):
    admin_first_name: str
    admin_last_name: str
    admin_email: EmailStr


class CompanyUpdate(BaseModel):
    name: Optional[str] = None
    size: Optional[int] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    industry_id: Optional[int] = None
    domain_name: Optional[str] = None

class CompanyRead(CompanyBase):
    id: int
    users: list[UserOut] = []
    locations: list[LocationRead] = []
    policy: list[PolicyRead] = []
    products: list[ProductRead] = []
    categories: list[CategoryRead] = []



class Token(BaseModel):
    access_token: str
    token_type: str
    first_name: str
    is_first_time: bool


class AttendanceBase(BaseModel):
    check_in: bool = False
    check_out: bool = False
    longitude: Optional[float] = None
    latitude: Optional[float] = None
    address: Optional[str] = None
    # status: Optional[options.CheckInStatus] = None
    user_id: int
    company_id: int
    

class AttendanceCreate(AttendanceBase):
    pass

class AttendanceUpdate(BaseModel):
    check_in: Optional[bool] = None
    check_out: Optional[bool] = None
    # status: Optional[options.CheckInStatus] = None
    longitude: Optional[float] = None
    latitude: Optional[float] = None
    address: Optional[str] = None

class AttendanceResponse(AttendanceBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date_created: datetime
    status: options.CheckInStatus
    check_in_time: Optional[datetime] = None
    check_out_time: Optional[datetime] = None
    user: Optional[UserOut] = None

class DistributorBase(BaseModel):
    name: str
    phone: str
    contact_person: str
    location: str

class DistributorCreate(DistributorBase):
    pass

class DistributorUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    contact_person: Optional[str] = None
    location: Optional[str] = None
    company_id: int

class DistributorResponse(DistributorBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date_created: datetime


class CustomerBase(DBBaseSchema):
    name: str
    type: options.Customertype = options.Customertype.WHOLESALER
    contact_person: str
    phone: str
    email: Optional[EmailStr] = None
    address: str
    
    tags: Optional[list] = None
    notes: Optional[str] = None
    location_id: Optional[int] = None
    assigned_rep_id: Optional[int] = None
    distributor_id: Optional[int] = None
    company_id: Optional[int] = None


class CustomerCreate(CustomerBase):
    pass



class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[options.Customertype] = None
    contact_person: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[EmailStr] = None
    address: Optional[str] = None
    tags: Optional[list] = None
    notes: Optional[str] = None
    location_id: Optional[int] = None
    assigned_rep_id: Optional[int] = None
    company_id: Optional[int] = None
    distributor_id: Optional[int] = None
    is_approved: Optional[bool] = None

    @field_validator("assigned_rep_id", mode="before")
    @classmethod
    def zero_to_none(cls, v):
        if v == 0:
            return None
        return v


class CustomerOut(CustomerBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    location: Optional[LocationRead] = None
    assigned_rep: Optional[UserOut] = None
    is_approved: Optional[bool] = None


class CustomerBaseWeb(BaseModel):
    name: str
    type: options.Customertype = options.Customertype.WHOLESALER
    contact_person: str
    phone: str
    email: EmailStr
    address: str
    tags: Optional[list] = None
    notes: Optional[str] = None
    location_id: Optional[int] = None
    assigned_rep_id: Optional[int] = None
    company_id: int
    is_approved: Optional[bool] = None




class CustomerOutWeb(CustomerBaseWeb):
    model_config = ConfigDict(from_attributes=True)

    id: int
    location: Optional[LocationRead] = None
    assigned_rep: Optional[UserOut] = None
    distributor: Optional["CustomerOut"] = None
    revenue: float | None = None
    is_active: bool | None = None


class PaginatedCustomerWebOut(BaseModel):
    data: Optional[list[CustomerOutWeb]] = []
    date_filtered_data: Optional[list[CustomerOutWeb]] = []
    pagination: PaginationMeta
    customer_count: int
    active_customers: int
    high_value: int
    revenue: float

    
    # sale: Optional[list[SalesResponse]] = None
    # company: Optional[CompanyRead] = None

class SalesProductCreate(BaseModel):
    product_id: int
    quantity: float
    price: float
    # sales_product_total: float

class SalesProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: int
    quantity: float
    price: float
    sales_product_total: float
    product: ProductRead

class SalesBase(BaseModel):
    # sales_rep_id: int
    # company_id: int
    product_id: list[int]
    amount: float = 0.0
    quantity: float = 0.0
    status: options.SalesStatus = options.SalesStatus.PENDING

class SalesCreate(BaseModel):
    products: List[SalesProductCreate]
    customer_id: int
    payment_method: options.PaymentMethod = options.PaymentMethod.BANK_TRANSFER

class SalesUpdate(BaseModel):
    amount: Optional[float] = None
    status: Optional[options.SalesStatus] = None
    product_id: Optional[int] = None
    customer_id: Optional[int] | None = None
    payment_method: Optional[options.PaymentMethod] = None



class SalesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    company_id: int
    id: int
    number: int
    invoice_number: Optional[str] = None
    products: List[SalesProductRead] = []
    total: float
    date_created: datetime
    product_id: List[int] = Field(default=[], exclude=True)
    sales_rep: UserOut
    customer: Optional[CustomerOut]
    payment_method: Optional[options.PaymentMethod] = None


class IndustryBase(BaseModel):
    name: str


class IndustryCreate(IndustryBase):
    pass


class IndustryUpdate(BaseModel):
    name: Optional[str] = None


class IndustryResponse(IndustryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int





class PaginatedSalesResponse(BaseModel):
    data: List[SalesResponse]
    date_filtered_data: Optional[list[SalesResponse]] = []
    pagination: PaginationMeta
    sales_today: int
    revenue: float
    revenue_today: float
    revenue_this_month: float
    average_sale_value: float
    target_percentage_achieved: float
    today_yesterday_sales_count_difference: int

    

class DailyCheckinSummary(BaseModel):
    date: str
    checkins: int

class AttendanceByUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    total_checkins: int
    daily_summary: list[DailyCheckinSummary]
    records: list[AttendanceResponse]



class paginatedAttendanceResponse(BaseModel):
    data: list[AttendanceResponse]
    # today_count: Optional[int] = 0
    date_filtered_data: Optional[list[AttendanceResponse]] = []
    total_checkins_today: int
    total_late_checkins: int
    total_missed_checkouts: int
    total_outside_radius: int
    total_checkins_today: int
    pagination: PaginationMeta



class SalesTargetBase(BaseModel):
    sales_person_id: Optional[int] = None
    revenue_target: Optional[float] = None
    invoice_target: Optional[float] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    


class SalesTargetCreate(SalesTargetBase):
    pass


class SalesTargetUpdate(BaseModel):
    sales_person_id: Optional[int] = None
    company_id: Optional[int] = None
    revenue_target: Optional[float] = None
    invoice_target: Optional[float] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class SalesTargetOut(SalesTargetBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # sales_person: Optional[UserOut] = None
    # company: Optional[CompanyRead] = None

class SalesTargetOutWeb(SalesTargetBase):
    model_config = ConfigDict(from_attributes=True)

    sales_person: UserOut
    id: int
    trend: Optional[options.SalesTrend] = None
    achieved: Optional[float] = None
    percentage: Optional[float] = None



class PaginatedSalesTarget(BaseModel):
    data: list[SalesTargetOutWeb]
    pagination: PaginationMeta
    national_target: float
    total_achieved: float
    on_track: int
    underperforming: int

class CompanyReadWeb(CompanyBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    date_created: datetime
    industry: Optional[IndustryResponse] = None
    total_users: int = 0
    total_products: int = 0
    total_customers: int = 0
    total_sales: int = 0
    total_revenue: float = 0.0


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)
    confirm_password: str = Field(min_length=8)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.new_password != self.confirm_password:
            raise ValueError("New password and confirm password do not match")
        return self
    


class SalesPersonPasswordChange(BaseModel):
    new_password: str = Field(min_length=8)


class BroadcastMessageBase(BaseModel):
    title: Optional[str] = None
    message: Optional[str] = None

class BroadcastMessageCreate(BroadcastMessageBase):
    pass

class BroadcastMessageUpdate(BroadcastMessageBase):
    pass

class BroadcastMessageOut(BroadcastMessageBase):
    id: int
    company_id: Optional[int] = None
    date_modified: Optional[datetime] = None
    date_created: datetime

    class Config:
        from_attributes = True


class CustomerCreditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int  | None
    company_id: int | None
    customer_id: int | None
    amount: float | None
    customer_name: str | None
    salesperson: str | None
    region: str | None
    location: str | None
    date_created: datetime


T = TypeVar("T")

class Page(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    size: int
    pages: int


class RegionalPriceCreate(BaseModel):
    region_id: int
    price: float

class RegionalPriceUpdate(BaseModel):
    price: float



class RegionalPriceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    region_id: int
    region_name: str
    product_name: str
    sku: str
    price: float


class PaginatedRegionalPriceResponse(BaseModel, Generic[T]):
    items: Sequence[T]
    total: int
    page: int
    size: int
    pages: int


class ProductRegionalPricesBulkSet(BaseModel):
    prices: list[RegionalPriceCreate]



class CustomerCreditPaymentBase(BaseModel):
    company_id: int
    customer_id: int
    amount: float = Field(default=0.0, ge=0)
 
 
class CustomerCreditPaymentCreate(CustomerCreditPaymentBase):
    pass
 
 
class CustomerCreditPaymentUpdate(BaseModel):
    amount: float | None = Field(default=None, ge=0)
 
 
class CustomerCreditPaymentOut(CustomerCreditPaymentBase):
    id: int
    customer_name: str
 
    model_config = ConfigDict(from_attributes=True)



class CustomerCreditResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    customer_name: str
    amount: Optional[float] = None
    salesperson: str | None
    region: str | None
    location: str | None



class CustomerCreditPaymentSummary(BaseModel):
    total_amount: float
    total_count: int
    date_from: Optional[date] = None
    date_to: Optional[date] = None


class CustomerCreditPaymentPageResponse(Page[CustomerCreditPaymentOut]):
    summary: CustomerCreditPaymentSummary
