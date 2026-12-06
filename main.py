import math
from fastapi import FastAPI, HTTPException, Header, Depends, status, Request, Response, Query
from typing import Union, List, Annotated, Optional
from database import SessionLocal, engine
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import String, select, or_, func, and_, cast
from sqlalchemy.exc import OperationalError, IntegrityError, ArgumentError
from fastapi.security import OAuth2PasswordBearer
import schemas
import models
import options
from datetime import date, datetime, time, timedelta, timezone
from fastapi.security import OAuth2PasswordRequestForm
from auth import create_access_token, hash_password, verify_password, verify_access_token, oauth2_scheme
from fastapi.middleware.cors import CORSMiddleware

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from starlette.requests import Request

from configurations import conf
from fastapi_mail import FastMail, MessageSchema, MessageType, NameEmail
from schemas import Settings

from utils import haversine_distance, is_outside_radius, _resolve_date_range, confirm_user, resolve_unit_price

from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.openapi.utils import get_openapi


import os
from os import environ

from dotenv import load_dotenv
load_dotenv()


# BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# load_dotenv(os.path.join(BASE_DIR, ".env"))


# models.Base.metadata.create_all(bind=engine)


limiter = Limiter(key_func=get_remote_address)



settings = Settings()

app = FastAPI(
    title="Erisco SFA API",
    redirect_slashes=True,

    # docs_url=None, # Disables the default public UI
    # redoc_url=None
)

# security = HTTPBasic()

# def authenticate(credentials: HTTPBasicCredentials = Depends(security)):
#     correct_username = "admin"
#     correct_password = "password"
    
#     if credentials.username != correct_username or credentials.password != correct_password:
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Incorrect username or password",
#             headers={"WWW-Authenticate": "Basic"},
#         )
#     return credentials.username

# @app.get("/docs", include_in_schema=False)
# async def get_swagger_documentation(username: str = Depends(authenticate)):
#     return get_swagger_ui_html(
#         openapi_url="/openapi.json",
#         title="Swagger UI"
#     )

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


origins = [
    # "http://localhost:5173",
    # "http://127.0.0.1:5173",
    "eriscosfa.com",
    "https://eriscosfa.com/",
    "https://eriscosfa.com",
    "eriscosfa.com/"

]


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        

@app.get("/")
def root():
    return {"message": "Erisco sfa"}





##################################### Company ########################################
@app.post("/company", response_model=schemas.CompanyRead, status_code=status.HTTP_201_CREATED, tags=["Company"])
@limiter.limit("5/minute")
def create_company(request: Request, payload: schemas.CompanyCreate, db: Session = Depends(get_db)):

    if payload.industry_id:
        industry = db.query(models.Industry).filter(models.Industry.id == payload.industry_id).first()
        if not industry:
            raise HTTPException(status_code=404, detail=f"Industry with id {payload.industry_id} not found")

    existing_company = db.query(models.Company).filter(models.Company.name == payload.name).first()
    if existing_company:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Company already exists"
        )

    company_data = payload.model_dump(exclude={"admin_first_name", "admin_last_name", "admin_email"})
    
    company = models.Company(**company_data)
    db.add(company)
    db.flush()
    # db.commit()
    db.refresh(company)

    user = models.User(
        email=payload.admin_email,
        first_name=payload.admin_first_name,
        last_name=payload.admin_last_name,
        role=options.Role.ADMIN.value,
        hashed_password=hash_password("adminpass1234"),
        company_id=company.id
    )
    company.email = payload.admin_email

    policy = models.Policy(
        geofence_tolerance=200,
        company_id=company.id
    )
    db.add(policy)

    db.add(user)
    db.commit()
    db.refresh(user)

    return company


@app.get("/company", response_model=List[schemas.CompanyRead], tags=["Company"])
@limiter.limit("20/minute")
def list_companies(request: Request, skip: int = 0, limit: int = 20, db: Session = Depends(get_db)):
    return db.query(models.Company).filter(models.Company.is_active == True).offset(skip).limit(limit).all()
 
 
@app.get("/company/{company_id}", response_model=schemas.CompanyRead, tags=["Company"])
@limiter.limit("20/minute")
def get_company(request: Request, company_id: int, db: Session = Depends(get_db)):
    company = db.query(models.Company).filter(models.Company.id == company_id, models.Company.is_active == True).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return company
 
 
@app.put("/company/{company_id}", response_model=schemas.CompanyRead, tags=["Company"])
@limiter.limit("5/minute")
def update_company(request: Request, company_id: int, payload: schemas.CompanyUpdate, db: Session = Depends(get_db)):
    company = db.query(models.Company).filter(models.Company.id == company_id, models.Company.is_active == True).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(company, key, value)
    db.commit()
    db.refresh(company)
    return company
 
 
@app.delete("/company/{company_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Company"])
@limiter.limit("5/minute")
def delete_company(request: Request, company_id: int, db: Session = Depends(get_db)):
    company = db.query(models.Company).filter(models.Company.id == company_id, models.Company.is_active == True).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    company.is_active = False  # soft delete
    db.commit()


##################################### User ########################################
@app.post("/token", response_model=schemas.Token, tags=["Auth"])
@limiter.limit("5/minute")
def login_for_access_token(request: Request, form_data: Annotated[OAuth2PasswordRequestForm, Depends()], db: Session=Depends(get_db)):
    
    user =  db.query(models.User).filter(models.User.email == form_data.username.lower()).first()

    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    elif user.is_active == False:
        raise HTTPException(
            status_code=status.HTTP_418_IM_A_TEAPOT,
            detail="Account Error, Contact your admin",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=settings.access_token_expire_in_minutes)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )

    user.last_login = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    return  schemas.Token(
        access_token=access_token,
        token_type="bearer",
        first_name=user.first_name,
        is_first_time=user.is_first_time
    )



def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], db: Session=Depends(get_db)):
    user_id = verify_access_token(token)
    if user_id is None:
       raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token, Please Login again",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    try:
        user_id_int = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = db.query(models.User).filter(models.User.id == user_id_int).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user


@app.get("/user/me", response_model=schemas.UserOut, tags=["User"])
@limiter.limit("20/minute")
def me(request: Request, current_user: Annotated[models.User, Depends(get_current_user)]):
    return current_user



@app.get("/companies-web", response_model=schemas.CompanyReadWeb, tags=["Company"])
@limiter.limit("20/minute")
def get_company(
    request: Request,
    # company_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db)
):
    company = db.query(models.Company).filter(
        models.Company.id == current_user.company_id,
        models.Company.is_active == True
    ).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    total_revenue = db.query(
        func.coalesce(func.sum(models.Sales.total), 0.0)
    ).filter(models.Sales.company_id == current_user.company_id).scalar() or 0.0

    company_data = schemas.CompanyReadWeb.model_validate(company)
    company_data.total_users = len(company.users)
    company_data.total_products = len(company.products)
    company_data.total_customers = len(company.customers)
    company_data.total_sales = len(company.sales)
    company_data.total_revenue = float(total_revenue)

    return company_data



@app.post("/register", status_code=status.HTTP_201_CREATED, response_model=schemas.UserOut, tags=["Auth"])
@limiter.limit("5/minute")
def register_user(request: Request, payload: schemas.UserCreate, current_user: Annotated[models.User, Depends(get_current_user)], db: Session=Depends(get_db)):
    company = db.query(models.Company).filter(models.Company.id == current_user.company_id, models.Company.is_active == True).first()
    # if not company:
    #     raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")

    existing = db.query(models.User).filter(models.User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    if current_user.role != options.Role.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="You are not allowed to perform this operation")
    
    user = models.User(
        email=str.lower(payload.email),
        first_name=payload.first_name,
        last_name=payload.last_name,
        role=payload.role,
        hashed_password=hash_password(payload.password),
        company_id=current_user.company_id,
        region_id=payload.region_id,
        staff_id=payload.staff_id,
        supervisor_id=payload.supervisor_id if payload.supervisor_id and payload.supervisor_id > 0 else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user



# @app.post("/inport-users", status_code=status.HTTP_201_CREATED, response_model=schemas.UserOut)
# def import_users():
#     ...



@app.get("/users", response_model=schemas.UserPaginatedResponse, tags=["User"])
@limiter.limit("20/minute")
def list_users(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    date_from: Optional[date] = Query(None, description="date from"),
    date_to: Optional[date] = Query(None, description="date to"),
    search: Optional[str] = Query(None, description="Search by name or email"),
    role: Optional[options.Role] = Query(None, description="Filter by role"),
    db: Session = Depends(get_db)
):
    query = db.query(models.User).filter(
        models.User.company_id == current_user.company_id
    )

    if search:
        search_term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                models.User.first_name.ilike(search_term),
                models.User.last_name.ilike(search_term),
                models.User.email.ilike(search_term),
                models.User.staff_id.ilike(search_term),
                models.User.user_location.ilike(search_term),
            )
        )

    if role:
        query = query.filter(models.User.role == role)

    date_filtered_query = query
    if date_from:
        date_filtered_query = date_filtered_query.filter(models.User.date_created >= date_from)
    if date_to:
        date_filtered_query = date_filtered_query.filter(models.User.date_created < date_to + timedelta(days=1))

    date_filtered_users = date_filtered_query.order_by(models.User.date_created.desc()).all()

    total = query.count()
    active_users = query.filter(models.User.is_active == True).count()
    inactive_users = total - active_users

    total = query.count()
    total_pages = math.ceil(total / page_size)
    offset = (page - 1) * page_size

    users = query.order_by(models.User.date_created.desc()).offset(offset).limit(limit).all()

    return {
        "total": total,
        "active_users": active_users,
        "inactive_users": inactive_users,
        "data": users,
        "date_filtered_data": date_filtered_users,
        "pagination": {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1,
        }
    }


@app.get("/users/company/{company_id}", response_model=List[schemas.UserOut], tags=["User"])
@limiter.limit("20/minute")
def list_users_by_company(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], company_id: int,  db: Session = Depends(get_db)):
    confirm_user(current_user.company_id, company_id)
    return db.query(models.User).filter(models.User.company_id == company_id, models.User.is_active == True).all()


@app.get("/users/{user_id}", response_model=schemas.UserOut, tags=["User"])
@limiter.limit("20/minute")
def get_user(request: Request, user_id: int, current_user: Annotated[models.User, Depends(get_current_user)],  db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.id == user_id, models.User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@app.patch("/users/{user_id}", response_model=schemas.UserOut, tags=["User"])
@limiter.limit("5/minute")
def update_user(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    user_id: int,
    payload: schemas.UserUpdate,
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(
        models.User.id == user_id,
        models.User.is_active == True
    ).first()
    
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if payload.region_id is not None:
        region = db.query(models.Region).filter(models.Region.id == payload.region_id).first()
        if not region:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Region not found")

    update_data = payload.model_dump(exclude_unset=True)

    if "password" in update_data:
        user.hashed_password = hash_password(update_data.pop("password"))

    if "location_id" in update_data:
        location_ids = update_data.pop("location_id")
        locations = db.query(models.Location).filter(models.Location.id.in_(location_ids)).all()
        if len(locations) != len(location_ids):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or more locations not found")
        user.locations = locations

    for key, value in update_data.items():
        setattr(user, key, value)

    db.commit()
    db.refresh(user)
    return user


@app.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["User"])
@limiter.limit("5/minute")
def delete_user(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], user_id: int,  db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.id == user_id, models.User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.is_active = False
    db.commit()


##################################### products ########################################
@app.post("/create-product", response_model=schemas.ProductRead, status_code=status.HTTP_201_CREATED, tags=["Products"])
@limiter.limit("5/minute")
def create_product(request: Request, payload: schemas.ProductCreate, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    company = db.query(models.Company).filter(models.Company.id == current_user.company_id, models.Company.is_active == True).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
 
    category = db.query(models.Category).filter(models.Category.id == payload.category_id, models.Category.is_active == True).first()
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
 
    # product = models.Product(**payload.model_dump())
    product = models.Product(
        company_id=current_user.company_id,
        name=payload.name,
        discription=payload.discription,
        sku=payload.sku,
        price=payload.price,
        quantity=payload.quantity,
        category_id=payload.category_id,
        created_by_id = current_user.id
    )

    if 0 < product.quantity < 20:
        product.availabilty = options.StockAvailability.LOW_STOCK.value
    elif product.quantity == 0:
        product.availabilty = options.StockAvailability.OUT_OF_STOCK.value
    else:
        product.availabilty = options.StockAvailability.IN_STOCK.value

    db.add(product)
    db.commit()
    db.refresh(product) 
    return product


@app.get("/get-products-web", response_model=schemas.ProductPaginatedResponse, tags=["Products"])
@limiter.limit("20/minute")
def list_products_web(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    skip: Optional[int] = Query(default=None, ge=0),
    limit: Optional[int] = Query(default=None, ge=1, le=100),
    date_from: Optional[date] = Query(None, description="date from"),
    date_to: Optional[date] = Query(None, description="date to"),
    search: Optional[str] = Query(None, description="Search by product name, code, category, description"),
    db: Session = Depends(get_db)
):
    if current_user.role == options.Role.SUPERUSER:
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to view products. Contact the admin"
        )

    query = db.query(models.Product).filter(
        models.Product.is_active == True,
        models.Product.company_id == current_user.company_id
    )

    if search:
        search_term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                models.Product.name.ilike(search_term),
                models.Product.discription.ilike(search_term),
                cast(models.Product.category, String).ilike(search_term)
            )
        )

    if date_from:
        query = query.filter(models.Product.date_created >= date_from)
    if date_to:
        query = query.filter(models.Product.date_created < date_to + timedelta(days=1))

    effective_limit = limit if limit is not None else page_size
    if skip is not None:
        effective_offset = skip
        effective_page = (skip // effective_limit) + 1
    else:
        effective_page = page
        effective_offset = (page - 1) * effective_limit

    total = query.count()
    total_pages = math.ceil(total / effective_limit) if total > 0 else 0

    products = (
        query.order_by(models.Product.name.asc())
        .offset(effective_offset)
        .limit(effective_limit)
        .all()
    )

    return {
        "data": products,
        "date_filtered_data": products,  # Returns paginated products respecting date filters
        "pagination": {
            "total": total,
            "page": effective_page,
            "page_size": effective_limit,
            "total_pages": total_pages,
            "has_next": effective_page < total_pages,
            "has_previous": effective_page > 1,
        }
    }



@app.get("/get-products", response_model=List[schemas.ProductRead], tags=["Products"])
@limiter.limit("20/minute")
def list_products(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    # skip: int = Query(0, ge=0),
    # limit: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(
        None,
        description="Search by product name, code, category, description"
    ),
    db: Session = Depends(get_db)
):
    query =  db.query(models.Product).filter(
        models.Product.is_active == True,
        models.Product.company_id == current_user.company_id
    )

    if search:
        search_term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                models.Product.name.ilike(search_term),
                cast(models.Product.sales, String).ilike(search_term),
                models.Product.discription.ilike(search_term),
            )
        )
    products = query.order_by(models.Product.name.asc()).all()

    return products


@app.get("/product-summaries", response_model=schemas.ProductSummary, tags=["Products"])
@limiter.limit("20/minute")
def product_summary(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db)
):
    query =  db.query(models.Product).filter(
        models.Product.is_active == True,
        models.Product.company_id == current_user.company_id
    )

    count_of_product = query.count()
    total_value = query.with_entities(func.sum(models.Product.price)).scalar() or 0.0
    low_stock_items = query.filter(models.Product.availabilty == options.StockAvailability.LOW_STOCK).count()
    out_of_stock = query.filter(models.Product.availabilty == options.StockAvailability.OUT_OF_STOCK).count()

    today = datetime.now(timezone.utc).date()

    products_sold_today = db.query(models.SalesProduct.product_id).join(
        models.Sales, models.Sales.id == models.SalesProduct.sales_id
    ).filter(
        func.date(models.Sales.date_created) == today,
        models.Sales.company_id == current_user.company_id
    ).distinct().count()

    outflow_today_percentage = round((products_sold_today / count_of_product) * 100, 2) if count_of_product > 0 else 0.0
    
    return {
        "count_of_product": count_of_product,
        "total_value": total_value,
        "outflow_today_percentage": outflow_today_percentage,
        "low_stock_items": low_stock_items,
        "out_of_stock": out_of_stock
    }



@app.get("/product/{company_id}", response_model=List[schemas.ProductRead], tags=["Products"])
@limiter.limit("20/minute")
def list_products_by_company(request: Request, company_id: int, db: Session = Depends(get_db)):
    return db.query(models.Product).filter(models.Product.company_id == company_id, models.Product.is_active == True).all()
 
 
@app.get("/product/{category_id}", response_model=List[schemas.ProductRead], tags=["Products"])
@limiter.limit("20/minute")
def list_products_by_category(request: Request, category_id: int, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):

    return db.query(models.Product).filter(
        models.Product.category_id == category_id,
        models.Product.is_active == True,
        models.Product.company_id == current_user.company_id,
    ).all()
 
 
@app.get("/product/{product_id}", response_model=schemas.ProductRead, tags=["Products"])
@limiter.limit("20/minute")
def get_product(request: Request, product_id: int, db: Session = Depends(get_db)):
    product = db.query(models.Product).filter(models.Product.id == product_id, models.Product.is_active == True).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return product
 
 
@app.put("/product/{product_id}", response_model=schemas.ProductRead, tags=["Products"])
@limiter.limit("5/minute")
def update_product(request: Request, product_id: int, payload: schemas.ProductUpdate, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    product = db.query(models.Product).filter(models.Product.id == product_id, models.Product.is_active == True).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(product, key, value)

    if 0 < product.quantity < 20:
        product.availabilty = options.StockAvailability.LOW_STOCK.value
    elif product.quantity == 0:
        product.availabilty = options.StockAvailability.OUT_OF_STOCK.value
    else:
        product.availabilty = options.StockAvailability.IN_STOCK.value

    product.changed_by_id = current_user.id
    product.date_modified = datetime.now()
        
    db.commit()
    db.refresh(product)
    return product
 
 
@app.delete("/product/{product_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Products"])
@limiter.limit("5/minute")
def delete_product(request: Request, product_id: int, db: Session = Depends(get_db)):
    product = db.query(models.Product).filter(models.Product.id == product_id, models.Product.is_active == True).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    product.is_active = False
    db.commit()



@app.post(
    "/products/{product_id}/regional-prices",
    response_model=schemas.RegionalPriceResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Products"],
)
@limiter.limit("20/minute")
def create_regional_price(
    request: Request,
    product_id: int,
    payload: schemas.RegionalPriceCreate,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    product = (
        db.query(models.Product)
        .filter(
            models.Product.id == product_id,
            models.Product.company_id == current_user.company_id,
        )
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    region = (
        db.query(models.Region)
        .filter(
            models.Region.id == payload.region_id,
            models.Region.company_id == current_user.company_id,
        )
        .first()
    )
    if not region:
        raise HTTPException(status_code=404, detail="Region not found")

    existing = (
        db.query(models.ProductRegionalPrice)
        .filter_by(product_id=product_id, region_id=payload.region_id)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A price for this product in this region already exists. Use PATCH/PUT to update it.",
        )

    regional_price = models.ProductRegionalPrice(
        company_id=current_user.company_id,
        product_id=product_id,
        region_id=payload.region_id,
        price=payload.price,
    )
    db.add(regional_price)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A price for this product in this region already exists. Use PATCH/PUT to update it.",
        )

    db.refresh(regional_price)
    return regional_price

@app.patch(
    "/products/{product_id}/regional-prices/{regional_price_id}",
    response_model=schemas.RegionalPriceResponse,
    status_code=status.HTTP_200_OK,
    tags=["Products"],
)
@limiter.limit("20/minute")
def update_regional_price(
    request: Request,
    product_id: int,
    regional_price_id: int,
    payload: schemas.RegionalPriceUpdate,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    regional_price = (
        db.query(models.ProductRegionalPrice)
        .filter(
            models.ProductRegionalPrice.id == regional_price_id,
            models.ProductRegionalPrice.product_id == product_id,
            models.ProductRegionalPrice.company_id == current_user.company_id,
        )
        .first()
    )
    if not regional_price:
        raise HTTPException(status_code=404, detail="Regional price not found")

    regional_price.price = payload.price

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A price for this product in this region already exists.",
        )

    db.refresh(regional_price)
    return regional_price


@app.get(
    "/products/{product_id}/regional-prices",
    response_model=list[schemas.RegionalPriceResponse],
    tags=["Products"],
)
def get_regional_prices(
    product_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    return (
        db.query(models.ProductRegionalPrice)
        .join(models.Region)
        .filter(models.ProductRegionalPrice.product_id == product_id)
        .all()
    )


@app.get(
    "/companies/{company_id}/product-regional-prices",
    response_model=schemas.PaginatedRegionalPriceResponse[schemas.RegionalPriceResponse],
    tags=["Products"],
)
def list_regional_prices_by_company(
    company_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    offset = (page - 1) * size

    base_query = select(models.ProductRegionalPrice).where(
        models.ProductRegionalPrice.company_id == company_id
    )

    total = db.scalar(
        select(func.count())
        .select_from(models.ProductRegionalPrice)
        .where(models.ProductRegionalPrice.company_id == company_id)
    )

    result = db.execute(
        base_query
        .options(
            selectinload(models.ProductRegionalPrice.product),
            selectinload(models.ProductRegionalPrice.region),
        )
        .order_by(models.ProductRegionalPrice.id)
        .offset(offset)
        .limit(size)
    )
    items = result.scalars().all()

    return schemas.PaginatedRegionalPriceResponse(
        items=items,
        total=total,
        page=page,
        size=size,
        pages=(total + size - 1) // size if total else 0,
    )



##################################### Locations ########################################
@app.post("/locations", response_model=schemas.LocationRead, status_code=status.HTTP_201_CREATED, tags=["Locations"])
@limiter.limit("5/minute")
def create_location(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], payload: schemas.LocationCreate,  db: Session = Depends(get_db)):
    # user = db.query(models.User).filter(models.User.id == payload.user_id, models.User.is_active == True).first()
    company = db.query(models.Company).filter(models.Company.id == current_user.company_id, models.Company.is_active == True).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found or not Active")
 
    location = models.Location(
        name=payload.name,
        type=payload.type,
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        geofence_radius=payload.longitude,
        user_id=current_user.id,
        company_id=current_user.company_id,
        region_id=payload.region_id
    )
    db.add(location)
    db.commit()
    db.refresh(location)
    return location
 
 
@app.get("/locations", response_model=List[schemas.LocationRead], tags=["Locations"])
@limiter.limit("20/minute")
def list_locations(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db)
):
    
    if current_user.role == options.Role.SUPERUSER: # this superuser is for the HR and does not have admin privilages.
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to view customers. Contact the admin"
        )
    

    query = (
        db.query(models.Location)
        .filter(
            models.Location.is_active == True,
            models.Location.company_id == current_user.company_id
        )
        .order_by(models.Location.date_created.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return query
 
 
@app.get("/locations/company/{company_id}", response_model=List[schemas.LocationRead], tags=["Locations"])
@limiter.limit("20/minute")
def list_locations_by_company(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], company_id: int, db: Session = Depends(get_db)):
    return db.query(models.Location).filter(models.Location.company_id == company_id, models.Location.is_active == True).all()
 
 
@app.get("/locations/user/{user_id}", response_model=List[schemas.LocationRead], tags=["Locations"])
@limiter.limit("20/minute")
def list_locations_by_user(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], user_id: int, db: Session = Depends(get_db)):
    return db.query(models.Location).filter(models.Location.user_id == user_id, models.Location.is_active == True).all()
 
 
@app.get("/locations/{location_id}", response_model=schemas.LocationRead, tags=["Locations"])
@limiter.limit("20/minute")
def get_location(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], location_id: int, db: Session = Depends(get_db)):
    location = db.query(models.Location).filter(models.Location.id == location_id, models.Location.is_active == True).first()
    if not location:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found")
    return location
 
 
@app.patch("/locations/{location_id}", response_model=schemas.LocationRead, tags=["Locations"])
@limiter.limit("5/minute")
def update_location(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], location_id: int, payload: schemas.LocationUpdate, db: Session = Depends(get_db)):
    location = db.query(models.Location).filter(models.Location.id == location_id, models.Location.is_active == True).first()
    if not location:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(location, key, value)
    db.commit()
    db.refresh(location)
    return location
 
 
@app.delete("/locations/{location_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Locations"])
@limiter.limit("5/minute")
def delete_location(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], location_id: int, db: Session = Depends(get_db)):
    location = db.query(models.Location).filter(models.Location.id == location_id, models.Location.is_active == True).first()
    if not location:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found")
    location.is_active = False
    db.commit()


##################################### categories ########################################
@app.post("/categories", response_model=schemas.CategoryRead, status_code=status.HTTP_201_CREATED, tags=["Categories"])
@limiter.limit("5/minute")
def create_category(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], payload: schemas.CategoryCreate, db: Session = Depends(get_db)):
    company = db.query(models.Company).filter(models.Company.id == current_user.company_id, models.Company.is_active == True).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
 
    # category = models.Category(**payload.model_dump())
    category = models.Category(
        name=payload.name,
        company_id=current_user.company_id
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category
 
 
@app.get("/categories", response_model=List[schemas.CategoryRead] , tags=["Categories"])
@limiter.limit("20/minute")
def list_categories(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], skip: int = 0, limit: int = 20, db: Session = Depends(get_db)):
    return db.query(models.Category).filter(models.Category.is_active == True, models.Category.company_id == current_user.company_id).offset(skip).limit(limit).all()
 
 
@app.get("/categories/company/{company_id}", response_model=List[schemas.CategoryRead], tags=["Categories"])
@limiter.limit("20/minute")
def list_categories_by_company(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], company_id: int, db: Session = Depends(get_db)):
    return db.query(models.Category).filter(models.Category.company_id == company_id, models.Category.is_active == True).all()
 
 
@app.get("/categories/{category_id}", response_model=schemas.CategoryRead, tags=["Categories"])
@limiter.limit("20/minute")
def get_category(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], category_id: int, db: Session = Depends(get_db)):
    category = db.query(models.Category).filter(models.Category.id == category_id, models.Category.is_active == True).first()
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    return category
 
 
@app.put("/categories/{category_id}", response_model=schemas.CategoryRead, tags=["Categories"])
@limiter.limit("5/minute")
def update_category(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], category_id: int, payload: schemas.CategoryCreate, db: Session = Depends(get_db)):
    category = db.query(models.Category).filter(schemas.Category.id == category_id, models.Category.is_active == True).first()
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(category, key, value)
    db.commit()
    db.refresh(category)
    return category
 
 
@app.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Categories"])
@limiter.limit("5/minute")
def delete_category(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], category_id: int, db: Session = Depends(get_db)):
    category = db.query(models.Category).filter(models.Category.id == category_id, models.Category.is_active == True, models.Category.company_id==current_user.comapny_id).first()
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    category.is_active = False
    db.commit()


##################################### policy ########################################
@app.post("/policy", response_model=schemas.PolicyRead, status_code=status.HTTP_201_CREATED, tags=["Policy"])
@limiter.limit("5/minute")
def create_policy(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], payload: schemas.PolicyCreate, db: Session = Depends(get_db)):
    company = db.query(models.Company).filter(models.Company.id == payload.company_id, models.Company.is_active == True).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    
    if current_user.company_id != company.id:
        raise HTTPException(status_code=status.HTTP_418_IM_A_TEAPOT, detail="You are not authorized")
 
    policy = models.Policy(**payload.model_dump())
    db.add(policy)
    db.commit()
    db.refresh(policy)
    return policy
 
 
@app.get("/policy", response_model=List[schemas.PolicyRead], tags=["Policy"])
@limiter.limit("20/minute")
def list_policies(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], skip: int = 0, limit: int = 20, db: Session = Depends(get_db)):
    return db.query(models.Policy).filter(models.Policy.is_active == True).offset(skip).limit(limit).all()
 
 
@app.get("/policy/company/{company_id}", response_model=List[schemas.PolicyRead], tags=["Policy"])
@limiter.limit("20/minute")
def list_policies_by_company(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], company_id: int, db: Session = Depends(get_db)):
    return db.query(models.Policy).filter(models.Policy.company_id == company_id, models.Policy.is_active == True).all()
 
 
@app.get("/policy/{policy_id}", response_model=schemas.PolicyRead, tags=["Policy"])
@limiter.limit("20/minute")
def get_policy(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], policy_id: int, db: Session = Depends(get_db)):
    policy = db.query(models.Policy).filter(models.Policy.id == policy_id, models.Policy.is_active == True).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    return policy
 
 
@app.patch("/policy/{policy_id}", response_model=schemas.PolicyRead, tags=["Policy"])
@limiter.limit("5/minute")
def update_policy(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], policy_id: int, payload: schemas.PolicyUpdate, db: Session = Depends(get_db)):
    policy = db.query(models.Policy).filter(models.Policy.id == policy_id, models.Policy.is_active == True).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(policy, key, value)
    db.commit()
    db.refresh(policy)
    return policy
 
 
@app.delete("/policy/{policy_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Policy"])
@limiter.limit("5/minute")
def delete_policy(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], policy_id: int, db: Session = Depends(get_db)):
    policy = db.query(models.Policy).filter(models.Policy.id == policy_id, models.Policy.is_active == True).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    policy.is_active = False
    db.commit()


CUTOFF = time(9, 0) 
##################################### Attendance ########################################
@app.post("/attendance", response_model=schemas.AttendanceResponse, status_code=status.HTTP_201_CREATED, tags=["Attendance"])
@limiter.limit("5/minute")
def create_attendance(request: Request, payload: schemas.AttendanceCreate, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    attendance = models.Attendance(**payload.model_dump())

    if attendance.check_in and not attendance.check_out:
        attendance.check_in_time = datetime.now()
        attendance.status = options.CheckInStatus.CHECKED_IN.value
    elif attendance.check_in and attendance.check_out:
        attendance.status = options.CheckInStatus.CHECKED_OUT.value
    elif not attendance.check_in and attendance.check_out:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You did not check in")

    db.add(attendance)
    db.commit()
    db.refresh(attendance)
    return attendance


LATE_CHECKIN_HOUR = 9

@app.get("/attendance", response_model=schemas.paginatedAttendanceResponse, tags=["Attendance"])
@limiter.limit("20/minute")
def get_all_attendance(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    date_from: Optional[date] = Query(None, description="date from"),
    date_to: Optional[date] = Query(None, description="date to"),
    search: Optional[str] = Query(None, description="Search by name, email, phone"),
    today_only: bool = Query(False, description="Filter attendance for today only"),
    user_id: Optional[int] = Query(None, description="Filter by user id"),
    db: Session = Depends(get_db)
):
    if current_user.role == options.Role.ADMIN.value:
        attendance = db.query(models.Attendance).join(
            models.User, models.Attendance.user_id == models.User.id
        ).filter(
            models.Attendance.company_id == current_user.company_id,
        )
    elif current_user.role == options.Role.SALES_PERSON.value:
        attendance = db.query(models.Attendance).join(
            models.User, models.Attendance.user_id == models.User.id
        ).filter(
            models.Attendance.user_id == current_user.id
        )
    elif current_user.role == options.Role.SUPERVISOR.value:
        subordinate_ids = db.query(models.User.id).filter(
            models.User.supervisor_id == current_user.id
        )
        attendance = db.query(models.Attendance).join(
            models.User, models.Attendance.user_id == models.User.id
        ).filter(
            models.Attendance.user_id.in_(subordinate_ids)
        )
    else:
        raise HTTPException(status_code=403, detail="You are not allowed to view attendance")
    
    if user_id:
        attendance = attendance.filter(models.Attendance.user_id == user_id)
        # today_count = attendance.count() 

    if search:
        search_term = f"%{search.strip()}%"
        attendance = attendance.filter(
            or_(
                models.User.first_name.ilike(search_term),
                models.User.last_name.ilike(search_term),
                models.User.email.ilike(search_term),
                models.User.phone.ilike(search_term),
            )
        )

    today = date.today()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())

    if today_only:
        attendance = attendance.filter(
            models.Attendance.date_created >= today_start,
            models.Attendance.date_created <= today_end,
        )

    total_checkins_today = attendance.filter(
        models.Attendance.check_in == True,
        models.Attendance.date_created >= today_start,
        models.Attendance.date_created <= today_end,
    ).count()

    late_checkin_threshold = datetime.combine(today, time(LATE_CHECKIN_HOUR, 0, 0))

    total_late_checkins = attendance.filter(
        models.Attendance.check_in == True,
        models.Attendance.date_created >= today_start,
        models.Attendance.date_created <= today_end,
        models.Attendance.check_in_time > late_checkin_threshold,
    ).count()

    total_missed_checkouts = attendance.filter(
        models.Attendance.check_in == True,
        models.Attendance.date_created >= today_start,
        models.Attendance.date_created <= today_end,
        models.Attendance.check_out_time.is_(None),
    ).count()

    todays_checkins = attendance.filter(
        models.Attendance.check_in == True,
        models.Attendance.date_created >= today_start,
        models.Attendance.date_created <= today_end,
        models.Attendance.latitude.isnot(None),
        models.Attendance.longitude.isnot(None),
    ).all()

    # Date range filtered query (no pagination)
    date_filtered_query = attendance
    if date_from:
        date_filtered_query = date_filtered_query.filter(models.Attendance.date_created >= date_from)
    if date_to:
        date_filtered_query = date_filtered_query.filter(models.Attendance.date_created < date_to + timedelta(days=1))

    date_filtered_attendance = date_filtered_query.order_by(models.Attendance.date_created.desc()).all()

    user_ids = list({a.user_id for a in todays_checkins})
    locations_by_user: dict[int, list] = {}
    if user_ids:
        all_locations = db.query(models.Location).filter(
            models.Location.user_id.in_(user_ids)
        ).all()
        for loc in all_locations:
            locations_by_user.setdefault(loc.user_id, []).append(loc)

    total_outside_radius = sum(
        1 for a in todays_checkins
        if is_outside_radius(a, locations_by_user.get(a.user_id, []))
    )

    total = attendance.count()
    total_pages = math.ceil(total / page_size)
    offset = (page - 1) * page_size

    attendance = attendance.order_by(models.Attendance.date_created.desc()).offset(offset).limit(page_size).all()

    return {
        "data": attendance,
        # "today_count": today_count,
        "date_filtered_data": date_filtered_attendance,
        "total_checkins_today": total_checkins_today,
        "total_late_checkins": total_late_checkins,
        "total_missed_checkouts": total_missed_checkouts,
        "total_outside_radius": 0,
        "pagination": {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1,
        },
    }


@app.get("/attendance/late-checkins", response_model=List[schemas.AttendanceResponse], tags=["Attendance"])
@limiter.limit("20/minute")
def get_today_late_checkins(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    search: Optional[str] = Query(None, description="Search by name, email, phone"),
    user_id: Optional[int] = Query(None, description="Filter by user id"),
    db: Session = Depends(get_db)
):

    if current_user.role == options.Role.ADMIN.value:
        attendance = db.query(models.Attendance).join(
            models.User, models.Attendance.user_id == models.User.id
        ).filter(
            models.Attendance.company_id == current_user.company_id,
        )
    elif current_user.role == options.Role.SALES_PERSON.value:
        attendance = db.query(models.Attendance).join(
            models.User, models.Attendance.user_id == models.User.id
        ).filter(
            models.Attendance.user_id == current_user.id
        )
    elif current_user.role == options.Role.SUPERVISOR.value:
        subordinate_ids = db.query(models.User.id).filter(
            models.User.supervisor_id == current_user.id
        )
        attendance = db.query(models.Attendance).join(
            models.User, models.Attendance.user_id == models.User.id
        ).filter(
            models.Attendance.user_id.in_(subordinate_ids)
        )
    else:
        raise HTTPException(status_code=403, detail="You are not allowed to view attendance")

    if search:
        search_term = f"%{search.strip()}%"
        attendance = attendance.filter(
            or_(
                models.User.first_name.ilike(search_term),
                models.User.last_name.ilike(search_term),
                models.User.email.ilike(search_term),
                models.User.phone.ilike(search_term),
            )
        )

    today = date.today()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())

    late_checkin_threshold = datetime.combine(today, time(LATE_CHECKIN_HOUR, 0, 0))

    late_checkins = attendance.filter(
        models.Attendance.check_in == True,
        models.Attendance.date_created >= today_start,
        models.Attendance.date_created <= today_end,
        models.Attendance.check_in_time > late_checkin_threshold,
    ).all()
    
    return late_checkins


@app.get("/attendance/first-checkins", response_model=List[schemas.AttendanceResponse], tags=["Attendance"])
@limiter.limit("20/minute")
def today_first_checkins(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    search: Optional[str] = Query(None, description="Search by name, email, phone"),
    user_id: Optional[int] = Query(None, description="Filter by user id"),
    db: Session = Depends(get_db)
):

    if current_user.role == options.Role.ADMIN.value:
        attendance = db.query(models.Attendance).join(
            models.User, models.Attendance.user_id == models.User.id
        ).filter(
            models.Attendance.company_id == current_user.company_id,
        )
    elif current_user.role == options.Role.SALES_PERSON.value:
        attendance = db.query(models.Attendance).join(
            models.User, models.Attendance.user_id == models.User.id
        ).filter(
            models.Attendance.user_id == current_user.id
        )
    elif current_user.role == options.Role.SUPERVISOR.value:
        subordinate_ids = db.query(models.User.id).filter(
            models.User.supervisor_id == current_user.id
        )
        attendance = db.query(models.Attendance).join(
            models.User, models.Attendance.user_id == models.User.id
        ).filter(
            models.Attendance.user_id.in_(subordinate_ids)
        )
    else:
        raise HTTPException(status_code=403, detail="You are not allowed to view attendance")

    if search:
        search_term = f"%{search.strip()}%"
        attendance = attendance.filter(
            or_(
                models.User.first_name.ilike(search_term),
                models.User.last_name.ilike(search_term),
                models.User.email.ilike(search_term),
                models.User.phone.ilike(search_term),
            )
        )

    today = date.today()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())

    first_checkin_subquery = db.query(
        models.Attendance.user_id,
        func.min(models.Attendance.check_in_time).label("first_checkin_time")
    ).filter(
        models.Attendance.company_id == current_user.company_id,
        models.Attendance.check_in == True,
        models.Attendance.date_created >= today_start,
        models.Attendance.date_created <= today_end,
        models.Attendance.check_in_time.isnot(None),
    ).group_by(models.Attendance.user_id).subquery()

    first_checkins_today = db.query(models.Attendance).join(
        first_checkin_subquery,
        and_(
            models.Attendance.user_id == first_checkin_subquery.c.user_id,
            models.Attendance.check_in_time == first_checkin_subquery.c.first_checkin_time,
        )
    ).all()
    return first_checkins_today


@app.get("/attendance/{attendance_id}", response_model=schemas.AttendanceResponse, tags=["Attendance"])
@limiter.limit("20/minute")
def get_attendance(request: Request, attendance_id: int, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    attendance = db.query(models.Attendance).filter(models.Attendance.id == attendance_id).first()
    if not attendance:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attendance record not found")
    return attendance


@app.get("/attendance/user/", response_model=List[schemas.AttendanceResponse], tags=["Attendance"])
@limiter.limit("20/minute")
def get_attendance_by_user(request: Request, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    return db.query(models.Attendance).filter(models.Attendance.user_id == current_user.id).all()


@app.get("/attendance/user/{user_id}", response_model=schemas.AttendanceByUserResponse, tags=["Attendance"])
@limiter.limit("20/minute")
def get_attendance_by_user(
    request: Request,
    user_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    date_from: Optional[date] = Query(None, description="date from"),
    date_to: Optional[date] = Query(None, description="date to"),
    db: Session = Depends(get_db)
):
    query = db.query(models.Attendance).filter(
        models.Attendance.user_id == user_id,
        models.Attendance.check_in == True,
    )

    if date_from:
        query = query.filter(models.Attendance.date_created >= date_from)
    if date_to:
        query = query.filter(models.Attendance.date_created < date_to + timedelta(days=1))

    attendance_records = query.all()

    daily_checkins: dict[str, int] = {}
    for record in attendance_records:
        day = record.date_created.strftime("%Y-%m-%d")
        daily_checkins[day] = daily_checkins.get(day, 0) + 1

    daily_summary = [
        {"date": day, "checkins": count}
        for day, count in sorted(daily_checkins.items())
    ]

    return {
        "user_id": user_id,
        "total_checkins": len(attendance_records),
        "daily_summary": daily_summary,
        "records": attendance_records,
    }




@app.get("/attendance/company/{company_id}", response_model=List[schemas.AttendanceResponse], tags=["Attendance"])
@limiter.limit("20/minute")
def get_attendance_by_company(request: Request, company_id: int, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    return db.query(models.Attendance).filter(models.Attendance.company_id == company_id).all()


@app.patch("/attendance/{attendance_id}", response_model=schemas.AttendanceResponse, tags=["Attendance"])
@limiter.limit("5/minute")
def update_attendance(request: Request, attendance_id: int, current_user: Annotated[models.User, Depends(get_current_user)], payload: schemas.AttendanceUpdate, db: Session = Depends(get_db)):
    attendance = db.query(models.Attendance).filter(models.Attendance.id == attendance_id).first()
    if not attendance:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attendance record not found")
    
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(attendance, field, value)

    if attendance.check_in and payload.check_out == True:
        attendance.check_out_time = datetime.now()
        attendance.status = options.CheckInStatus.CHECKED_OUT.value
    elif attendance.check_out == False and payload.check_in == True:
        attendance.status = options.CheckInStatus.CHECKED_IN.value
    
    db.commit()
    db.refresh(attendance)
    return attendance


@app.delete("/attendance/{attendance_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Attendance"])
@limiter.limit("5/minute")
def delete_attendance(request: Request, attendance_id: int, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    attendance = db.query(models.Attendance).filter(models.Attendance.id == attendance_id).first()
    if not attendance:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attendance record not found")
    
    attendance.is_active == False
    db.commit()





##################################### sales ########################################
@app.post("/sales", response_model=schemas.SalesResponse, status_code=status.HTTP_201_CREATED, tags=["Sales"])
@limiter.limit("5/minute")
def create_sale(
    request: Request,
    payload: schemas.SalesCreate,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db)
):
    
    MAXIMUM_RETRIES = 3
    total = 0.0

    customer = db.query(models.Customer).get(payload.customer_id)
    if not customer or not customer.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer not found"
        )

    # elif not customer.is_approved:
    #     raise HTTPException(
    #         status_code=status.HTTP_428_PRECONDITION_REQUIRED,
    #         detail=f"Customer is yet to be approved. Please contact your supervisor or admin"
    #     )

    for attempt in range(MAXIMUM_RETRIES):
        try:
            sale = models.Sales(
                sales_rep_id=current_user.id,
                company_id=current_user.company_id,
            )
            db.add(sale)
            db.flush()

            for item in payload.products:
                product = (
                    db.query(models.Product)
                    .filter(models.Product.id == item.product_id)
                    .with_for_update()
                    .first()
                )
                if not product:
                    raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")

                if product.quantity < item.quantity:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"{product.name} does not have enough stock to complete the sale"
                    )

                base_price = resolve_unit_price(db, product, current_user.region_id)
                unit_price = base_price if item.price == 0.0 else item.price

                sale_product = models.SalesProduct(
                    sales_id=sale.id,
                    product_id=item.product_id,
                    quantity=item.quantity,
                    price=unit_price,
                    sales_product_total=item.quantity * unit_price,
                )
                total += unit_price * item.quantity
                db.add(sale_product)

                product.quantity -= item.quantity
                if 0 < product.quantity < 20:
                    product.availabilty = options.StockAvailability.LOW_STOCK.value
                elif product.quantity == 0:
                    product.availabilty = options.StockAvailability.OUT_OF_STOCK.value
                else:
                    product.availabilty = options.StockAvailability.IN_STOCK.value

                db.add(product)

            # --- Credit check happens ONCE, after the sale total is final ---
            if payload.payment_method == options.PaymentMethod.CREDIT:
                if total > 300_000.00:
                    raise HTTPException(
                        status_code=status.HTTP_406_NOT_ACCEPTABLE,
                        detail="Credit sales can not amount to NGN300,000"
                    )

                # Lock the credit row itself to prevent concurrent sales
                # from both reading a stale balance.
                credit = (
                    db.query(models.CustomerCredit)
                    .filter(models.CustomerCredit.customer_id == customer.id)
                    .with_for_update()
                    .first()
                )
                if credit is None:
                    credit = models.CustomerCredit(
                        customer_id=customer.id,
                        company_id=customer.company_id,
                        amount=0.0,
                    )
                    db.add(credit)
                    db.flush()

                if credit.amount + total > 300_000.00:
                    raise HTTPException(
                        status_code=status.HTTP_406_NOT_ACCEPTABLE,
                        detail=f"Customer's credit is {credit.amount}; adding this sale would exceed NGN300,000"
                    )

                credit.amount += total

            sale.total = total
            sale.invoice_number = f"INV-{sale.number}"
            sale.customer_id = payload.customer_id

            db.commit()   # single commit for the whole sale
            db.refresh(sale)
            return sale

        except HTTPException:
            db.rollback()
            raise

        except (OperationalError, IntegrityError) as err:
            db.rollback()
            print(f"Attempt {attempt + 1} failed: {err}")
            if attempt == MAXIMUM_RETRIES - 1:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Service busy, please try again shortly"
                )
            continue

        
  
@app.get("/sales", response_model=schemas.PaginatedSalesResponse, tags=["Sales"])
@limiter.limit("20/minute")
def get_all_sales(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by customer name, invoice number, product name, customer Phone, SKU, and notes"),
    # status: Optional[options.SalesStatus] = Query(None, description="Filter by status"),
    sales_rep_id: Optional[int] = Query(None, description="Filter by sales rep"),
    date_from: Optional[date] = Query(None, description="Filter from date (YYYY-MM-DD)"),
    date_to: Optional[date] = Query(None, description="Filter to date (YYYY-MM-DD)"),
    export_date_from: Optional[date] = Query(None),
    export_date_to: Optional[date] = Query(None),
    date_range: Optional[options.DateRangeFilter] = Query(None, description="Date range filter"),
):
    if current_user.role == options.Role.ADMIN.value:
        base_query =  db.query(models.Sales).filter(models.Sales.company_id==current_user.company_id)

    elif current_user.role == options.Role.SALES_PERSON.value:
        base_query =  db.query(models.Sales).filter(models.Sales.sales_rep_id==current_user.id)

    elif current_user.role == options.Role.SUPERVISOR.value:
        subordinate_ids = db.query(models.User.id).filter(models.User.supervisor_id == current_user.id)
        base_query = db.query(models.Sales).filter(models.Sales.sales_rep_id.in_(subordinate_ids))

    else:
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to view sales"
        )
    

    # today_start = datetime.combine(date.today(), datetime.min.time())
    # today_end   = datetime.combine(date.today(), datetime.max.time())

    today_start = datetime.combine(date.today(), time.min)
    today_end   = datetime.combine(date.today(), time.max) 
    total_sales_today = base_query.filter(
        models.Sales.date_created >= today_start,
        models.Sales.date_created <= today_end, 
    ).count()

    today = date.today()

    yesterday = today - timedelta(days=1)
    yesterday_start = datetime.combine(yesterday, datetime.min.time())
    yesterday_end   = datetime.combine(yesterday, datetime.max.time())
    total_sales_yesterday = base_query.filter(
        models.Sales.date_created >= yesterday_start,
        models.Sales.date_created <= yesterday_end,
    ).count()
    
    today_yesterday_sales_count_difference = total_sales_today - total_sales_yesterday

    revenue = base_query.with_entities(func.sum(models.Sales.total)).scalar() or 0.0
    revenue_today = base_query.filter(
        models.Sales.date_created >= today_start,
        models.Sales.date_created <= today_end,
    ).with_entities(func.sum(models.Sales.total)).scalar() or 0.0

    month_start = datetime.combine(today.replace(day=1), time.min)

    revenue_this_month = base_query.filter(
        models.Sales.date_created >= month_start,
        models.Sales.date_created <= today_end,
    ).with_entities(func.sum(models.Sales.total)).scalar() or 0.0

    total_sales_count = base_query.count()
    average_sale_value = (revenue / total_sales_count) if total_sales_count > 0 else 0.0

    sales_target = db.query(models.SalesTarget.revenue_target).filter(
        models.SalesTarget.sales_person_id == current_user.id
    ).scalar() or 0.0

    # print(f" Sales target::::::{sales_target}")

    target_percentage_achieved = (revenue/sales_target * 100) if sales_target > 0 else 0.0

    if date_range:
        if current_user.role != options.Role.ADMIN.value:
            raise HTTPException(status_code=403, detail="Date range filters are only available to admins")
        
        range_start, range_end = _resolve_date_range(date_range, today)
        base_query = base_query.filter(
            models.Sales.date_created >= range_start,
            models.Sales.date_created <= range_end,
        )

    if search:
        search_term = f"%{search.strip()}%"

        base_query = (
            base_query
            .join(models.Customer, models.Sales.customer_id == models.Customer.id)
            .join(models.SalesProduct, models.Sales.id == models.SalesProduct.sales_id)
            .join(models.Product, models.SalesProduct.product_id == models.Product.id)
            .filter(
                or_(
                    models.Sales.invoice_number.ilike(search_term),
                    models.Product.name.ilike(search_term),
                    models.Product.sku.ilike(search_term),
                    models.Customer.name.ilike(search_term),
                    models.Customer.phone.ilike(search_term),
                    models.Customer.notes.ilike(search_term),
                )
            )
            .distinct()
        )

    # if status:
    #     base_query = base_query.filter(models.Sales.status == status)
    if sales_rep_id:
        base_query = base_query.filter(models.Sales.sales_rep_id == sales_rep_id)
    if date_from:
        base_query = base_query.filter(models.Sales.date_created >= date_from)
    if date_to:
        base_query = base_query.filter(models.Sales.date_created <= date_to)

    ###### Export excel
    date_filtered_query = base_query
    if export_date_from:
        date_filtered_query = date_filtered_query.filter(models.Sales.date_created >= date_from)
    if export_date_to:
        date_filtered_query = date_filtered_query.filter(models.Sales.date_created < date_to + timedelta(days=1))

    date_filtered_sales = date_filtered_query.order_by(models.Sales.date_created.desc()).all()
    
    total = base_query.count()
    total_pages = math.ceil(total/page_size)
    offset = (page - 1) * page_size
    
    sales = base_query.order_by(models.Sales.date_created.desc()).offset(offset).limit(page_size).all()

    return {
        "data": sales,
        "date_filtered_data": date_filtered_sales,
        "sales_today": total_sales_today,
        "revenue": revenue,
        "revenue_today": revenue_today,
        "sales_today": total_sales_today,
        "revenue_this_month": revenue_this_month,
        "average_sale_value": round(average_sale_value, 2),
        "target_percentage_achieved": target_percentage_achieved,
        "today_yesterday_sales_count_difference": today_yesterday_sales_count_difference,
        "pagination": {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1,
        },
    }


@app.get("/sales/{sale_id}", response_model=schemas.SalesResponse, tags=["Sales"])
@limiter.limit("20/minute")
def get_sale(request: Request, sale_id: int, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    sale = db.query(models.Sales).filter(models.Sales.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale not found")
    return sale


@app.get("/sales/rep/{sales_rep_id}", response_model=List[schemas.SalesResponse], tags=["Sales"])
@limiter.limit("20/minute")
def get_sales_by_rep(request: Request, sales_rep_id: int, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    return db.query(models.Sales).filter(models.Sales.sales_rep_id == sales_rep_id).all()


@app.get("/sales/company/{company_id}", response_model=List[schemas.SalesResponse], tags=["Sales"])
@limiter.limit("20/minute")
def get_sales_by_company(request: Request, company_id: int, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    return db.query(models.Sales).filter(models.Sales.company_id == company_id).all()


@app.patch("/sales/{sale_id}", response_model=schemas.SalesResponse, tags=["Sales"])
@limiter.limit("5/minute")
def update_sale(request: Request, sale_id: int, current_user: Annotated[models.User, Depends(get_current_user)], payload: schemas.SalesUpdate, db: Session = Depends(get_db)):
    sale = db.query(models.Sales).filter(models.Sales.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale not found")
    
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(sale, field, value)
    
    db.commit()
    db.refresh(sale)
    return sale


@app.delete("/sales/{sale_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Sales"])
@limiter.limit("5/minute")
def delete_sale(request: Request, sale_id: int, current_user: Annotated[models.User, Depends(get_current_user)], db: Session = Depends(get_db)):
    sale = db.query(models.Sales).filter(models.Sales.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale not found")
    
    sale.is_active == False
    db.commit()



@app.get("/industry", response_model=List[schemas.IndustryResponse], tags=["Industry"])
@limiter.limit("20/minute")
def get_industries(
    request: Request, 
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    industries = db.query(models.Industry).offset(skip).limit(limit).all()
    return industries


@app.get("/industry/{industry_id}", response_model=schemas.IndustryResponse, tags=["Industry"])
@limiter.limit("20/minute")
def get_industry(request: Request, industry_id: int, db: Session = Depends(get_db)):
    industry = db.query(models.Industry).filter(models.Industry.id == industry_id).first()
    if not industry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Industry with id {industry_id} not found"
        )
    return industry


@app.post("/industry", response_model=schemas.IndustryResponse, status_code=status.HTTP_201_CREATED, tags=["Industry"])
@limiter.limit("5/minute")
def create_industry(request: Request, payload: schemas.IndustryCreate, db: Session = Depends(get_db)):
    existing = db.query(models.Industry).filter(models.Industry.name == payload.name).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Industry with name '{payload.name}' already exists"
        )

    industry = models.Industry(**payload.model_dump())
    db.add(industry)
    db.commit()
    db.refresh(industry)
    return industry


@app.patch("/industry/{industry_id}", response_model=schemas.IndustryResponse, tags=["Industry"])
@limiter.limit("5/minute")
def update_industry(
    request: Request,
    industry_id: int,
    payload: schemas.IndustryUpdate,
    db: Session = Depends(get_db)
):
    industry = db.query(models.Industry).filter(models.Industry.id == industry_id).first()
    if not industry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Industry with id {industry_id} not found"
        )

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(industry, field, value)

    db.commit()
    db.refresh(industry)
    return industry


@app.delete("/industry/{industry_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Industry"])
@limiter.limit("5/minute")
def delete_industry(request: Request, industry_id: int, db: Session = Depends(get_db)):
    industry = db.query(models.Industry).filter(models.Industry.id == industry_id).first()
    if not industry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Industry with id {industry_id} not found"
        )

    db.delete(industry)
    db.commit()



##################################### Credit payment ########################################

@app.post(
    "/customer-credit-payment",
    response_model=schemas.CustomerCreditPaymentOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Credit and payment"],
)
def create_customer_credit_payment(
    payload: schemas.CustomerCreditPaymentCreate,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    customer_credit = (
        db.query(models.CustomerCredit)
        .filter(
            models.CustomerCredit.customer_id == payload.customer_id,
            models.CustomerCredit.company_id == current_user.company_id,
        )
        .with_for_update()
        .first()
    )
    if not customer_credit or customer_credit.amount is None:
        raise HTTPException(status_code=404, detail="Customer credit not found")

    if customer_credit.amount >= payload.amount:
        customer_credit.amount -= payload.amount
        # db.commit()
        # db.refresh(customer_credit)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Amount to pay is greater than amount owed",
        )

    payment = models.CustomerCreditPayment(**payload.model_dump())
    db.add(payment)

    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not create payment. Check company_id / customer_id.",
        ) from err

    result = db.execute(
        select(models.CustomerCreditPayment)
        .options(joinedload(models.CustomerCreditPayment.customer))
        .where(models.CustomerCreditPayment.id == payment.id)
    )
    return result.scalar_one()
 
 
@app.get("/customer-credit-payment", response_model=list[schemas.CustomerCreditPaymentOut], tags=["Credit and payment"])
def list_customer_credit_payments(
    current_user: Annotated[models.User, Depends(get_current_user)],
    company_id: int | None = None,
    customer_id: int | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(models.CustomerCreditPayment).options(
        joinedload(models.CustomerCreditPayment.customer)
    )
    if company_id is not None:
        stmt = stmt.where(models.CustomerCreditPayment.company_id == company_id)
    if customer_id is not None:
        stmt = stmt.where(models.CustomerCreditPayment.customer_id == customer_id)
 
    result = db.execute(stmt)
    return result.unique().scalars().all()
 
 
@app.get("/customer-credit-payment/{payment_id}", response_model=schemas.CustomerCreditPaymentOut, tags=["Credit and payment"])
async def get_customer_credit_payment(
    payment_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    result = await db.execute(
        select(models.CustomerCreditPayment)
        .options(joinedload(models.CustomerCreditPayment.customer))
        .where(models.CustomerCreditPayment.id == payment_id)
    )
    payment = result.unique().scalar_one_or_none()
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return payment



##################################### Customer ########################################
@app.get("/customers-web", response_model=schemas.PaginatedCustomerWebOut, tags=["Customer"])
@limiter.limit("20/minute")
def list_customers_web(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    assigned_rep_id: Optional[int] = Query(None),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by customer name, phone, email, address"),
    type: options.Customertype | None = None,
    date_from: Optional[date] = Query(None, description="date from"),
    date_to: Optional[date] = Query(None, description="date to"),
    db: Session = Depends(get_db),
):
    if current_user.role == options.Role.SUPERUSER: # this superuser is for the HR and does not have admin privilages.
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to view customers. Contact the admin"
        )
    
    customer_revenue_subquery = db.query(
        models.Sales.customer_id,
        func.sum(models.Sales.total).label("revenue")
    ).filter(
        models.Sales.company_id == current_user.company_id
    ).group_by(
        models.Sales.customer_id
    ).subquery()

    base_query = db.query(
        models.Customer,
        func.coalesce(customer_revenue_subquery.c.revenue, 0.0).label("revenue")
    ).outerjoin(
        customer_revenue_subquery,
        models.Customer.id == customer_revenue_subquery.c.customer_id
    ).options(
        selectinload(models.Customer.location),
        selectinload(models.Customer.assigned_rep),
        selectinload(models.Customer.company),
        selectinload(models.Customer.distributor),
    ).filter(models.Customer.company_id == current_user.company_id)

    if assigned_rep_id:
        base_query = base_query.filter(models.Customer.assigned_rep_id == assigned_rep_id)

    if search:
        search_term = f"%{search.strip()}%"
        base_query = base_query.filter(
            or_(
                models.Customer.name.ilike(search_term),
                models.Customer.phone.ilike(search_term),
                models.Customer.email.ilike(search_term),
                models.Customer.address.ilike(search_term),
                # models.Customer.type.ilike(search_term),
                cast(models.Customer.type, String).ilike(search_term)
            )
        )

    date_filtered_query = base_query
    if date_from:
        date_filtered_query = date_filtered_query.filter(models.Customer.date_created >= date_from)
    if date_to:
        date_filtered_query = date_filtered_query.filter(models.Customer.date_created < date_to + timedelta(days=1))

    date_filtered_results = date_filtered_query.order_by(models.Customer.date_created.desc()).all()

    date_filtered_customers = []
    for customer, revenue in date_filtered_results:
        customer_data = schemas.CustomerOutWeb.model_validate(customer, from_attributes=True)
        customer_data.revenue = revenue
        date_filtered_customers.append(customer_data)

    # if date_to:
    #     base_query = base_query.filter(models.Customer.date_created < date_to + timedelta(days=1))

    customer_count = base_query.count()
    active_customers = base_query.filter(models.Customer.is_active == True).count()
    high_value = base_query.filter(
        func.coalesce(customer_revenue_subquery.c.revenue, 0.0) > 60_000_000
    ).count()
    total_revenue = db.query(
        func.sum(models.Sales.total)
    ).filter(
        models.Sales.company_id == current_user.company_id
    ).scalar() or 0.0

    total = base_query.count()
    total_pages = math.ceil(total / page_size)
    offset = (page - 1) * page_size

    results = base_query.order_by(models.Customer.date_created.desc()).offset(offset).limit(page_size).all()

    customers = []
    for customer, revenue in results:
        customer_data = schemas.CustomerOutWeb.model_validate(customer, from_attributes=True)
        customer_data.revenue = revenue
        customers.append(customer_data)

    return {
        "data": customers,
        "date_filtered_data": date_filtered_customers,
        "customer_count": customer_count,
        "active_customers": active_customers,
        "high_value": high_value,
        "revenue": total_revenue,
        "pagination": {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1,
        }
    }


@app.get("/customers", response_model=list[schemas.CustomerOut], tags=["Customer"])
@limiter.limit("20/minute")
def list_customers(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    assigned_rep_id: Optional[int] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=200),
    db: Session = Depends(get_db),
    search: Optional[str] = Query(None, description="Search by customer name, phone, email, address"),

):
    base_query = db.query(models.Customer).options(
        selectinload(models.Customer.location),
        selectinload(models.Customer.assigned_rep),
        selectinload(models.Customer.company),
    )

    base_query = base_query.filter(
        models.Customer.company_id == current_user.company_id,
        models.Customer.assigned_rep_id == current_user.id,
    )

    if assigned_rep_id:
        base_query = base_query.filter(models.Customer.assigned_rep_id == assigned_rep_id)

    if search:
        search_term = f"%{search.strip()}%"
        base_query = base_query.filter(
            or_(
                models.Customer.name.ilike(search_term),
                models.Customer.phone.ilike(search_term),
                models.Customer.email.ilike(search_term),
                models.Customer.address.ilike(search_term),
                # models.Customer.type.ilike(search_term),
                cast(models.Customer.type, String).ilike(search_term)
            )
        )

    base_query = base_query.order_by(models.Customer.name.asc())

    # return query.offset(skip).limit(limit).all()
    return base_query.all()



@app.get("/customer/{customer_id}", response_model=schemas.CustomerOut, tags=["Customer"])
@limiter.limit("20/minute")
def get_customer(
    request: Request,
    customer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    customer = db.query(models.Customer).filter(models.Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer {customer_id} not found",
        )
    return customer


@app.post("/customer", response_model=schemas.CustomerOut, status_code=status.HTTP_201_CREATED, tags=["Customer"])
@limiter.limit("5/minute")
def create_customer(
    request: Request,
    payload: schemas.CustomerCreate,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    
    customer_exist = db.query(models.Customer).filter(
        models.Customer.name == payload.name.upper()
    ).first()

    if customer_exist:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Customer already exist",
        )
        

    customer = models.Customer(
        name=payload.name.upper(),
        type=payload.type,
        contact_person=payload.contact_person,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        tags=payload.tags,
        notes=payload.notes,
        location_id=payload.location_id,
        assigned_rep_id=current_user.id,
        company_id=current_user.company_id,
        distributor_id=payload.distributor_id,
    )

    if payload.location_id:
        location = db.query(models.Location).filter(models.Location.id == payload.location_id).first()
        if location:
            current_user.region_id = location.region_id

    db.add(customer)
    db.commit()
    db.refresh(customer)
    db.refresh(current_user)
    return customer


@app.patch("/customer/{customer_id}", response_model=schemas.CustomerOut, tags=["Customer"])
@limiter.limit("5/minute")
def update_customer(
    request: Request,
    customer_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    payload: schemas.CustomerUpdate,
    db: Session = Depends(get_db),
):
    customer = db.query(models.Customer).filter(
        models.Customer.id == customer_id,
        models.Customer.is_active == True
    ).first()
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer with id {customer_id} not found"
        )
    
    location = None
    sales_rep = None

    if payload.assigned_rep_id == 0:
        payload.assigned_rep_id = None


    if payload.location_id:
        location = db.query(models.Location).filter(models.Location.id == payload.location_id).first()
        

    if payload.assigned_rep_id:
        sales_rep = db.query(models.User).filter(
            models.User.id == payload.assigned_rep_id,
            models.User.company_id == current_user.company_id,
            models.User.is_active == True
        ).first()

        if not sales_rep:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with id {payload.assigned_rep_id} not found in your company"
            )
        
        if location:
            sales_rep.region_id = location.region_id

    update_data = payload.model_dump(exclude_unset=True)

    if update_data.get("assigned_rep_id") == 0:
        update_data.pop("assigned_rep_id")

    for field, value in update_data.items():
        setattr(customer, field, value)

    db.commit()
    db.refresh(customer)
    if sales_rep:
        db.refresh(sales_rep)
    return customer


@app.delete("/customer/{customer_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Customer"])
@limiter.limit("5/minute")
def delete_customer(
    request: Request,
    customer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    customer = db.query(models.Customer).get(models.Customer.id == customer_id)
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    
    customer.is_active == False
    db.commit()


##################################### sales target ########################################

@app.get("/target-web", response_model=schemas.PaginatedSalesTarget, tags=["Sales Target"])
@limiter.limit("20/minute")
def list_sales_targets_web(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
):
    if current_user.role == options.Role.ADMIN.value:
        base_query = db.query(models.SalesTarget).filter(
            models.SalesTarget.company_id == current_user.company_id
        )

    elif current_user.role == options.Role.SALES_PERSON.value:
        base_query = db.query(models.SalesTarget).filter(
            models.SalesTarget.sales_person_id == current_user.id
        )

    elif current_user.role == options.Role.SUPERVISOR.value:
        subordinate_ids = db.query(models.User.id).filter(
            models.User.supervisor_id == current_user.id
        )
        base_query = db.query(models.SalesTarget).filter(
            models.SalesTarget.sales_person_id.in_(subordinate_ids)
        )

    else:
        raise HTTPException(status_code=403, detail="You are not allowed to view sales targets")

    # Summary stats
    national_target = base_query.with_entities(
        func.coalesce(func.sum(models.SalesTarget.revenue_target), 0.0)
    ).scalar() or 0.0

    total_achieved = base_query.with_entities(
        func.coalesce(func.sum(models.SalesTarget.achieved), 0.0)
    ).scalar() or 0.0

    # Count sales people who have achieved >= 70% of their target
    on_track = base_query.filter(
        models.SalesTarget.revenue_target > 0,
        models.SalesTarget.achieved >= models.SalesTarget.revenue_target * 0.70
    ).count()

    underperforming = base_query.filter(
        models.SalesTarget.revenue_target > 0,
        models.SalesTarget.achieved < models.SalesTarget.revenue_target * 0.70
    ).count()

    # Pagination
    total = base_query.count()
    total_pages = math.ceil(total / page_size)
    offset = (page - 1) * page_size

    targets = base_query.options(
        selectinload(models.SalesTarget.sales_person)
    ).offset(offset).limit(page_size).all()

    return {
        "data": targets,
        "national_target": national_target,
        "total_achieved": total_achieved,
        "on_track": on_track,
        "underperforming": underperforming,
        "pagination": {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1,
        }
    }


@app.get("/target", response_model=list[schemas.SalesTargetOut], tags=["Sales Target"])
@limiter.limit("20/minute")
def list_sales_targets(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    # company_id: Optional[int] = Query(None),
    # sales_person_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):

    if current_user.role == options.Role.ADMIN.value:
        query = db.query(models.SalesTarget).filter(models.SalesTarget.company_id == current_user.company_id)
    
    elif current_user.role == options.Role.SALES_PERSON.value:
        query = db.query(models.SalesTarget).filter(models.SalesTarget.sales_person_id == current_user.id)

    elif current_user.role == options.Role.SUPERVISOR.value:
        subordinate_ids = db.query(models.User.id).filter(models.User.supervisor_id == current_user.id)
        query = db.query(models.SalesTarget).filter(models.SalesTarget.sales_person_id.in_(subordinate_ids))

    

    query = query.offset(skip).limit(limit)
    result = db.execute(query)
    return result.scalars().all()


@app.get("/target/{target_id}", response_model=schemas.SalesTargetOut, tags=["Sales Target"])
@limiter.limit("20/minute")
def get_sales_target(
    request: Request,
    target_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    return db.query(models.SalesTarget).filter(models.SalesTarget.id == target_id).first()


@app.get("/sales-target/{sales_person_id}", response_model=schemas.SalesTargetOut, tags=["Sales Target"])
@limiter.limit("20/minute")
def get_sales_target_by_sales_person(
    request: Request,
    sales_person_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):  
    target = db.query(models.SalesTarget).filter(models.SalesTarget.sales_person_id == sales_person_id).first()

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No sales target found for sales person {sales_person_id}",
        )
    return target


@app.post("/target", response_model=schemas.SalesTargetOut, status_code=status.HTTP_201_CREATED, tags=["Sales Target"])
@limiter.limit("5/minute")
def create_sales_target(
    request: Request,
    payload: schemas.SalesTargetCreate,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    if payload.sales_person_id:
        existing = db.query(models.SalesTarget).filter(models.SalesTarget.sales_person_id == payload.sales_person_id)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A sales target already exists for sales person {payload.sales_person_id}",
            )

    existing_target = db.query(models.SalesTarget).filter(
        models.SalesTarget.sales_person_id == payload.sales_person_id
    ).first()

    if  existing_target:
        existing_target.revenue_target = payload.revenue_target
        existing_target.invoice_target = payload.invoice_target
        existing_target.start_date = payload.start_date
        existing_target.end_date = payload.end_date
        existing_target.date_modified = datetime.now()
        db.commit()
        db.refresh(existing_target)
        return existing_target

    target = models.SalesTarget(**payload.model_dump(), company_id=current_user.company_id)
    db.add(target)
    db.commit()
    db.refresh(target)
    return target


@app.patch("/target/{target_id}", response_model=schemas.SalesTargetOut, tags=["Sales Target"])
@limiter.limit("5/minute")
def update_sales_target(
    request: Request,
    target_id: int,
    payload: schemas.SalesTargetUpdate,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    target = db.query(models.SalesTarget).get(target_id)
    # target = db.query(models.SalesTarget).get(models.SalesTarget.id == target_id)

    if payload.sales_person_id and payload.sales_person_id != target.sales_person_id:
        existing = db.query(models.SalesTarget).where(models.SalesTarget.sales_person_id == payload.sales_person_id)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A sales target already exists for sales person {payload.sales_person_id}",
            )

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(target, field, value)
 
    db.commit()
    db.refresh(target)
    return target


@app.delete("/target/{target_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Sales Target"])
@limiter.limit("5/minute")
def delete_sales_target(
    request: Request,
    target_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    target = db.query(models.SalesTarget).filter(models.SalesTarget.id == target_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="target not found")
    
    target.is_active == False
    db.commit()



@app.post("/regions",response_model=schemas.RegionOut, tags=["Regions"]
)
@limiter.limit("5/minute")
def create_region(
    request: Request,
    payload: schemas.RegionCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[models.User, Depends(get_current_user)] = None,
):
    region = models.Region(
        name=payload.name,
        company_id=current_user.company_id
    )

    db.add(region)
    db.commit()
    db.refresh(region)

    return region


@app.get(
    "/regions",
    response_model=list[schemas.RegionOut],
    tags=["Regions"]
)
@limiter.limit("20/minute")
def get_regions(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Annotated[models.User, Depends(get_current_user)] = None,
    search: Optional[str] = Query(None),
):
    query = db.query(models.Region).filter(models.Region.company_id == current_user.company_id).all()

    if search:
        search_term = f"%{search.strip()}%"
        query = query.filter(
            models.Region.name.ilike(search_term)
        )


    regions = query

    return regions


@app.get("/regions/{region_id}", response_model=schemas.RegionOut, tags=["Regions"])
@limiter.limit("20/minute")
def get_region(
    request: Request,
    region_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[models.User, Depends(get_current_user)] = None,
):
    region = (
        db.query(models.Region)
        .filter(models.Region.id == region_id)
        .first()
    )

    if not region:
        raise HTTPException(
            status_code=404,
            detail="Region not found"
        )

    return region


@app.patch("/regions/{region_id}",response_model=schemas.RegionOut,tags=["Regions"])
@limiter.limit("5/minute")
def update_region(
    request: Request,
    region_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    payload: schemas.RegionUpdate,
    db: Session = Depends(get_db)
):
    region = (
        db.query(models.Region)
        .filter(models.Region.id == region_id)
        .first()
    )

    if not region:
        raise HTTPException(
            status_code=404,
            detail="Region not found"
        )

    update_data = payload.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(region, key, value)

    db.commit()
    db.refresh(region)

    return region


@app.delete("/regions/{region_id}", tags=["Regions"])
@limiter.limit("5/minute")
def delete_region(
    request: Request,
    region_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db)
):
    region = (
        db.query(models.Region)
        .filter(models.Region.id == region_id)
        .first()
    )

    if not region:
        raise HTTPException(
            status_code=404,
            detail="Region not found"
        )

    db.delete(region)
    db.commit()

    return {
        "detail": "Region deleted successfully"
    }


@app.patch("/auth/change-password", status_code=status.HTTP_200_OK, tags=["Auth"])
@limiter.limit("5/minute")
def change_password(
    request: Request,
    payload: schemas.PasswordChange,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db)
):
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect"
        )

    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from current password"
        )

    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()

    return {"message": "Password changed successfully"}


@app.patch("/auth/change-sales-person-password/{sales_person_id}", status_code=status.HTTP_200_OK, tags=["Auth"])
@limiter.limit("5/minute")
def change_password(
    request: Request,
    payload: schemas.SalesPersonPasswordChange,
    current_user: Annotated[models.User, Depends(get_current_user)],
    sales_person_id: int,
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.id == sales_person_id).first()

    user.hashed_password = hash_password(payload.new_password)
    db.commit()

    return {"message": "Password changed successfully"}


@app.post("/auth/logout", status_code=status.HTTP_200_OK, tags=["Auth"])
@limiter.limit("5/minute")
def logout(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
):
    existing = db.query(models.TokenBlacklist).filter(
        models.TokenBlacklist.token == token
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Already logged out"
        )

    blacklisted = models.TokenBlacklist(token=token)
    db.add(blacklisted)
    db.commit()

    return {"message": "Logged out successfully"}


@app.post("/message", response_model=schemas.BroadcastMessageOut, status_code=status.HTTP_201_CREATED, tags=["Message"])
@limiter.limit("5/minute")
def create_broadcast_message(
    request: Request,
    payload: schemas.BroadcastMessageCreate,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    message = models.BroadcastMessage(
        **payload.model_dump(),
        company_id=current_user.company_id,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


@app.get("/message", response_model=list[schemas.BroadcastMessageOut], tags=["Message"])
@limiter.limit("20/minute")
def list_broadcast_messages(
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return (
        db.query(models.BroadcastMessage)
        .filter(models.BroadcastMessage.company_id == current_user.company_id)
        .order_by(models.BroadcastMessage.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@app.get("/message/{message_id}", response_model=schemas.BroadcastMessageOut, tags=["Message"])
@limiter.limit("20/minute")
def get_broadcast_message(
    request: Request, 
    message_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    message = (
        db.query(models.BroadcastMessage)
        .filter(
            models.BroadcastMessage.id == message_id,
            models.BroadcastMessage.company_id == current_user.company_id,
        )
        .first()
    )
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Broadcast message not found")
    return message


@app.patch("/message/{message_id}", response_model=schemas.BroadcastMessageOut, tags=["Message"])
@limiter.limit("5/minute")
def update_broadcast_message(
    request: Request, 
    message_id: int,
    payload: schemas.BroadcastMessageUpdate,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    message = (
        db.query(models.BroadcastMessage)
        .filter(
            models.BroadcastMessage.id == message_id,
            models.BroadcastMessage.company_id == current_user.company_id,
        )
        .first()
    )
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Broadcast message not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(message, field, value)

    db.commit()
    db.refresh(message)
    return message


@app.delete("/message/{message_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Message"])
@limiter.limit("5/minute")
def delete_broadcast_message(
    request: Request,
    message_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    message = (
        db.query(models.BroadcastMessage)
        .filter(
            models.BroadcastMessage.id == message_id,
            models.BroadcastMessage.company_id == current_user.company_id,
        )
        .first()
    )
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Broadcast message not found")

    db.delete(message)
    db.commit()


@app.get("/companies/{company_id}/customer-credits",response_model=schemas.Page[schemas.CustomerCreditOut], tags=["Credit and payment"])
@limiter.limit("20/minute")
def list_customer_credits_by_company(
    company_id: int,
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    
):
    base_query = select(models.CustomerCredit).where(
        models.CustomerCredit.company_id == company_id
    )

    total = db.scalar(
        select(func.count()).select_from(base_query.subquery())
    )

    if total == 0:
        return schemas.Page(items=[], total=0, page=page, size=size, pages=0)

    items = db.execute(
        base_query.offset((page - 1) * size).limit(size)
    ).scalars().all()

    return schemas.Page(
        items=items,
        total=total,
        page=page,
        size=size,
        pages=math.ceil(total / size),
    )


@app.get(
    "/companies/{company_id}/customer-credits-with-date-filter",
    response_model=list[schemas.CustomerCreditOut],
    tags=["Credit and payment"],
)
@limiter.limit("10/minute")
def list_customer_credits_by_company(
    company_id: int,
    request: Request,
    current_user: Annotated[models.User, Depends(get_current_user)],
    date_from: Optional[date] = Query(None, description="Filter payments from this date"),
    date_to: Optional[date] = Query(None, description="Filter payments up to this date"),
    db: Session = Depends(get_db),
):
    base_query = select(models.CustomerCredit).where(
        models.CustomerCredit.company_id == company_id
    )

    if date_from:
        base_query = base_query.where(
            func.date(models.CustomerCredit.date_created) >= date_from
        )
    if date_to:
        base_query = base_query.where(
            func.date(models.CustomerCredit.date_created) <= date_to
        )

    items = db.execute(base_query).scalars().all()

    return items



@app.get(
    "/customers/{customer_id}/credit",
    response_model=schemas.CustomerCreditResponse,
    status_code=status.HTTP_200_OK,
    tags=["Credit and payment"],
)
@limiter.limit("20/minute")
def get_customer_credit(
    request: Request,
    customer_id: int,
    current_user: Annotated[models.User, Depends(get_current_user)],
    db: Session = Depends(get_db),
):
    credit = (
        db.query(models.CustomerCredit)
        .filter(
            models.CustomerCredit.customer_id == customer_id,
            models.CustomerCredit.company_id == current_user.company_id,
        )
        .first()
    )
    if not credit:
        raise HTTPException(status_code=404, detail="Customer credit not found")

    return credit

