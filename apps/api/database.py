from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def connect(url: str):
    return create_async_engine(
        url, pool_pre_ping=True, pool_size=5, max_overflow=5, pool_timeout=4, hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )


def sessions(engine):
    return async_sessionmaker(engine, expire_on_commit=False)
