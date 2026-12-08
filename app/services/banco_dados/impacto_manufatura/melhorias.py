"""Regras de negocio de banco_dados > impacto_manufatura > melhorias (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/impacto_manufatura/melhorias.py; pode ser testado sem Flask."""
from __future__ import annotations


def _list_improvement_bqrs(part_number: str, query: str = '', *, _collect_improvement_bqrs) -> list[dict[str, str]]:
    normalized_part_number = str(part_number or '').strip()
    if not normalized_part_number:
        return []
    return _collect_improvement_bqrs(
        "UPPER(TRIM(COALESCE(part_number, ''))) = UPPER(TRIM(?))",
        [normalized_part_number],
        query,
    )


def _find_improvement_bqr(bqr: str, *, _collect_improvement_bqrs) -> dict[str, str] | None:
    token = str(bqr or '').strip()
    if not token:
        return None
    items = _collect_improvement_bqrs("UPPER(TRIM(COALESCE(BQR, ''))) = UPPER(TRIM(?))", [token], '', 1)
    return items[0] if items else None


def _resolve_improvement_bqr(
    bqr: str,
    part_number: str,
    *,
    manual: bool = False,
    current_bqr: str = '', _find_improvement_bqr, _list_improvement_bqrs) -> tuple[dict[str, str] | None, bool]:
    """BQR do Part Number (fluxo normal) ou, na seleção manual, qualquer BQR das listas de melhoria.

    Um BQR manual já gravado no registro continua válido ao salvar outros campos (current_bqr).
    Retorna (melhoria, veio_da_selecao_manual).
    """
    key = str(bqr or '').strip().upper()
    if not key:
        return None, False
    match = next((item for item in _list_improvement_bqrs(part_number) if item['bqr'].strip().upper() == key), None)
    if match:
        return match, False
    if manual or str(current_bqr or '').strip().upper() == key:
        found = _find_improvement_bqr(key)
        if found:
            return found, True
    return None, False
