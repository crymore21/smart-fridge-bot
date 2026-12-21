import os
import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "db", "fridge.db")

engine = sa.create_engine(f"sqlite:///{DB_PATH}", echo=False)

@sa.event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

Session = sessionmaker(bind=engine)

class Base(DeclarativeBase):
    pass

def init_db():
    from db import models
    Base.metadata.create_all(bind=engine)
