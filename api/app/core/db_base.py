"""Base declarativa compartida por todos los dominios (una sola metadata)."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
