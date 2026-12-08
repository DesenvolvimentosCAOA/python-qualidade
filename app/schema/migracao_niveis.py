"""Migração única: o antigo "nível" do usuário vira estação, sem ninguém perder acesso.

É o único arquivo que ainda conhece os níveis antigos; o resto do sistema só usa setor, cargo e estação.
Roda uma vez por banco (marca em `_usuarios_meta`). Para cada usuário:
  - o acesso que vinha do nível (tabelas `nivel_acessos` e `setor_nivel_acessos`, mais os padrões das regras
    especiais que ainda não tinham sido gravados) é copiado para o acesso individual (`usuario_acessos`);
  - `administrador` vira a estação ADMINISTRADOR e `pendente` vira a estação PENDENTE;
  - o texto antigo de `Estacao` vira a lista de estações conhecidas; o texto original fica em `Estacao_legado`.
As tabelas antigas não são apagadas: só ganham o prefixo `legado_`."""
from __future__ import annotations

import unicodedata

from app.common import capacidades as _capacidades
from app.common import estacoes as _estacoes

MARCA = 'niveis_para_estacoes'

# Quem recebia cada regra especial antes de ela ir para a matriz (uso exclusivo desta migração).
_PADRAO_ANTIGO: dict[str, tuple[str, ...]] = {
    _capacidades.PENDENCIAS_GERIR: ('administrativo', 'assistencia', 'avancado', 'lideranca', 'altalideranca'),
    _capacidades.PEDIDOS_SUBPARTES: ('operacao', 'assistente', 'assistencia', 'administrativo', 'avancado', 'lideranca', 'altalideranca'),
    _capacidades.RECLAMACOES_VER_TODAS: ('administrativo', 'avancado', 'lideranca', 'altalideranca'),
    _capacidades.RECLAMACOES_VER_BASICOS: ('assistente', 'assistencia'),
    _capacidades.IDF_PRE_FECHAMENTO_GESTAO: ('avancado', 'lideranca', 'altalideranca'),
    _capacidades.PARADAS_EXCLUIR: ('avancado',),
}
_TODOS_MENOS = {_capacidades.PEDIDOS_SUBPARTES: ('', 'basico', 'pendente')}


def _norm(valor: object) -> str:
    texto = unicodedata.normalize('NFD', str(valor or '')).encode('ascii', 'ignore').decode('ascii')
    return ''.join(ch for ch in texto.lower().strip() if ch.isalnum())


def _tabela_existe(cur, nome: str) -> bool:
    return cur.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (nome,)).fetchone() is not None


def _colunas(cur, tabela: str) -> set[str]:
    return {str(r[1] or '').lower() for r in cur.execute(f'PRAGMA table_info({tabela})').fetchall()}


def _padrao_da_regra(chave: str, nivel: str) -> bool:
    if chave in _TODOS_MENOS:
        return nivel not in _TODOS_MENOS[chave]
    return nivel in _PADRAO_ANTIGO.get(chave, ())


def _linhas_do_nivel(cur, setor: str, nivel: str, ja_gravadas: set[str]) -> list[tuple]:
    """(sistema, menu, pagina, visualizar, interagir) que o usuário recebia pelo nível, como o motor antigo somava."""
    linhas: dict[tuple, list[int]] = {}

    def somar(sistema, menu, pagina, ver, interagir):
        atual = linhas.setdefault((sistema, menu, pagina), [0, 0])
        atual[0] = max(atual[0], int(ver or 0))
        atual[1] = max(atual[1], int(interagir or 0))

    if _tabela_existe(cur, 'nivel_acessos'):
        for sistema, menu, pagina, ver, inter in cur.execute(
                "SELECT sistema, menu, pagina, visualizar, interagir FROM nivel_acessos WHERE LOWER(TRIM(nivel)) = ?", (nivel,)):
            # Com setor, o motor antigo só aproveitava daqui as regras especiais; o resto vinha do escopo setor+nível.
            if not setor or sistema == _capacidades.SISTEMA:
                somar(sistema, menu, pagina, ver, inter)
    if setor and _tabela_existe(cur, 'setor_nivel_acessos'):
        for sistema, menu, pagina, ver, inter in cur.execute(
                "SELECT sistema, menu, pagina, visualizar, interagir FROM setor_nivel_acessos "
                "WHERE UPPER(TRIM(setor)) = ? AND LOWER(TRIM(nivel)) = ?", (setor, nivel)):
            somar(sistema, menu, pagina, ver, inter)
    for chave, info in _capacidades.CAPACIDADES.items():
        if chave not in ja_gravadas and _padrao_da_regra(chave, nivel):
            somar(_capacidades.SISTEMA, _capacidades.MENU, info['label'], 1, 1)
    return [(s, m, p, v, i) for (s, m, p), (v, i) in linhas.items()]


def executar(cur) -> None:
    cur.execute("CREATE TABLE IF NOT EXISTS _usuarios_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT '')")
    if (cur.execute("SELECT value FROM _usuarios_meta WHERE key = ?", (MARCA,)).fetchone() or [''])[0] == 'ok':
        return
    colunas = _colunas(cur, 'usuarios')
    if 'nivel_user' in colunas:
        ja_gravadas = ({r[0] for r in cur.execute("SELECT chave FROM capacidades_semeadas")}
                       if _tabela_existe(cur, 'capacidades_semeadas') else set())
        if 'estacao_legado' not in colunas:
            cur.execute('ALTER TABLE usuarios ADD COLUMN Estacao_legado TEXT')
        for matricula, setor, nivel_bruto, antiga in cur.execute(
                "SELECT Matricula, Setor, Nivel_User, Estacao FROM usuarios").fetchall():
            nivel = (nivel_bruto or '').strip().lower()
            setor_chave = (setor or '').strip().upper()
            estacoes = _estacoes.separar(antiga)
            if nivel == 'administrador' or matricula == 0:
                estacoes = [_estacoes.ADMINISTRADOR] + [e for e in estacoes if e != _estacoes.ADMINISTRADOR]
            elif nivel == 'pendente':
                estacoes = [_estacoes.PENDENTE]
            else:
                for sistema, menu, pagina, ver, inter in _linhas_do_nivel(cur, setor_chave, nivel, ja_gravadas):
                    cur.execute(
                        "INSERT INTO usuario_acessos (matricula, sistema, menu, pagina, visualizar, interagir) VALUES (?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(matricula, sistema, menu, pagina) DO UPDATE SET "
                        "visualizar = MAX(visualizar, excluded.visualizar), interagir = MAX(interagir, excluded.interagir)",
                        (matricula, sistema, menu, pagina, ver, inter))
            novo = _estacoes.juntar(estacoes)
            if (antiga or '').strip() and novo != (antiga or '').strip():
                cur.execute("UPDATE usuarios SET Estacao_legado = ? WHERE Matricula = ?", (antiga, matricula))
            cur.execute("UPDATE usuarios SET Estacao = ? WHERE Matricula = ?", (novo, matricula))
    for antiga in ('nivel_acessos', 'setor_nivel_acessos'):
        if _tabela_existe(cur, antiga) and not _tabela_existe(cur, f'legado_{antiga}'):
            cur.execute(f'ALTER TABLE {antiga} RENAME TO legado_{antiga}')
    cur.execute("INSERT INTO _usuarios_meta (key, value) VALUES (?, 'ok') ON CONFLICT(key) DO UPDATE SET value = 'ok'", (MARCA,))
