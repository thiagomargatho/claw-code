"""Base declarativa compartilhada por todos os modelos.

Os modelos da fase 1.3 em diante são importados aqui para que o autogenerate do
Alembic enxergue o metadata completo.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
