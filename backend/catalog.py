from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("America/Sao_Paulo")
BEGIN = date(2021, 1, 1)
REPORTS = {
    150: ("Pedidos e vendas", "day"),
    589: ("Notas de entrada", "day"),
    590: ("Contas a pagar", "day"),
    592: ("Movimentação bancária", "day"),
    595: ("Notas de saída", "day"),
    596: ("Contas a receber", "day"),
    617: ("Movimentos de estoque", "day"),
    619: ("Saldos de estoque", "day"),
    629: ("Vendas do site", "day"),
    630: ("Meta de venda mensal", "month"),
    152: ("Produtos", "current"),
    188: ("Hierarquia de clientes", "current"),
    611: ("Clientes", "current"),
    614: ("Fornecedores", "current"),
    591: ("Estrutura de produtos", "daily"),
    624: ("Saldo por lote", "daily"),
    625: ("Custo de estoque", "daily"),
}


def now():
    return datetime.now(ZONE)


def start(day):
    y, m = divmod(day.year * 12 + day.month - 1 - 3, 12)
    return max(BEGIN, date(y, m + 1, 1))


def plan(first, last):
    for report, (_, kind) in REPORTS.items():
        if kind in ("current", "daily"):
            yield report, "snapshot"
    month = first.replace(day=1)
    while month <= last:
        yield 630, month.isoformat()
        month = (month + timedelta(days=32)).replace(day=1)
    left, right = first, last
    while left <= right:
        for day in dict.fromkeys((right, left)):
            for report, (_, kind) in REPORTS.items():
                if kind == "day":
                    yield report, day.isoformat()
        left += timedelta(days=1)
        right -= timedelta(days=1)


def params(report, period):
    p = {"streaming": "true", "format": "json"}
    if REPORTS[report][1] in ("day", "month"):
        p.update(start_date=period, end_date=period)
    return p


def key(report, period, capture):
    kind = REPORTS[report][1]
    if kind == "daily":
        return capture.astimezone(ZONE).date().isoformat()
    if kind == "month":
        return period[:7]
    return "current" if kind == "current" else period
