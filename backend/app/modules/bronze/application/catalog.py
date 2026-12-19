"""Static report definitions used by extraction use cases."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DatasetDefinition:
    report_id: int
    name: str
    extraction_mode: str
    retention_policy: str
    description: str
    empty_response_is_valid: bool = True


DATASETS = (
    DatasetDefinition(589, "SF1 — Notas de entrada", "date", "history", "Report Gobi 589"),
    DatasetDefinition(617, "SD3 — Movimentos de estoque", "date", "history", "Report Gobi 617"),
    DatasetDefinition(619, "SB9 — Saldos de estoque", "date", "history", "Report Gobi 619"),
    DatasetDefinition(590, "SE2 — Contas a pagar", "date", "history", "Report Gobi 590"),
    DatasetDefinition(596, "SE1 — Contas a receber", "date", "history", "Report Gobi 596"),
    DatasetDefinition(595, "SF2/SD2 — Notas de saída", "date", "history", "Report Gobi 595"),
    DatasetDefinition(592, "SE5 — Movimentação bancária", "date", "history", "Report Gobi 592"),
    DatasetDefinition(150, "Pedidos e vendas", "date", "history", "Report Gobi 150"),
    DatasetDefinition(152, "SB1 — Cadastro de produtos", "snapshot", "current", "Report Gobi 152"),
    DatasetDefinition(614, "Cadastro de fornecedores", "snapshot", "current", "Report Gobi 614"),
    DatasetDefinition(188, "Cadastro e hierarquia de clientes", "snapshot", "current", "Report Gobi 188"),
    DatasetDefinition(624, "Snapshot diário — report 624", "snapshot", "daily_history", "Report Gobi 624"),
    DatasetDefinition(625, "Snapshot diário — custo atual (625)", "snapshot", "daily_history", "Report Gobi 625"),
    DatasetDefinition(611, "SA1 — Cadastro de clientes", "snapshot", "current", "Report Gobi 611"),
    DatasetDefinition(591, "SG1 — Estrutura de produtos", "snapshot", "current", "Report Gobi 591"),
    DatasetDefinition(629, "Vendas do site Linea", "date", "history", "Report Gobi 629"),
)

DATASET_BY_ID = {dataset.report_id: dataset for dataset in DATASETS}
