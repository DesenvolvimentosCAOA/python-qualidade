"""SQE > Galpão > Entradas: criação de um ID de movimento (sem HTTP)."""
from __future__ import annotations

from app.common.text import normalize_text
from app.common.validacao import exigir, quantidade_positiva
from app.timezone_utils import brasilia_now

_CAMPOS = ('marca', 'carro', 'versao', 'part_number', 'part_name', 'motivo')
_OBRIGATORIOS = (
    ('carro', 'Carro é obrigatório.'),
    ('versao', 'Versão é obrigatória.'),
    ('part_number', 'Part Number é obrigatório.'),
    ('part_name', 'Part Name é obrigatório.'),
    ('motivo', 'Motivo é obrigatório.'),
)


def validar(payload, *, prefixo_da_marca) -> dict:
    """Marca primeiro, depois os campos obrigatórios e a quantidade. Recusas são ValueError."""
    dados = {campo: normalize_text(payload.get(campo)) for campo in _CAMPOS}
    dados['prefixo'] = prefixo_da_marca(dados['marca'])
    exigir(dados, _OBRIGATORIOS)
    dados['qtd'] = quantidade_positiva(payload.get('qtd'))
    return dados


def montar_registro(dados: dict, *, colaborador: str, nome_da_marca) -> dict:
    modelo = f"{dados['carro'].upper()} {dados['versao'].upper()}".strip()
    return {
        'tipo': 'MOVIMENTACAO', 'part_number': dados['part_number'], 'part_name': dados['part_name'],
        'modelo': modelo or 'NAO INFORMADO', 'predio': 'Prédio 11', 'qtd': dados['qtd'], 'motivo': dados['motivo'],
        'colaborador': colaborador, 'data': brasilia_now().strftime('%d/%m/%Y'),
        'marca': nome_da_marca(dados['prefixo']),
    }


def _reler(cur, tabela: str, colunas, row_id: int, bqrmov: str):
    selecao = f'SELECT {", ".join(colunas)} FROM {tabela}'
    if row_id > 0:
        cur.execute(f'{selecao} WHERE id = ? LIMIT 1', (row_id,))
        linha = cur.fetchone()
        if linha is not None:
            return linha
    # fallback por bqrmov para quando lastrowid não estiver disponível
    cur.execute(f"{selecao} WHERE UPPER(COALESCE(TRIM(bqrmov), '')) = UPPER(COALESCE(TRIM(?), '')) "
                'ORDER BY id DESC LIMIT 1', (bqrmov,))
    return cur.fetchone()


def gravar(registro: dict, prefixo: str, *, connect, tabela: str, colunas, proximo_bqr, inserir_no_estoque):
    """Reserva o código e grava a movimentação e o estoque numa só transação. Devolve (bqrmov, linha salva)."""
    conn = connect()
    try:
        conn.execute('BEGIN IMMEDIATE')  # duas requisições não podem receber o mesmo código
        cur = conn.cursor()
        bqrmov = proximo_bqr(prefixo, cur)
        novo = {'bqrmov': bqrmov, **registro}
        cur.execute(f"INSERT INTO {tabela} ({', '.join(novo)}) VALUES ({', '.join('?' * len(novo))})",
                    tuple(novo.values()))
        row_id = int(cur.lastrowid or 0)
        inserir_no_estoque(cur, bqrmov, registro['part_number'], registro['part_name'], registro['qtd'],
                           registro['motivo'])
        linha = _reler(cur, tabela, colunas, row_id, bqrmov)
        salvo = dict(linha) if linha is not None else {'id': row_id if row_id > 0 else None, **novo}
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return bqrmov, salvo


def filtrar_pecas(linhas, busca: str) -> list[dict]:
    """Assistente de peças: filtra por Part Number ou nome."""
    busca = busca.lower()
    pecas = []
    for linha in linhas:
        part_number, part_name = normalize_text(linha['part_number']), normalize_text(linha['part_name'])
        if busca and busca not in f'{part_number} {part_name}'.lower():
            continue
        pecas.append({'marca': linha['marca'], 'carro': linha['carro'], 'versao': linha['versao'],
                      'part_number': part_number, 'part_name': part_name})
    return pecas
