from typing import Optional

from database import Base
import json
from sqlalchemy import (ForeignKey, Boolean, Column, Integer, String, DateTime, Table, Time, Enum, Sequence, Interval, UniqueConstraint
                        
                        )
from sqlalchemy.orm import relationship, mapped_column, Mapped, validates
from sqlalchemy.dialects.postgresql import JSONB
from datetime import datetime, UTC, timedelta
import options
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import JSONB



class DBBaseModel(Base):
    __abstract__  = True ###### allows other classes to inherit from this class
    __allow_unmapped__ = True
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    is_active = Column(Boolean, default=True)
    date_created = Column(DateTime(timezone=True), server_default=func.now())
    date_modified = Column(DateTime(timezone=True), nullable=True)



class Industry(DBBaseModel):
    __tablename__ = "industries"

    name: Mapped[str] = mapped_column(String(64))
    company: Mapped[list["Company"]] = relationship(back_populates="industry")

    def __repr__(self):
        return self.name

class Company(DBBaseModel):
    __tablename__ = "companies"

    name = Column(String(128), index=True, unique=True)
    size = Column(Integer)
    industry_id: Mapped[int] = mapped_column(ForeignKey("industries.id", ondelete="CASCADE"), nullable=True)
    industry: Mapped["Industry"] = relationship(back_populates="company")

    domain_name = Column(String(128))
    phone: Mapped[str] = mapped_column(String(15), nullable=True)
    email: Mapped[str] = mapped_column(String(128), nullable=True)
    address: Mapped[str] = mapped_column(String(256), nullable=True)

    users: Mapped[list["User"]] = relationship()
    locations: Mapped[list["Location"]] = relationship()
    policy: Mapped[list["Policy"]] = relationship()
    products: Mapped[list["Product"]] = relationship()
    categories: Mapped[list["Category"]] = relationship()
    attendance: Mapped[list["Attendance"]] = relationship(back_populates="company")
    sales : Mapped[list["Sales"]] = relationship(back_populates="company")
    distributors: Mapped[list["Distributor"]] = relationship(back_populates="company")
    customers: Mapped[list["Customer"]] = relationship(back_populates="company")

    sales_target: Mapped[list["SalesTarget"]] = relationship(back_populates="company")
    audit_trail: Mapped[list["AuditTrail"]] = relationship(back_populates="company")
    regions: Mapped[list["Region"]] = relationship(back_populates="company")
    message: Mapped[list["BroadcastMessage"]] = relationship(back_populates="company")

    credit_amount: Mapped["CustomerCredit"] = relationship(back_populates="company", uselist=False)
    product_regional_price: Mapped[list["ProductRegionalPrice"]] = relationship(back_populates="company")
    customer_credit_payment: Mapped[list["CustomerCreditPayment"]] = relationship(back_populates="company")


    def __repr__(self):
        return f"Company name: {self.name}"
    

class Approval(DBBaseModel):

    __abstract__  = True ###### allows other classes to inherit from this class
    __allow_unmapped__ = True

    attendance_exceptions: Mapped[bool] = mapped_column(default=True)
    can_edit_records: Mapped[bool] = mapped_column(default=True)
    stock_adjustments: Mapped[bool] = mapped_column(default=True)
    

class Region(DBBaseModel):
    __tablename__ = "regions"

    name: Mapped[str] = Column(String(64), nullable=True)
    location: Mapped[list["Location"]] = relationship(back_populates="region")

    sales_rep: Mapped["User"] = relationship(back_populates="region", uselist=False)

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    company: Mapped["Company"] = relationship(back_populates="regions")

    product_prices: Mapped[list["ProductRegionalPrice"]] = relationship(back_populates="region", cascade="all, delete-orphan")

    def __str__(self):
        return self.name    


class User(Approval):
    __tablename__ = "users"

    email = Column(String, index=True, unique=True)
    phone = Column(String, nullable=True) 
    first_name = Column(String(128))
    last_name: Mapped[str]  = mapped_column()
    hashed_password: Mapped[str] = mapped_column()
    role: Mapped[options.Role] = mapped_column(default=options.Role.ADMIN, nullable=True)
    staff_id: Mapped[str] = mapped_column(nullable=True)
    last_login =  Column(DateTime(timezone=True), nullable=True)

    supervisor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    supervisor: Mapped["User"] = relationship("User", remote_side="User.id", back_populates="subordinates")
    subordinates: Mapped[list["User"]] = relationship("User", back_populates="supervisor",cascade="all, delete")

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped["Company"] = relationship(back_populates="users")
    locations: Mapped[list["Location"]] = relationship(back_populates="users")
    attendance: Mapped[list["Attendance"]] = relationship(back_populates="user")
    sales: Mapped[list["Sales"]] = relationship(back_populates="sales_rep")
    customers: Mapped[list["Customer"]] = relationship(back_populates="assigned_rep")

    user_location: Mapped[str] = mapped_column(nullable=True)

    is_first_time: Mapped[bool] = mapped_column(default=True)
    sales_target: Mapped["SalesTarget"] = relationship(back_populates="sales_person", uselist=False)

    audit_trail_created: Mapped[list["AuditTrail"]] = relationship(back_populates="created_by", foreign_keys="AuditTrail.created_by_id")
    audit_trail_changed: Mapped[list["AuditTrail"]] = relationship(back_populates="changed_by", foreign_keys="AuditTrail.changed_by_id")

    product_created: Mapped[list["Product"]] = relationship(back_populates="created_by", foreign_keys="Product.created_by_id")
    product_changed: Mapped[list["Product"]] = relationship(back_populates="changed_by", foreign_keys="Product.changed_by_id")

    region_id: Mapped[int] = mapped_column(ForeignKey("regions.id", ondelete="CASCADE"), nullable=True)
    region: Mapped["Region"] = relationship(back_populates="sales_rep")

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        if self.role == options.Role.ADMIN:
            self.attendance_exceptions = True
            self.can_edit_records = True
            self.stock_adjustments = True

    def __repr__(self):
        return f"User: {self.email} | role: {self.role}"
    


class SalesTarget(DBBaseModel):
    __tablename__ = "sales_targets"

    sales_person_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=True)
    sales_person: Mapped["User"] = relationship(back_populates="sales_target", uselist=False)

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped["Company"] = relationship(back_populates="sales_target")

    revenue_target: Mapped[float] = mapped_column(nullable=True)
    invoice_target: Mapped[float] = mapped_column(nullable=True)
    achieved: Mapped[float] = mapped_column(nullable=True)
    percentage: Mapped[float] = mapped_column(nullable=True)
    trend: Mapped[options.SalesTrend] = mapped_column(nullable=True)
    start_date: Mapped[datetime] = mapped_column(nullable=True)
    end_date: Mapped[datetime] = mapped_column(nullable=True)


    def __repr__(self):
        return f"Sales Person: {self.sales_person.first_name} {self.sales_person.last_name} |Revenue: {self.revenue_target} | Invoice: {self.invoice_target}"
      


class Location(DBBaseModel):
    __tablename__ = "location"

    name: Mapped[str] = mapped_column(index=True)
    type: Mapped[str] = mapped_column(nullable=True)
    address: Mapped[str] = mapped_column(index=True)
    latitude: Mapped[float] = mapped_column()
    longitude: Mapped[float] = mapped_column()
    geofence_radius: Mapped[float] = mapped_column()

    region_id: Mapped[int] = mapped_column(ForeignKey("regions.id", ondelete="CASCADE"), nullable=True)
    region: Mapped["Region"] = relationship(back_populates="location")

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    users: Mapped["User"] = relationship(back_populates="locations")

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped["Company"] = relationship(back_populates="locations")

    customer: Mapped["Customer"] = relationship(back_populates="location", uselist=False)


    def __repr__(self):
        return f"Location: {self.name}, Company: {self.company.name}"


class Category(DBBaseModel):
    __tablename__ = "categories"

    name: Mapped[str] = mapped_column()
    products: Mapped[list["Product"]] = relationship(back_populates="category")

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped["Company"] = relationship(back_populates="categories")

    def __repr__(self):
        return f"Category: {self.name}"


class Policy(DBBaseModel):
    __tablename__ = "policy"

    working_hours_start: Mapped[datetime] = mapped_column(nullable=True)
    working_hours_end: Mapped[datetime] = mapped_column(nullable=True)
    late_threshold: Mapped[int] = mapped_column(nullable=True)
    geofence_tolerance: Mapped[int] = mapped_column(nullable=True)

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped["Company"] = relationship(back_populates="policy")

    def __repr__(self):
        return f"Company: {self.company.name}"



class Attendance(DBBaseModel):
    __tablename__ = "attendance"

    check_in: Mapped[bool] = mapped_column(default=False)
    check_out: Mapped[bool] = mapped_column(default=False)
    status: Mapped[options.CheckInStatus] = mapped_column(default=options.CheckInStatus.NOT_CHECKED_IN)
    longitude: Mapped[float] = mapped_column(nullable=True)
    latitude: Mapped[float] = mapped_column(nullable=True)
    address: Mapped[str] = mapped_column(nullable=True)
    duration: Mapped[timedelta] = mapped_column(Interval, nullable=True)

    check_in_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    check_out_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    user: Mapped["User"] = relationship(back_populates="attendance")

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped[Company] = relationship(back_populates="attendance")

    def __repr__(self):
        return f"User: {self.user.first_name} {self.user.last_name} | email: {self.user.email} | status: {self.status}"
    
    def calculate_duration(self):
        if self.check_in_time and self.check_out_time:
            self.duration = self.check_out_time - self.check_in_time
        return self.duration



class Distributor(DBBaseModel):
    __tablename__ = "distributors"

    name: Mapped[str] = mapped_column(String(128))
    phone: Mapped[str] = mapped_column(String(128))
    contact_person: Mapped[str] = mapped_column(String(128))
    # balance: Mapped[float] = mapped_column(default=0.0)
    location: Mapped[str] = mapped_column(String(128))

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped[Company] = relationship(back_populates="distributors")
    
    
# class Account(DBBaseModel):
#     __tablename__ = "accounts"

#     ...


number_sequence = Sequence("sale_number_sequence", start=1001)

class Product(DBBaseModel):
    __tablename__  = "products"

    name: Mapped[str] = mapped_column(index=True)
    sku: Mapped[str] = mapped_column()
    discription: Mapped[str] = mapped_column(String(128), nullable=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    category: Mapped["Category"] = relationship(back_populates="products")
    price: Mapped[float] = mapped_column(default=0.0)
    quantity: Mapped[float] = mapped_column(default=0.0)

    availabilty: Mapped[options.StockAvailability] = mapped_column(
        default=options.StockAvailability.OUT_OF_STOCK,
    )

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped["Company"] = relationship(back_populates="products")
    
    sales: Mapped[list["SalesProduct"]] = relationship(back_populates="product")
    
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    created_by: Mapped[User] = relationship(back_populates="product_created", foreign_keys=[created_by_id])

    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    changed_by: Mapped[User] = relationship(back_populates="product_changed", foreign_keys=[changed_by_id])

    regional_prices: Mapped[list["ProductRegionalPrice"]] = relationship(back_populates="product", cascade="all, delete-orphan")

    @validates("name")
    def make_uppercase(self, key, value):
        if value:
            return value.upper()
        # return value

    def __repr__(self):
        return f"Product: {self.name} | SKU: {self.sku}"



class Sales(DBBaseModel):
    __tablename__ = "sales"

    number: Mapped[int] = mapped_column(
        number_sequence,
        server_default=number_sequence.next_value()
    )
    invoice_number: Mapped[str] = mapped_column(String(256), nullable=True)

    sales_rep_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    sales_rep: Mapped["User"] = relationship(back_populates="sales")
    
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped["Company"] = relationship(back_populates="sales")

    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=True)
    customer: Mapped["Customer"] = relationship(back_populates="sale")

    products: Mapped[list["SalesProduct"]] = relationship(
        back_populates="sale", cascade="all, delete-orphan"
    )
    quantity: Mapped[float] = mapped_column(default=1)

    amount: Mapped[float] = mapped_column(default=0.0)
    total: Mapped[float] = mapped_column(default=0.0)
    # status: Mapped[options.SalesStatus] = mapped_column(
    #     default=options.SalesStatus.PENDING
    # )
    payment_method: Mapped[options.PaymentMethod] = mapped_column(
        default=options.PaymentMethod.BANK_TRANSFER
    )

    def __repr__(self):
        return f"Company: {self.company.name} | Invoice Number: {self.invoice_number}"
    

    

class SalesProduct(Base):
    __tablename__ = "sales_products"
    
    sales_id: Mapped[int] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"), primary_key=True, nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), primary_key=True, nullable=False)
    quantity: Mapped[float] = mapped_column(default=1.0)
    price: Mapped[float] = mapped_column(default=0.0)
    sales_product_total: Mapped[float] = mapped_column(default=0.0)
    sale: Mapped["Sales"] = relationship(back_populates="products")
    product: Mapped["Product"] = relationship(back_populates="sales")

    date_created = Column(DateTime(timezone=True), server_default=func.now())
    date_modified = Column(DateTime(timezone=True), nullable=True)

    def __str__(self):
        return f"{self.sales_id} | {self.sale.invoice_number}"
    



class Customer(DBBaseModel):
    __tablename__ = "customers"

    name: Mapped[str] = mapped_column(String(128), unique=True)
    type: Mapped[options.Customertype] = mapped_column(default=options.Customertype.WHOLESALER)
    contact_person: Mapped[str] = mapped_column(String(128))
    phone: Mapped[str] = mapped_column(String(128))
    email: Mapped[str] = mapped_column(String(128), nullable=True)
    address: Mapped[str] = mapped_column(String(128))
    tags: Mapped[list] = mapped_column(JSONB, nullable=True)
    notes: Mapped[str] = mapped_column(nullable=True)

    location_id: Mapped[int] = mapped_column(ForeignKey("location.id", ondelete="CASCADE"), nullable=True)
    location: Mapped["Location"] = relationship(back_populates="customer", uselist=False)

    assigned_rep_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    assigned_rep: Mapped[User] = relationship(back_populates="customers")

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped["Company"] = relationship(back_populates="customers")

    sale: Mapped[list["Sales"]] = relationship(back_populates="customer")

    distributor_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    distributor: Mapped[Optional["Customer"]] = relationship("Customer", back_populates="sub_customers", remote_side="Customer.id")
    sub_customers: Mapped[list["Customer"]] = relationship("Customer", back_populates="distributor")

    is_approved: Mapped[bool] = mapped_column(default=False, nullable=True)

    credit_amount: Mapped["CustomerCredit"] = relationship(back_populates="customer", uselist=False)
    customer_credit_payments: Mapped[list["CustomerCreditPayment"]] = relationship(back_populates="customer")

    

    
    def __str__(self):
        return f"{self.name} | {self.address}"


class AuditTrail(DBBaseModel):
    __tablename__ = "audit_trail"

    invoice: Mapped[str] = mapped_column(String(64), nullable=True)
    action: Mapped[options.Action] = mapped_column(default=options.Action.APPROVED, nullable=True)
    field: Mapped[str] = mapped_column(String(64), nullable=True)

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    company: Mapped["Company"] = relationship(back_populates="audit_trail")

    content_before: Mapped[float] = mapped_column(nullable=True)

    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    created_by: Mapped[User] = relationship(back_populates="audit_trail_created", foreign_keys=[created_by_id])

    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    changed_by: Mapped[User] = relationship(back_populates="audit_trail_changed", foreign_keys=[changed_by_id])

    before: Mapped[float] = mapped_column(nullable=True)
    after: Mapped[float] = mapped_column(nullable=True)
    total: Mapped[float] = mapped_column(nullable=True)

    def __str__(self):
        created = f"{self.created_by.first_name} {self.created_by.last_name}" if self.created_by else "N/A"
        changed = f"{self.changed_by.first_name} {self.changed_by.last_name}" if self.changed_by else "N/A"
        return f"{self.invoice} | created_by: {created} | changed_by: {changed}"




# class ProductAuditTrail(DBBaseModel):
#     __tablename__ = "product_audit_trail"

#     company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
#     company: Mapped["Company"] = relationship(back_populates="products")

#     changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
#     changed_by: Mapped[User] = relationship(back_populates="audit_trail_created", foreign_keys=[changed_by_id])

#     name: Mapped[str] = mapped_column(index=True)
#     sku: Mapped[str] = mapped_column()

#     price: Mapped[float] = mapped_column(default=0.0)
#     quantity: Mapped[float] = mapped_column(default=0.0)


class TokenBlacklist(Base):
    __tablename__ = "token_blacklist"

    id: Mapped[int] = mapped_column(primary_key=True)
    token: Mapped[str] = mapped_column(String, unique=True, index=True)
    date_created = Column(DateTime(timezone=True), server_default=func.now())


class BroadcastMessage(DBBaseModel):
    __tablename__ = "broadcast_message"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    company: Mapped["Company"] = relationship(back_populates="message")

    title: Mapped[str] = mapped_column(String(64), nullable=True)
    message: Mapped[str] = mapped_column(String(256), nullable=True)



class CustomerCredit(DBBaseModel):
    __tablename__ = "customer_credit"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    company: Mapped["Company"] = relationship(back_populates="credit_amount")

    amount: Mapped[float] = mapped_column(nullable=True)

    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), unique=True)
    customer: Mapped["Customer"] = relationship(back_populates="credit_amount")

    @property
    def customer_name(self):
        return self.customer.name

    @property
    def salesperson(self):
        return f"{self.customer.assigned_rep.first_name} {self.customer.assigned_rep.last_name}"

    @property
    def region(self):
        return f"{self.customer.assigned_rep.region}"

    @property
    def location(self):
        return f"{self.customer.location}"



class ProductRegionalPrice(DBBaseModel):
    __tablename__ = "product_regional_prices"
    __table_args__ = (
        UniqueConstraint("product_id", "region_id", name="uq_product_region_price"),
    )

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    company: Mapped["Company"] = relationship(back_populates="product_regional_price")

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    region_id: Mapped[int] = mapped_column(ForeignKey("regions.id", ondelete="CASCADE"))
    price: Mapped[float] = mapped_column(default=0.0)

    product: Mapped["Product"] = relationship(back_populates="regional_prices")
    region: Mapped["Region"] = relationship(back_populates="product_prices")

    @property
    def region_name(self) -> str:
        return self.region.name

    @property
    def product_name(self) -> str:
        return self.product.name

    @property
    def sku(self) -> str:
        return self.product.sku

    def __repr__(self):
        return f"{self.product.sku} @ {self.region.name} = {self.price}"



class CustomerCreditPayment(DBBaseModel):

    __tablename__ = "customer_credit_payments"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company: Mapped["Company"] = relationship(back_populates="customer_credit_payment")

    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"))
    customer: Mapped["Customer"] = relationship(back_populates="customer_credit_payments")

    amount: Mapped[float] = mapped_column(default=0.0)

    @property
    def customer_name(self):
        return self.customer.name

    def __repr__(self):
        return f"{self.customer.name} @ {self.amount}"

