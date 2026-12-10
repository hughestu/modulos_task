"""Declarative base for all ORM models.

Kept in its own module so models can import it without importing the engine
(see https://stackoverflow.com/questions/54118182).
"""

from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase


class Base(AsyncAttrs, DeclarativeBase):
    pass
