"""Base declarativa compartilhada por todos os modelos.

Este módulo não importa os modelos: eles importam `Base` daqui, e fechar o
ciclo faria a importação estourar dependendo de qual módulo é carregado
primeiro (foi o que aconteceu ao rodar `python -m app.cli`). Quem precisa do
metadata completo — o Alembic e os testes — importa `app.models`
explicitamente.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
