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
    619: ("Saldos de estoque", "closing"),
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


def start(day, months=3):
    y, m = divmod(day.year * 12 + day.month - 1 - months, 12)
    return max(BEGIN, date(y, m + 1, 1))


def window(stamp, expanded):
    day = stamp.astimezone(ZONE)
    if day.hour < 3 or expanded:
        return "rolling", start(day.date())
    if day.weekday() == 6:
        return "weekly", BEGIN
    return "daily", start(day.date(), 12)


def plan(first, last, reports=None):
    catalog = REPORTS if reports is None else reports
    for report, (_, kind) in catalog.items():
        if reports is None:
            if kind in ("current", "daily"):
                yield report, "snapshot"
        elif kind == "current":
            yield report, "snapshot"
        elif kind == "daily":
            # A daily snapshot has no historical date parameter. Each cycle
            # captures the current state, and key() replaces today's copy.
            yield report, "snapshot"
    months = []
    closes = []
    month = first.replace(day=1)
    while month <= last:
        months.append(month)
        month = (month + timedelta(days=32)).replace(day=1)
    for m in months:
        end = (m + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        if first <= end <= last:
            closes.append(end)
    days = (last - first).days + 1
    width = (days + 2) // 3
    daily = [r for r, (_, kind) in catalog.items() if kind == "day"]
    for step in range(width):
        if closes:
            period = closes.pop().isoformat()
            for r, (_, kind) in catalog.items():
                if kind == "closing":
                    yield r, period
        if months:
            period = months.pop().isoformat()
            for r, (_, kind) in catalog.items():
                if kind == "month":
                    yield r, period
        offsets = [step]
        if width + step < days:
            offsets.append(width + step)
        if days - 1 - step >= 2 * width:
            offsets.append(days - 1 - step)
        for lane in range(len(offsets)):
            for index, report in enumerate(daily):
                offset = offsets[(lane + index) % len(offsets)]
                yield report, (first + timedelta(days=offset)).isoformat()
    while months:
        period = months.pop().isoformat()
        for r, (_, kind) in catalog.items():
            if kind == "month":
                yield r, period


def params(report, period):
    return request_params(REPORTS[report][1], period)


def request_params(kind, period):
    if kind == "month":
        # Bronze stores YYYY-MM, while the source requires a full date.
        period = date.fromisoformat(period[:7] + "-01").isoformat()
    p = {"streaming": "true", "format": "json"}
    if kind in ("day", "month", "closing"):
        p.update(start_date=period, end_date=period)
    return p


def key(report, period, capture):
    kind = REPORTS[report][1]
    if kind == "daily":
        return capture.astimezone(ZONE).date().isoformat()
    if kind == "month":
        return period[:7]
    return "current" if kind == "current" else period
