import type {
  CreateRunsResponse,
  AnnualBudgetPage,
  AnnualOverview,
  AnnualPortfolioOperation,
  AnnualProductCandidates,
  Dataset,
  DatasetPartitions,
  ExtractionRun,
  PadronizacaoImport,
  PadronizacaoImportRowsPage,
  PreviewResponse,
  RunCreateRequest,
  Stats,
  ProductCatalogMaterializationResult,
  ProductCatalogStatus,
} from '../../types';

async function request<T>(
  path: string,
  fallbackMessage: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(path, init);
  const payload: unknown = await response.json().catch(() => null);

  if (!response.ok) {
    const detail =
      typeof payload === 'object' &&
      payload !== null &&
      'detail' in payload &&
      typeof payload.detail === 'string'
        ? payload.detail
        : fallbackMessage;
    throw new Error(detail);
  }

  return payload as T;
}

export function getDatasets(): Promise<Dataset[]> {
  return request('/api/v1/datasets', 'Não foi possível carregar os relatórios.');
}

export function getRuns(limit = 60): Promise<ExtractionRun[]> {
  return request(
    `/api/v1/runs?limit=${limit}`,
    'Não foi possível carregar as execuções.',
  );
}

export function getStats(): Promise<Stats> {
  return request('/api/v1/stats', 'Não foi possível carregar os indicadores.');
}

export function createRuns(payload: RunCreateRequest): Promise<CreateRunsResponse> {
  return request('/api/v1/runs', 'Não foi possível enfileirar as extrações.', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function getDatasetPartitions(
  reportId: number,
  signal?: AbortSignal,
): Promise<DatasetPartitions> {
  return request(
    `/api/v1/datasets/${reportId}/partitions`,
    'Não foi possível carregar as partições.',
    { signal },
  );
}

export function getDatasetRows(
  reportId: number,
  params: URLSearchParams,
  signal?: AbortSignal,
): Promise<PreviewResponse> {
  return request(
    `/api/v1/datasets/${reportId}/rows?${params.toString()}`,
    'Não foi possível consultar os registros.',
    { signal },
  );
}

export function getPadronizacaoImportRows(
  importId: string,
  params: URLSearchParams,
  signal?: AbortSignal,
): Promise<PadronizacaoImportRowsPage> {
  return request(
    `/api/v1/bronze/padronizacao/imports/${encodeURIComponent(importId)}/rows?${params.toString()}`,
    'Não foi possível consultar as linhas brutas da Padronização.',
    { signal },
  );
}

export function getDatasetExportUrl(
  reportId: number,
  startDate?: string,
  endDate?: string,
): string {
  const params = new URLSearchParams();
  if (startDate) params.set('start_date', startDate);
  if (endDate) params.set('end_date', endDate);
  const query = params.toString();
  return `/api/v1/datasets/${reportId}/export.xlsx${query ? `?${query}` : ''}`;
}

export function getAnnualOverview(targetYear: number): Promise<AnnualOverview> {
  return request(
    `/api/v1/planning/annual/${targetYear}/overview`,
    'Não foi possível carregar o ciclo anual.',
  );
}

export function getAnnualProducts(
  targetYear: number,
  params: URLSearchParams,
): Promise<AnnualProductCandidates> {
  return request(
    `/api/v1/planning/annual/${targetYear}/products?${params.toString()}`,
    'Não foi possível carregar o portfólio.',
  );
}

export function saveAnnualPortfolio(
  targetYear: number,
  operations: AnnualPortfolioOperation[],
): Promise<AnnualOverview> {
  return request(
    `/api/v1/planning/annual/${targetYear}/portfolio/items`,
    'Não foi possível salvar o portfólio.',
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ operations }),
    },
  );
}

export function approveAnnualPortfolio(targetYear: number): Promise<AnnualOverview> {
  return request(
    `/api/v1/planning/annual/${targetYear}/portfolio/approve`,
    'Não foi possível aprovar o portfólio.',
    { method: 'POST' },
  );
}

export function runAnnualForecast(targetYear: number): Promise<AnnualOverview> {
  return request(
    `/api/v1/planning/annual/${targetYear}/forecast`,
    'Não foi possível gerar o forecast anual.',
    { method: 'POST' },
  );
}

export function getAnnualBudget(
  targetYear: number,
  offset = 0,
  limit = 30,
): Promise<AnnualBudgetPage> {
  const params = new URLSearchParams({
    offset: String(offset),
    limit: String(limit),
  });
  return request(
    `/api/v1/planning/annual/${targetYear}/budget?${params.toString()}`,
    'Não foi possível carregar o orçamento anual.',
  );
}

export function saveAnnualBudgetLines(
  targetYear: number,
  items: Array<{
    product_code: string;
    customer_tax_id_type: 'CNPJ' | 'CPF';
    customer_tax_id: string;
    target_month: string;
    budget_quantity: string;
  }>,
): Promise<AnnualBudgetPage> {
  return request(
    `/api/v1/planning/annual/${targetYear}/budget/lines`,
    'Não foi possível salvar as alterações do orçamento.',
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items }),
    },
  );
}

export function approveAnnualBudget(targetYear: number): Promise<AnnualOverview> {
  return request(
    `/api/v1/planning/annual/${targetYear}/budget/approve`,
    'Não foi possível aprovar o orçamento anual.',
    { method: 'POST' },
  );
}

export function getPadronizacaoImports(
  limit = 20,
  signal?: AbortSignal,
): Promise<PadronizacaoImport[]> {
  return request(
    `/api/v1/bronze/padronizacao/imports?limit=${limit}`,
    'Não foi possível carregar as importações brutas da Padronização.',
    { signal },
  );
}

export function uploadPadronizacaoWorkbook(
  file: File,
): Promise<PadronizacaoImport> {
  const body = new FormData();
  body.set('file', file);
  return request(
    '/api/v1/bronze/padronizacao/imports',
    'Não foi possível guardar a planilha no Bronze.',
    { method: 'POST', body },
  );
}

export function getProductCatalogStatus(): Promise<ProductCatalogStatus> {
  return request(
    '/api/v1/products/catalog/status',
    'Não foi possível consultar o estado do cadastro 152 na Silver.',
  );
}

export function materializeProductCatalog(): Promise<ProductCatalogMaterializationResult> {
  return request(
    '/api/v1/products/catalog/materialize',
    'Não foi possível carregar o cadastro 152 na Silver.',
    { method: 'POST' },
  );
}
