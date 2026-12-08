"""Auditoria › responsáveis das ações: liga o departamento ao setor/estação do cadastro de usuários do QAPP.

Cada departamento aponta para um setor e uma estação (Cadastros › Departamentos). Um usuário "é do departamento" quando o
setor dele é o setor do departamento OU quando tem a estação do departamento entre as suas. Função pura: a lista de usuários e o
perfil vêm de fora (sem Flask nem acesso ao banco de usuários aqui).
"""
from __future__ import annotations

import unicodedata

from app.common import estacoes as _estacoes
from app.turnos import turno_from_datetime_text

_TURNO_DO_USUARIO = {'1o Turno': '1°', '2o Turno': '2°', '3o Turno': '3°'}      # rótulo de app.turnos → valor de usuarios.Turno


def _n(texto: object) -> str:
    base = unicodedata.normalize('NFKD', str(texto or '').strip().upper())
    return ''.join(c for c in base if not unicodedata.combining(c))


def turno_de(quando: object) -> str:
    """Turno ('1°', '2°' ou '3°') de uma data/hora, pela mesma regra de horários do resto do QAPP; '' se não der para saber."""
    return _TURNO_DO_USUARIO.get(turno_from_datetime_text(quando), '')


def _rank_turno(turno_usuario: object, turno: str) -> int:
    """0 = mesmo turno; 1 = sem turno fixo (ADM, 12*36 ou vazio); 2 = de outro turno."""
    if not turno:
        return 1
    t = str(turno_usuario or '').strip()
    if t == turno:
        return 0
    return 1 if t in ('', 'ADM', '12*36') else 2


def mapa_departamentos(conn) -> dict[str, list[tuple[str, str]]]:
    """código do departamento → [(setor, estação)]; vazio quando o departamento não tem setor nem estação."""
    mapa: dict[str, list[tuple[str, str]]] = {}
    for r in conn.execute('SELECT codigo, setor, estacao FROM departamento ORDER BY codigo'):
        par = (str(r['setor'] or '').strip(), str(r['estacao'] or '').strip())
        mapa[r['codigo']] = [par] if par[0] or par[1] else []
    return mapa


def _casa(setor_user: object, estacoes_user: object, setor: str, estacao: str) -> tuple[bool, bool]:
    """(casa o setor, casa a estação) do usuário com um par do grupo."""
    canonica = (_estacoes.separar(estacao) or [''])[0]
    if isinstance(estacoes_user, (list, tuple, set)):
        estacoes_user = ', '.join(estacoes_user)
    return bool(setor) and _n(setor_user) == _n(setor), bool(canonica) and _estacoes.tem(estacoes_user, canonica)


def pertence(setor_user: object, estacoes_user: object, pares: list[tuple[str, str]]) -> bool:
    return any(any(_casa(setor_user, estacoes_user, s, e)) for s, e in pares)


def membros(usuarios: list[dict], pares: list[tuple[str, str]], turno: str = '') -> list[dict]:
    """Usuários do setor do grupo: primeiro os do `turno` informado, depois os sem turno fixo, depois os de outro turno; em cada faixa,
    os que casam setor e estação vêm antes. Cada item: {matricula, nome, setor, cargo, estacao, turno}."""
    achados = []
    for u in usuarios:
        # responsável do setor = gente do setor do grupo (quem só tem a estação, como a Qualidade, entra pela lista da Qualidade);
        # grupo sem setor cadastrado cai na estação
        pontos = max((sum(c) for s, e in pares if (c := _casa(u.get('Setor'), u.get('Estacao'), s, e))[0 if s else 1]), default=0)
        if pontos:
            achados.append(((_rank_turno(u.get('Turno'), turno), -pontos), str(u.get('Nome') or ''), {
                'matricula': u.get('Matricula'), 'nome': u.get('Nome') or '', 'setor': u.get('Setor') or '',
                'cargo': u.get('Cargo') or '', 'estacao': u.get('Estacao') or '', 'turno': u.get('Turno') or ''}))
    return [item for _p, _n_, item in sorted(achados, key=lambda t: (t[0], t[1]))]


SETOR_QUALIDADE = 'QUALIDADE QA'         # de onde sai o responsável da Qualidade (opcional)
TURNOS = ('1°', '2°', '3°')


def membros_qualidade(usuarios: list[dict], estacoes_do_grupo: list[str], turno: str = '') -> list[dict]:
    """Usuários da Qualidade (setor QUALIDADE QA) da estação do departamento; sem estação no departamento, toda a Qualidade. Ordem por turno."""
    alvo = [e for estacao in estacoes_do_grupo for e in _estacoes.separar(estacao)]
    achados = []
    for u in usuarios:
        if _n(u.get('Setor')) != _n(SETOR_QUALIDADE):
            continue
        if alvo and not any(_estacoes.tem(u.get('Estacao'), e) for e in alvo):
            continue
        achados.append((_rank_turno(u.get('Turno'), turno), str(u.get('Nome') or ''), {
            'matricula': u.get('Matricula'), 'nome': u.get('Nome') or '', 'setor': u.get('Setor') or '', 'cargo': u.get('Cargo') or '',
            'estacao': u.get('Estacao') or '', 'turno': u.get('Turno') or ''}))
    return [item for _r, _nome, item in sorted(achados, key=lambda t: (t[0], t[1]))]


def listas(conn, usuarios: list[dict], departamento_codigo: str, turno: str = '') -> dict:
    """Opções de responsável de um departamento num turno: {'setor': [...], 'qualidade': [...], 'sugerido': {...}|None}."""
    dep = conn.execute('SELECT setor, estacao FROM departamento WHERE codigo = ?', (departamento_codigo,)).fetchone()
    if dep is None:
        return {'setor': [], 'qualidade': [], 'sugerido': None}
    pares = mapa_departamentos(conn).get(departamento_codigo, [])
    setor = membros(usuarios, pares, turno)
    return {'setor': setor, 'qualidade': membros_qualidade(usuarios, [dep['estacao']] if dep['estacao'] else [], turno), 'sugerido': setor[0] if setor else None}


def contar_do_usuario(conn, profile: dict) -> int:
    """Ações não concluídas do setor/estação do usuário ou com a matrícula dele (sino do navbar)."""
    from app.services.audit_veicular import consultas
    return consultas.contar_abertas(conn, profile.get('setor'), profile.get('estacoes'), profile.get('matricula'))


def sugerir(usuarios: list[dict], pares: list[tuple[str, str]], turno: str = '') -> dict | None:
    lista = membros(usuarios, pares, turno)
    return lista[0] if lista else None
