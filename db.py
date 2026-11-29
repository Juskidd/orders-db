import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def database_url() -> str:
    return os.environ["DATABASE_URL"]


def make_engine():
    return create_engine(database_url())


def session_factory(engine):
    return sessionmaker(engine, expire_on_commit=False)
