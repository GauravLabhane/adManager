from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from .models import Base
from app.core.config import settings


# Support both postgresql:// and postgresql+psycopg2://
db_url = settings.database_url
if db_url.startswith("postgresql://") and "psycopg2" not in db_url:
    db_url = db_url.replace("postgresql://", "postgresql+psycopg2://", 1)
engine = create_engine(db_url, pool_pre_ping=True, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
