"""Catálogo de setores e cargos do cadastro de usuários (sem Flask).

Os valores padrão abaixo são a carga inicial das tabelas `catalogo_setor` e `catalogo_cargo` (banco core). Depois da carga,
quem manda é o banco: Usuários › Gestão › Catálogo edita, e `definir()` atualiza a cópia em memória usada pelos formulários."""
from __future__ import annotations

PADRAO_SETORES = (
    ('QUALIDADE QA', 'Qualidade QA'), ('ENGENHARIA', 'Engenharia'), ('MANUTENCAO', 'Manutenção'), ('QUALIDADE QC', 'Qualidade QC'),
    ('LIMPEZA', 'Limpeza'), ('QUALIDADE SVG', 'Qualidade SVG'), ('FORNECEDOR', 'Fornecedor'), ('LOGISTICA', 'Logística'),
    ('BODY SHOP', 'Body Shop'), ('PAINT SHOP', 'Paint Shop'), ('TRIM SHOP', 'Trim Shop'), ('LOG. INTERNACIONAL', 'Log. Internacional'),
    ('SMALL PARTS', 'Small Parts'), ('FAI/PDI', 'FAI/PDI'),
)
PADRAO_CARGOS = (
    ('APRENDIZ', 'Aprendiz'), ('EXTERNO', 'Externo'), ('TEMPORARIO', 'Temporario'), ('ESTAGIARIO', 'Estagiário'),
    ('ASSISTENTE', 'Assistente'), ('OPERADOR', 'Operador'), ('INSPETOR', 'Inspetor'), ('RECUPERADOR', 'Recuperador'),
    ('TEAM LIDER', 'Team Lider'), ('LIDER', 'Lider'), ('TECNICO', 'Tecnico'), ('ANALISTA', 'Analista'),
    ('SUPERVISOR', 'Supervisor'), ('ENGENHEIRO', 'Engenheiro'), ('GERENTE', 'Gerente'), ('DIRETOR', 'Diretor'),
)

_atual = {'setores': PADRAO_SETORES, 'cargos': PADRAO_CARGOS}


def setores() -> list[tuple[str, str]]:
    """(valor, rótulo) dos setores ativos, na ordem do catálogo."""
    return list(_atual['setores'])


def cargos() -> list[tuple[str, str]]:
    return list(_atual['cargos'])


def definir(setores_ativos, cargos_ativos) -> None:
    _atual['setores'] = tuple((str(v), str(r)) for v, r in setores_ativos)
    _atual['cargos'] = tuple((str(v), str(r)) for v, r in cargos_ativos)


def restaurar_padrao() -> None:
    definir(PADRAO_SETORES, PADRAO_CARGOS)
