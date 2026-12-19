export type Dataset = {
  report_id: number;
  name: string;
  extraction_mode: 'date' | 'snapshot';
  retention_policy: 'history' | 'current' | 'daily_history';
  description: string;
  stored_rows: number;
  stored_bytes: number;
  latest_run: ExtractionRun | null;
};

export type ExtractionRun = {
  run_id: string;
  report_id: number;
  report_name: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  start_date: string | null;
  end_date: string | null;
  snapshot_date: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  progress_current: number;
  progress_total: number;
  row_count: number;
  source_bytes: number;
  artifact_bytes: number;
  schema: Record<string, string[]> | null;
  artifact_paths: string[] | null;
  error_message: string | null;
};

export type Stats = {
  database_bytes: number | null;
  disk_free_bytes: number;
  raw_storage_bytes: number;
  active_runs: number;
  queued_runs: number;
  running_runs: number;
  configured_workers: number;
  pipeline_refresh_seconds: number;
  refresh_window_start: string;
  refresh_window_end: string;
  completed_runs: number;
  stored_rows: number;
  gobi_token_configured: boolean;
  measured_at: string;
};

export type RunCreateRequest = {
  report_ids: number[];
  start_date: string;
  end_date: string;
};

export type CreateRunsResponse = {
  status: string;
  runs: ExtractionRun[];
};

export type DatasetPartitions = {
  report_id: number;
  report_name: string;
  extraction_mode: 'date' | 'snapshot';
  retention_policy: 'history' | 'current' | 'daily_history';
  partition_count: number;
  total_rows: number;
  oldest_date: string | null;
  newest_date: string | null;
  columns: string[];
  partitions: Array<{
    partition_key: string;
    row_count: number;
    artifact_bytes: number;
  }>;
};

export type PreviewResponse = {
  report_id: number;
  report_name: string;
  start_date: string | null;
  end_date: string | null;
  total_rows: number;
  offset: number;
  limit: number;
  columns: string[];
  rows: Array<{
    extraction_date: string;
    data: Record<string, unknown>;
  }>;
};

export type AnnualOverview = {
  target_year: number;
  portfolio: {
    version_id: string;
    version_number: number;
    status: 'draft' | 'approved';
    active_products: number;
    created_at: string;
    approved_at: string | null;
  } | null;
  latest_forecast: {
    forecast_run_id: string;
    portfolio_version_id: string;
    status: string;
    cutoff_month: string;
    line_count: number;
    products_without_history: number;
    unresolved_account_count: number;
    unresolved_row_count: number;
    unresolved_quantity: string;
    unresolved_accounts: Array<{
      customer_code: string | null;
      store_code: string | null;
      row_count: number;
      quantity: string;
    }>;
    created_at: string;
  } | null;
  latest_budget: {
    budget_id: string;
    portfolio_version_id: string;
    forecast_run_id: string;
    version_number: number;
    status: 'draft' | 'approved' | 'superseded';
    created_at: string;
    approved_at: string | null;
  } | null;
};

export type AnnualProductCandidate = {
  product_code: string;
  description: string;
  group_code: string | null;
  category: string | null;
  active: boolean;
  reason: string | null;
  report_150_quantity: string;
  report_150_amount: string;
  report_150_active_months: number;
  report_629_quantity: string;
  report_629_active_months: number;
  last_movement_date: string | null;
};

export type AnnualProductCategorySummary = {
  category: string | null;
  eligible_count: number;
  active_count: number;
  eligible_quantity: string;
  active_quantity: string;
  eligible_value: string;
  active_value: string;
};

export type AnnualProductGroupSummary = {
  group_code: string | null;
  eligible_count: number;
  active_count: number;
  eligible_quantity: string;
  active_quantity: string;
  eligible_value: string;
  active_value: string;
  categories: AnnualProductCategorySummary[];
};

export type AnnualProductCandidates = {
  target_year: number;
  base_year: number;
  base_period_start: string;
  base_period_end: string | null;
  portfolio_version: number | null;
  total: number;
  groups: AnnualProductGroupSummary[];
  offset: number;
  limit: number;
  items: AnnualProductCandidate[];
};

export type AnnualPortfolioOperation =
  | {
      kind: 'segment';
      group_code: string | null;
      active: boolean;
    }
  | {
      kind: 'category';
      group_code: string | null;
      category: string | null;
      active: boolean;
    }
  | {
      kind: 'product';
      product_code: string;
      active: boolean;
      reason?: string | null;
    };

export type AnnualBudgetMonth = {
  month: string;
  forecast_quantity: string;
  budget_quantity: string;
};

export type AnnualBudgetGroup = {
  product_code: string;
  product_description: string;
  customer_tax_id_type: 'CNPJ' | 'CPF';
  customer_tax_id: string;
  customer_name: string;
  months: AnnualBudgetMonth[];
};

export type AnnualBudgetPage = {
  target_year: number;
  budget_id: string;
  version_number: number;
  status: 'draft' | 'approved' | 'superseded';
  total_pairs: number;
  offset: number;
  limit: number;
  items: AnnualBudgetGroup[];
};

export type PadronizacaoImport = {
  import_id: string;
  source_filename: string;
  source_sha256: string;
  artifact_path: string;
  source_bytes: number;
  sheet_name: string;
  headers: Array<{ type: string; value: string | number | boolean | null }>;
  row_count: number;
  imported_at: string;
};

export type PadronizacaoRawCell = {
  type: string;
  value: string | number | boolean | null;
};

export type PadronizacaoImportRowsPage = {
  import_id: string;
  source_filename: string;
  headers: PadronizacaoRawCell[];
  total_rows: number;
  offset: number;
  limit: number;
  rows: Array<{
    source_row_number: number;
    raw_cells: PadronizacaoRawCell[];
  }>;
};

export type ProductCatalogStatus = {
  bronze_run_id: string | null;
  bronze_status: string | null;
  bronze_row_count: number;
  silver_run_id: string | null;
  silver_product_count: number;
  silver_duplicate_row_count: number;
  silver_conflicting_product_count: number;
  silver_is_current: boolean;
};

export type ProductCatalogMaterializationResult = {
  source_run_id: string;
  row_count: number;
  source_row_count: number;
  duplicate_row_count: number;
  conflicting_product_count: number;
};
