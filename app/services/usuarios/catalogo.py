"""Usuários › Catálogo: setores, cargos e estações editáveis (tabelas catalogo_* do banco core).

Estações pertencem a um setor (uma estação pode estar em mais de um). Nada é apagado: item "inativo" deixa de ser
oferecido nos formulários, mas continua valendo para quem já o tem. Sem Flask: a conexão vem de fora."""
from __future__ import annotations

import unicodedata

from app.common import catalogo_usuarios as _catalogo
from app.common import estacoes as _estacoes


class CatalogoErro(ValueError):
    pass


def _maiusculo(texto: object) -> str:
    base = unicodedata.normalize('NFKD', ' '.join(str(texto or '').split()).upper())
    return ''.join(c for c in base if not unicodedata.combining(c))


def ler(conn) -> dict:
    return {
        'setores': [dict(r) for r in conn.execute('SELECT valor, rotulo, ordem, ativo FROM catalogo_setor ORDER BY ordem, valor')],
        'cargos': [dict(r) for r in conn.execute('SELECT valor, rotulo, ordem, ativo FROM catalogo_cargo ORDER BY ordem, valor')],
        'estacoes': [dict(r) for r in conn.execute('SELECT estacao, setor, ordem, ativo FROM catalogo_estacao ORDER BY setor, ordem, estacao')],
    }


def carregar(conn) -> None:
    """Copia o catálogo ativo do banco para a memória (formulários e validação de estações)."""
    dados = ler(conn)
    _catalogo.definir([(s['valor'], s['rotulo']) for s in dados['setores'] if s['ativo']],
                      [(c['valor'], c['rotulo']) for c in dados['cargos'] if c['ativo']])
    por_setor: dict[str, list[str]] = {}
    for e in dados['estacoes']:
        if e['ativo']:
            por_setor.setdefault(e['setor'], []).append(e['estacao'])
    _estacoes.definir({s: tuple(v) for s, v in por_setor.items()}, tuple(dict.fromkeys(e['estacao'] for e in dados['estacoes'])))


def _rotulo(d: dict, valor: str) -> str:
    rotulo = ' '.join(str(d.get('rotulo') or '').split())
    if len(rotulo) > 60:
        raise CatalogoErro('Rótulo com até 60 caracteres.')
    return rotulo or valor.title()


def salvar(conn, d: dict) -> None:
    """Cria ou altera um item. `tipo`: setor, cargo ou estacao (esta com `setor`). Valor é gravado em maiúsculas, sem acento."""
    tipo = d.get('tipo')
    ativo = 0 if d.get('ativo') in (0, False, '0') else 1
    ordem = int(d.get('ordem') or 0)
    if tipo in ('setor', 'cargo'):
        valor = _maiusculo(d.get('valor'))
        if not valor or len(valor) > 40:
            raise CatalogoErro('Informe o nome (até 40 caracteres).')
        tabela = 'catalogo_' + tipo
        existe = conn.execute(f'SELECT 1 FROM {tabela} WHERE valor = ?', (valor,)).fetchone()          # tabela fixa
        if existe:
            conn.execute(f'UPDATE {tabela} SET rotulo = ?, ativo = ?, ordem = ? WHERE valor = ?', (_rotulo(d, valor), ativo, ordem, valor))
        else:
            ordem = ordem or conn.execute(f'SELECT COALESCE(MAX(ordem), 0) + 1 FROM {tabela}').fetchone()[0]
            conn.execute(f'INSERT INTO {tabela} (valor, rotulo, ordem, ativo) VALUES (?, ?, ?, ?)', (valor, _rotulo(d, valor), ordem, ativo))
    elif tipo == 'estacao':
        estacao, setor = _maiusculo(d.get('estacao')), _maiusculo(d.get('setor'))
        if not estacao or len(estacao) > 30 or estacao in (_estacoes.ADMINISTRADOR, _estacoes.PENDENTE):
            raise CatalogoErro('Informe o nome da estação (até 30 caracteres; ADMINISTRADOR e PENDENTE são reservados).')
        if ',' in estacao or ';' in estacao or '|' in estacao:
            raise CatalogoErro('O nome da estação não pode ter vírgula, ponto e vírgula nem barra vertical.')
        if conn.execute('SELECT 1 FROM catalogo_setor WHERE valor = ?', (setor,)).fetchone() is None:
            raise CatalogoErro('Escolha um setor cadastrado.')
        if conn.execute('SELECT 1 FROM catalogo_estacao WHERE estacao = ? AND setor = ?', (estacao, setor)).fetchone():
            conn.execute('UPDATE catalogo_estacao SET ativo = ?, ordem = ? WHERE estacao = ? AND setor = ?', (ativo, ordem, estacao, setor))
        else:
            ordem = ordem or conn.execute('SELECT COALESCE(MAX(ordem), 0) + 1 FROM catalogo_estacao WHERE setor = ?', (setor,)).fetchone()[0]
            conn.execute('INSERT INTO catalogo_estacao (estacao, setor, ordem, ativo) VALUES (?, ?, ?, ?)', (estacao, setor, ordem, ativo))
    else:
        raise CatalogoErro('Tipo inválido.')


def excluir_estacoes(conn, d: dict) -> int:
    """Exclui uma estação de um setor (`estacao` + `setor`) ou todas as de um setor (`setor` + `todas`). Devolve quantas saíram.

    Se a estação deixaria de existir em qualquer setor, só exclui quando nenhum usuário a tem e não há permissões
    marcadas para ela em Acessos; senão nada é excluído e o erro diz o motivo (use Desativar)."""
    setor = _maiusculo(d.get('setor'))
    if d.get('todas'):
        alvos = [r['estacao'] for r in conn.execute('SELECT estacao FROM catalogo_estacao WHERE setor = ?', (setor,))]
    else:
        alvos = [_maiusculo(d.get('estacao'))]
        if conn.execute('SELECT 1 FROM catalogo_estacao WHERE estacao = ? AND setor = ?', (alvos[0], setor)).fetchone() is None:
            raise CatalogoErro('Estação não encontrada neste setor.')
    if not alvos:
        raise CatalogoErro('Esse setor não tem estações.')
    somem = [e for e in alvos if conn.execute('SELECT 1 FROM catalogo_estacao WHERE estacao = ? AND setor <> ? LIMIT 1', (e, setor)).fetchone() is None]
    em_uso: list[str] = []
    for linha in conn.execute('SELECT Nome, Estacao FROM usuarios'):
        em_uso += [e for e in _estacoes.separar(linha['Estacao']) if e in somem]
    com_regra = [r['estacao'] for r in conn.execute(
        'SELECT DISTINCT estacao FROM estacao_acessos WHERE visualizar = 1 OR interagir = 1') if r['estacao'] in somem]
    if em_uso or com_regra:
        motivos = sorted(set(em_uso) | set(com_regra))
        raise CatalogoErro('Não excluí nada: ' + ', '.join(motivos) + ' ainda está em uso (usuários ou permissões em Acessos). Desative em vez de excluir.')
    conn.executemany('DELETE FROM catalogo_estacao WHERE estacao = ? AND setor = ?', [(e, setor) for e in alvos])
    conn.executemany('DELETE FROM estacao_acessos WHERE estacao = ?', [(e,) for e in somem])      # só havia linhas zeradas
    return len(alvos)
