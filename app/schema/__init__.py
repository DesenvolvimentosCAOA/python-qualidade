"""Camada de schema: unico lugar onde as tabelas do QAPP sao criadas e migradas.

Cada dominio tem um modulo `schema_<dominio>.py` com funcoes `ensure_*` (idempotentes, corpo
identico ao que antes ficava dentro das rotas) e um `ensure_all()`. `init_all()` chama todos
os dominios de forma explicita, entao:

* testes e scripts podem apontar `app.db_sqlite._BINDS` para uma pasta temporaria e chamar
  `init_all()` (ou so o `ensure_all()` do dominio) sem tocar nos bancos reais;
* `create_app(init_db=False)` sobe a aplicacao sem escrever em banco nenhum;
* o teste `test_schema_layer` impede que novos CREATE TABLE aparecam fora desta camada.

Alguns modulos so guardam o DDL: a carga e a migracao de dados seguem nos modulos que conhecem o formato.
"""
from __future__ import annotations

import importlib
import logging

log = logging.getLogger(__name__)

# ordem importa quando um dominio depende de tabelas de outro
ESSENCIAIS = ('core', 'salvage', 'fqe', 'sqe')   # falha aqui impede a aplicacao de subir
OPCIONAIS = (                                    # no boot a falha so e registrada no log
    'usuarios',
    'sqe_galpao',
    'listas',
    'logistica',
    'financeiro',
    'body_shop',
    'chamados',
    'qualidade_fornecedor',
    'nacionais',
    'banco_dados',
    'testes_dev',
    'auditoria',
    'audit_veicular',
    'whatsapp',
)
DOMINIOS = ESSENCIAIS + OPCIONAIS


def init_all(dominios=None, *, strict: bool = True, incluir_sob_demanda: bool = False) -> dict[str, str]:
    """Cria/migra as tabelas dos dominios (todos, por padrao). Devolve {dominio: 'ok' | erro}.

    `ensure_all()` e o que roda no boot. `incluir_sob_demanda=True` tambem roda o
    `ensure_sob_demanda()` dos modulos: tabelas que continuam sendo criadas pelas telas, algumas com
    migracao que reescreve ou apaga dados. Use em testes e scripts de migracao, nao no boot."""
    resultado: dict[str, str] = {}
    try:  # antes dos ensure_*: colunas legadas ("Part Number", "Peça"...) viram nome_coluna
        from app.db_sqlite import _BINDS
        from app.schema.normalizar_colunas import normalizar_bancos

        normalizar_bancos(_BINDS.values())
    except Exception:  # noqa: BLE001
        log.exception('schema: falha ao padronizar nomes de coluna')
        if strict:
            raise
    for nome in (dominios or DOMINIOS):
        try:
            modulo = importlib.import_module(f'app.schema.schema_{nome}')
            modulo.ensure_all()
            if incluir_sob_demanda:
                getattr(modulo, 'ensure_sob_demanda', lambda: None)()
            resultado[nome] = 'ok'
        except Exception as exc:  # noqa: BLE001 - relatado abaixo
            resultado[nome] = f'{type(exc).__name__}: {exc}'
            log.exception('schema: falha ao iniciar %s', nome)
            if strict:
                raise
    return resultado
