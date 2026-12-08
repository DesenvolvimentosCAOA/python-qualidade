"""SQE > Reclamações enviadas: correção de um campo pedido em pendência (sem HTTP)."""
from __future__ import annotations

from app.common.validacao import quantidade_positiva


class CorrecaoInvalida(ValueError):
    """Recusa: a mensagem é mostrada ao usuário."""


def conferir_campo(campo: str, pedidos: list[str], rotulos: dict[str, str]) -> None:
    """`campo` já normalizado; `pedidos` são os campos que a pendência aberta solicita."""
    if not campo or campo not in rotulos:
        raise CorrecaoInvalida('Campo inválido para correção.')
    if campo == 'part_number':
        raise CorrecaoInvalida('O Part Number é corrigido em Reclamações › Pendências, '
                               'pelo fluxo Marca › Carro › Versão › Peça.')
    if pedidos and campo not in pedidos:
        permitidos = ', '.join(rotulos.get(item, item) for item in pedidos)
        raise CorrecaoInvalida(f'Esta pendência solicita correção apenas dos campos: {permitidos}.')


def validar_valor(campo: str, bruto, *, origens, opcoes_aba) -> tuple[dict, object]:
    """Devolve (colunas a atualizar, valor ecoado na resposta)."""
    if campo == 'qtde':
        valor = quantidade_positiva(bruto, erro=CorrecaoInvalida)
        return {'qtde': valor}, valor
    if campo == 'origem':
        valor = str(bruto or '').strip()
        if valor not in origens:
            raise CorrecaoInvalida('Origem inválida para correção.')
        return {'origem': valor}, valor
    if campo == 'teste_aba_resultado':
        dados = bruto if isinstance(bruto, dict) else {}
        teste = str(dados.get('teste_aba') or '').strip().upper()
        resultado = str(dados.get('resultado_aba') or '').strip()
        if teste not in opcoes_aba:
            raise CorrecaoInvalida('Selecione uma opção válida para o Teste ABA.')
        if teste == 'SIM' and not resultado:
            raise CorrecaoInvalida('Informe o resultado do Teste ABA quando a resposta for SIM.')
        par = {'teste_aba': teste, 'resultado_aba': '' if teste == 'NAO' else resultado}
        return par, dict(par)
    valor = str(bruto or '').strip()
    if not valor:
        raise CorrecaoInvalida('Informe o novo valor do campo.')
    return {campo: valor}, valor


def gravar_no_registro(row_id: int, colunas: dict, *, connect) -> None:
    """`colunas` vem de validar_valor (nomes fixos do código)."""
    conn = connect()
    try:
        conn.execute(f"UPDATE id_ckd SET {', '.join(f'{c}=?' for c in colunas)} WHERE id=?", (*colunas.values(), row_id))
        conn.commit()
    finally:
        conn.close()
