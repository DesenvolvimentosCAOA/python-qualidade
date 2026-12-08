"""Parâmetros de página e paginação de listas em memória.

Cópia única das funções que antes estavam repetidas em vários módulos.
"""
import sys


def parse_page(raw_value) -> int:
    try:
        return max(1, int(raw_value or 1))
    except Exception:
        return 1


def parse_per_page(raw_value) -> int:
    try:
        value = int(raw_value or 20)
    except Exception:
        value = 20
    return min(200, max(10, value))


def parse_number(value) -> float:
    try:
        return float(str(value or '').replace(',', '.'))
    except Exception:
        return 0.0


def parse_int_arg(value: object, default: int, *, minimum: int = 1, maximum: int = 200) -> int:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def ler_pagina(args, *, padrao: int = 25, minimo: int = 1, maximo: int = 200) -> tuple[int, int]:
    """(page, per_page) da query string."""
    page = parse_int_arg(args.get('page'), 1, maximum=sys.maxsize)
    return page, parse_int_arg(args.get('per_page'), padrao, minimum=minimo, maximum=maximo)


def ler_limite(args, *, padrao: int, maximo: int) -> tuple[int, int]:
    """(limit, offset) da query string, para listas de rolagem."""
    limit = parse_int_arg(args.get('limit'), padrao, maximum=maximo)
    return limit, parse_int_arg(args.get('offset'), 0, minimum=0, maximum=sys.maxsize)


def total_paginas(total: int, per_page: int) -> int:
    return max(1, -(-total // per_page))


def faixa(total: int, offset: int, per_page: int) -> tuple[int, int]:
    """(start, end) do texto "mostrando X a Y"."""
    return (offset + 1 if total else 0), min(offset + per_page, total)


def paginate_items(items: list[dict], page: int, per_page: int) -> dict:
    total = len(items)
    pages = max((total + per_page - 1) // per_page, 1)
    current_page = min(max(page, 1), pages)
    start_idx = (current_page - 1) * per_page
    end_idx = start_idx + per_page
    page_items = items[start_idx:end_idx]
    start = (start_idx + 1) if total else 0
    end = start_idx + len(page_items)

    return {
        'items': page_items,
        'total': total,
        'page': current_page,
        'per_page': per_page,
        'pages': pages,
        'page_count': len(page_items),
        'start': start,
        'end': end,
        'has_prev': current_page > 1,
        'has_next': current_page < pages,
    }


def page_payload(pagination: dict, **extra) -> dict:
    """Corpo JSON das listas paginadas: a saida de paginate_items mais 'ok', 'count' e os campos da tela."""
    return {'ok': True, **pagination, 'count': pagination['total'], **extra}


def page_slice(items: list, page: int, per_page: int) -> dict:
    """Recorte simples (a pagina pedida nao e ajustada ao total)."""
    start = (page - 1) * per_page
    return {'items': items[start:start + per_page], 'page': page, 'per_page': per_page, 'total': len(items),
            'pages': max((len(items) + per_page - 1) // per_page, 1)}


def chunked(values: list[str], size: int = 800):
    for index in range(0, len(values), size):
        yield values[index:index + size]
