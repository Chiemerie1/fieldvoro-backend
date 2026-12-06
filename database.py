from sqlalchemy import create_engine
from  sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from schemas import Settings

from os import environ
from dotenv import load_dotenv

load_dotenv()

# db_credentials = {
#     "host": environ.get('HOST'),
#     "user":environ.get('USERNAME'),
#     "password": environ.get('PASSWORD'),
#     "database": environ.get('DATABASE'),
# }


settings = Settings()


# engine = create_engine(environ.get("ALCHEMY_DATABASE_URL"))
engine = create_engine(settings.alchemy_database_url)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()



