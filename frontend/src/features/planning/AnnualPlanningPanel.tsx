import {
  Fragment,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Droplet,
  Play,
  RefreshCw,
  Save,
  Search,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import {
  approveAnnualBudget,
  approveAnnualPortfolio,
  getAnnualBudget,
  getAnnualOverview,
  getAnnualProducts,
  runAnnualForecast,
  saveAnnualBudgetLines,
  saveAnnualPortfolio,
} from '../../shared/api/client';
import { PortfolioImpactPanel } from './PortfolioImpactPanel';
import {
  formatPortfolioCurrency,
  formatPortfolioQuantity,
  toMetricNumber,
} from './portfolioPresentation';
import type { PortfolioGroupSummary } from './portfolioPresentation';
import type {
  AnnualBudgetGroup,
  AnnualBudgetPage,
  AnnualOverview,
  AnnualPortfolioOperation,
  AnnualProductCandidate,
  AnnualProductCandidates,
} from '../../types';

const PRODUCT_PAGE_SIZE = 100;
const BUDGET_PAGE_SIZE = 30;

type PendingPortfolioOperation =
  | {
      targetYear: number;
      kind: 'segment';
      group_code: string | null;
      active: boolean;
    }
  | {
      targetYear: number;
      kind: 'category';
      group_code: string | null;
      category: string | null;
      active: boolean;
    }
  | {
      targetYear: number;
      kind: 'product';
      product_code: string;
      active: boolean;
      originalActive: boolean;
      reason: string | null;
      group_code: string | null;
      category: string | null;
      report_150_quantity: string;
      report_150_amount: string;
    };

function operationMatchesProduct(
  operation: PendingPortfolioOperation,
  product: AnnualProductCandidate,
): boolean {
  if (operation.kind === 'product') {
    return operation.product_code === product.product_code;
  }
  if (operation.group_code !== product.group_code) return false;
  return (
    operation.kind === 'segment' ||
    operation.category === product.category
  );
}

function productActiveAfterOperations(
  product: AnnualProductCandidate,
  operations: PendingPortfolioOperation[],
): boolean {
  let active = product.active;
  for (const operation of operations) {
    if (operationMatchesProduct(operation, product)) {
      active = operation.active;
    }
  }
  return active;
}

type PendingBudgetEdit = {
  targetYear: number;
  budgetId: string;
  product_code: string;
  customer_tax_id_type: AnnualBudgetGroup['customer_tax_id_type'];
  customer_tax_id: string;
  target_month: string;
  budget_quantity: string;
};

function budgetEditKey(
  targetYear: number,
  budgetId: string,
  group: AnnualBudgetGroup,
  month: string,
): string {
  return JSON.stringify([
    targetYear,
    budgetId,
    group.product_code,
    group.customer_tax_id_type,
    group.customer_tax_id,
    month,
  ]);
}

function formatMonth(value: string, includeYear: boolean): string {
  const [year, month] = value.slice(0, 7).split('-').map(Number);
  if (!year || !month) return value;
  const label = new Intl.DateTimeFormat('pt-BR', {
    month: 'short',
    timeZone: 'UTC',
  })
    .format(new Date(Date.UTC(year, month - 1, 1)))
    .replace(/\.$/, '');
  return includeYear ? `${label} ${year}` : label;
}

function formatMonthRange(start: string, end: string | null): string {
  if (!end) return formatMonth(start, true);
  return start.slice(0, 4) === end.slice(0, 4)
    ? `${formatMonth(start, false)} – ${formatMonth(end, true)}`
    : `${formatMonth(start, true)} – ${formatMonth(end, true)}`;
}

export function AnnualPlanningPanel() {
  const [targetYear, setTargetYear] = useState(new Date().getFullYear() + 1);
  const [overview, setOverview] = useState<AnnualOverview | null>(null);
  const [products, setProducts] = useState<AnnualProductCandidates | null>(null);
  const [budget, setBudget] = useState<AnnualBudgetPage | null>(null);
  const [portfolioOperations, setPortfolioOperations] = useState<
    PendingPortfolioOperation[]
  >([]);
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [selectedGroup, setSelectedGroup] = useState<string | undefined>();
  const [selectedCategory, setSelectedCategory] = useState<string | undefined>();
  const [currentStage, setCurrentStage] = useState<
    'portfolio' | 'forecast' | 'budget'
  >('portfolio');
  const [productOffset, setProductOffset] = useState(0);
  const [budgetOffset, setBudgetOffset] = useState(0);
  const [budgetEdits, setBudgetEdits] = useState<Record<string, PendingBudgetEdit>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const reload = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const summary = await getAnnualOverview(targetYear);
      const params = new URLSearchParams({
        search,
        offset: String(productOffset),
        limit: String(PRODUCT_PAGE_SIZE),
      });
      if (selectedGroup !== undefined) params.set('group_code', selectedGroup);
      if (selectedCategory !== undefined) {
        params.set('category', selectedCategory);
      }
      const [productPage, budgetPage] = await Promise.all([
        getAnnualProducts(targetYear, params),
        summary.latest_budget
          ? getAnnualBudget(targetYear, budgetOffset, BUDGET_PAGE_SIZE)
          : Promise.resolve(null),
      ]);
      setOverview(summary);
      setProducts({
        ...productPage,
        items: productPage.items,
      });
      setBudget(budgetPage);
      setBudgetEdits((current) =>
        Object.fromEntries(
          Object.entries(current).filter(
            ([, edit]) =>
              edit.targetYear !== targetYear ||
              edit.budgetId === budgetPage?.budget_id,
          ),
        ),
      );
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Não foi possível carregar o planejamento anual.',
      );
    } finally {
      setLoading(false);
    }
  }, [
    targetYear,
    search,
    selectedGroup,
    selectedCategory,
    productOffset,
    budgetOffset,
  ]);

  useEffect(() => {
    void reload();
  }, [reload]);

  const pendingPortfolioOperations = useMemo(
    () => portfolioOperations.filter((operation) => operation.targetYear === targetYear),
    [portfolioOperations, targetYear],
  );
  const portfolioGroups = useMemo(() => {
    const groups: PortfolioGroupSummary[] = (products?.groups ?? []).map(
      (group) => ({
        ...group,
        eligible_quantity: toMetricNumber(group.eligible_quantity),
        active_quantity: toMetricNumber(group.active_quantity),
        eligible_value: toMetricNumber(group.eligible_value),
        active_value: toMetricNumber(group.active_value),
        categories: group.categories.map((category) => ({
          ...category,
          eligible_quantity: toMetricNumber(category.eligible_quantity),
          active_quantity: toMetricNumber(category.active_quantity),
          eligible_value: toMetricNumber(category.eligible_value),
          active_value: toMetricNumber(category.active_value),
        })),
      }),
    );

    for (const operation of pendingPortfolioOperations) {
      if (operation.kind === 'segment') {
        const group = groups.find(
          (item) => item.group_code === operation.group_code,
        );
        if (!group) continue;
        group.active_count = operation.active ? group.eligible_count : 0;
        group.active_quantity = operation.active ? group.eligible_quantity : 0;
        group.active_value = operation.active ? group.eligible_value : 0;
        for (const category of group.categories) {
          category.active_count = operation.active
            ? category.eligible_count
            : 0;
          category.active_quantity = operation.active
            ? category.eligible_quantity
            : 0;
          category.active_value = operation.active
            ? category.eligible_value
            : 0;
        }
        continue;
      }

      const group = groups.find(
        (item) => item.group_code === operation.group_code,
      );
      if (!group) continue;

      if (operation.kind === 'category') {
        const category = group.categories.find(
          (item) => item.category === operation.category,
        );
        if (!category) continue;
        const nextCount = operation.active ? category.eligible_count : 0;
        const nextQuantity = operation.active
          ? category.eligible_quantity
          : 0;
        const nextValue = operation.active ? category.eligible_value : 0;
        group.active_count += nextCount - category.active_count;
        group.active_quantity += nextQuantity - category.active_quantity;
        group.active_value += nextValue - category.active_value;
        category.active_count = nextCount;
        category.active_quantity = nextQuantity;
        category.active_value = nextValue;
        continue;
      }

      const category = group.categories.find(
        (item) => item.category === operation.category,
      );
      if (!category) continue;
      const countDelta = Number(operation.active) - Number(operation.originalActive);
      const quantityDelta =
        toMetricNumber(operation.report_150_quantity) * countDelta;
      const valueDelta =
        toMetricNumber(operation.report_150_amount) * countDelta;
      group.active_count = Math.max(
        0,
        Math.min(group.eligible_count, group.active_count + countDelta),
      );
      category.active_count = Math.max(
        0,
        Math.min(category.eligible_count, category.active_count + countDelta),
      );
      group.active_quantity = Math.max(
        0,
        group.active_quantity + quantityDelta,
      );
      category.active_quantity = Math.max(
        0,
        category.active_quantity + quantityDelta,
      );
      group.active_value = Math.max(0, group.active_value + valueDelta);
      category.active_value = Math.max(0, category.active_value + valueDelta);
    }
    return groups;
  }, [products, pendingPortfolioOperations]);
  const selectedPortfolioGroup = portfolioGroups.find(
    (group) => (group.group_code ?? '') === selectedGroup,
  );
  const selectedPortfolioCategory = selectedPortfolioGroup?.categories.find(
    (category) => (category.category ?? '') === selectedCategory,
  );
  const eligibleProductCount = portfolioGroups.reduce(
    (total, group) => total + group.eligible_count,
    0,
  );
  const activeProductCount = portfolioGroups.reduce(
    (total, group) => total + group.active_count,
    0,
  );
  const portfolioTotals = portfolioGroups.reduce(
    (totals, group) => ({
      eligible_quantity: totals.eligible_quantity + group.eligible_quantity,
      active_quantity: totals.active_quantity + group.active_quantity,
      eligible_value: totals.eligible_value + group.eligible_value,
      active_value: totals.active_value + group.active_value,
    }),
    {
      eligible_quantity: 0,
      active_quantity: 0,
      eligible_value: 0,
      active_value: 0,
    },
  );
  const pendingBudgetEdits = Object.values(budgetEdits).filter(
    (edit) =>
      edit.targetYear === targetYear && edit.budgetId === budget?.budget_id,
  );

  const perform = async (
    action: () => Promise<unknown>,
    successMessage: string,
    onSuccess?: () => void,
  ) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await action();
      onSuccess?.();
      setNotice(successMessage);
      await reload();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'A operação de planejamento falhou.',
      );
    } finally {
      setBusy(false);
    }
  };

  const savePortfolio = () => {
    const operations: AnnualPortfolioOperation[] =
      pendingPortfolioOperations.map((operation) => {
        if (operation.kind === 'product') {
          return {
            kind: 'product',
            product_code: operation.product_code,
            active: operation.active,
            reason: operation.reason,
          };
        }
        if (operation.kind === 'segment') {
          return {
            kind: 'segment',
            group_code: operation.group_code,
            active: operation.active,
          };
        }
        return {
          kind: 'category',
          group_code: operation.group_code,
          category: operation.category,
          active: operation.active,
        };
      });
    if (operations.length === 0) return;
    void perform(
      () => saveAnnualPortfolio(targetYear, operations),
      'Seleção de portfólio salva.',
      () =>
        setPortfolioOperations((current) =>
          current.filter((operation) => operation.targetYear !== targetYear),
        ),
    );
  };

  const saveBudget = () => {
    if (!budget || pendingBudgetEdits.length === 0) return;
    const items = pendingBudgetEdits.map(
      ({ product_code, customer_tax_id_type, customer_tax_id, target_month, budget_quantity }) => ({
        product_code,
        customer_tax_id_type,
        customer_tax_id,
        target_month,
        budget_quantity,
      }),
    );
    if (
      items.some(
        (item) =>
          item.budget_quantity.trim() === '' ||
          !Number.isFinite(Number(item.budget_quantity)) ||
          Number(item.budget_quantity) < 0,
      )
    ) {
      setError('Informe quantidades válidas e não negativas.');
      return;
    }
    void perform(
      () => saveAnnualBudgetLines(targetYear, items),
      'Alterações do orçamento salvas.',
      () =>
        setBudgetEdits((current) =>
          Object.fromEntries(
            Object.entries(current).filter(
              ([, edit]) => edit.targetYear !== targetYear,
            ),
          ),
        ),
    );
  };

  const startForecast = () => {
    if (
      !window.confirm(
        `Gerar 12 meses para ${targetYear} com os SKUs aprovados e o qtpedido histórico do report 150? O report 629 define a elegibilidade, sem somar volumes ao forecast.`,
      )
    ) {
      return;
    }
    void perform(
      () => runAnnualForecast(targetYear),
      'Forecast anual gerado e copiado para um novo rascunho de orçamento.',
      () => {
        setCurrentStage('budget');
        setBudgetEdits((current) =>
          Object.fromEntries(
            Object.entries(current).filter(
              ([, edit]) => edit.targetYear !== targetYear,
            ),
          ),
        );
      },
    );
  };

  const doApprovePortfolio = () => {
    if (!window.confirm(`Aprovar o portfólio de ${targetYear}?`)) return;
    void perform(
      () => approveAnnualPortfolio(targetYear),
      'Portfólio aprovado.',
      () => setCurrentStage('forecast'),
    );
  };

  const doApproveBudget = () => {
    if (!window.confirm(`Aprovar o orçamento de ${targetYear}?`)) return;
    void perform(
      () => approveAnnualBudget(targetYear),
      'Orçamento anual aprovado.',
    );
  };

  const portfolioApproved = overview?.portfolio?.status === 'approved';
  const budgetIsDraft = overview?.latest_budget?.status === 'draft';
  const budgetApproved = overview?.latest_budget?.status === 'approved';
  const forecastIsStale = Boolean(
    overview?.latest_forecast &&
      overview.portfolio?.version_id !==
        overview.latest_forecast.portfolio_version_id,
  );
  const budgetIsStale = Boolean(
    overview?.latest_budget &&
      (overview.latest_budget.portfolio_version_id !==
        overview.portfolio?.version_id ||
        overview.latest_budget.forecast_run_id !==
          overview.latest_forecast?.forecast_run_id),
  );
  const budgetMonthlySummary = useMemo(() => {
    const monthly = new Map<string, { forecast: number; budget: number }>();
    if (!budget) return [];

    for (const group of budget.items) {
      for (const month of group.months) {
        const values = monthly.get(month.month) ?? { forecast: 0, budget: 0 };
        const forecastQuantity = Number(month.forecast_quantity);
        const budgetQuantity = Number(
          budgetEdits[
            budgetEditKey(targetYear, budget.budget_id, group, month.month)
          ]?.budget_quantity ?? month.budget_quantity,
        );
        if (Number.isFinite(forecastQuantity)) {
          values.forecast += forecastQuantity;
        }
        if (Number.isFinite(budgetQuantity)) {
          values.budget += budgetQuantity;
        }
        monthly.set(month.month, values);
      }
    }

    return [...monthly.entries()]
      .sort(([firstMonth], [secondMonth]) => firstMonth.localeCompare(secondMonth))
      .map(([month, values]) => ({ month, ...values }));
  }, [budget, budgetEdits, targetYear]);
  const budgetMonthlyMax = budgetMonthlySummary.reduce(
    (maximum, month) => Math.max(maximum, month.forecast, month.budget),
    0,
  );
  const currentStageNumber =
    currentStage === 'portfolio' ? 1 : currentStage === 'forecast' ? 2 : 3;
  const currentStageLabel = {
    portfolio: 'Portfólio ativo',
    forecast: 'Forecast estatístico',
    budget: 'Orçamento anual',
  }[currentStage];
  const forecastAvailable = portfolioApproved || Boolean(overview?.latest_forecast);
  const budgetAvailable = Boolean(overview?.latest_budget);
  const workflowSteps = [
    {
      title: 'Portfólio ativo',
      detail: portfolioApproved
        ? `${overview?.portfolio?.active_products ?? 0} SKU(s) aprovados`
        : overview?.portfolio
          ? `${overview.portfolio.active_products} SKU(s) ativos · em revisão`
          : 'Selecione os itens do ano-base',
      complete: portfolioApproved,
      available: true,
      stage: 'portfolio' as const,
    },
    {
      title: 'Forecast estatístico',
      detail: overview?.latest_forecast
        ? `${overview.latest_forecast.line_count.toLocaleString('pt-BR')} linhas · corte ${overview.latest_forecast.cutoff_month}${forecastIsStale ? ' · desatualizado' : ''}`
        : 'Liberado após aprovação do portfólio',
      complete: Boolean(overview?.latest_forecast) && !forecastIsStale,
      available: forecastAvailable,
      stage: 'forecast' as const,
    },
    {
      title: 'Orçamento anual',
      detail: overview?.latest_budget
        ? `Versão ${overview.latest_budget.version_number} · ${overview.latest_budget.status}${budgetIsStale ? ' · desatualizado' : ''}`
        : 'Rascunho criado após o forecast',
      complete: budgetApproved && !budgetIsStale,
      available: budgetAvailable,
      stage: 'budget' as const,
    },
  ];

  const applyPortfolioStatus = (
    operation:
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
        },
  ) => {
    setPortfolioOperations((current) => {
      const remaining = current.filter((existing) => {
        if (existing.targetYear !== targetYear) return true;
        if (operation.kind === 'segment') {
          return existing.group_code !== operation.group_code;
        }
        if (existing.group_code !== operation.group_code) return true;
        if (existing.kind === 'segment') return true;
        if (existing.kind === 'category') {
          return existing.category !== operation.category;
        }
        return existing.category !== operation.category;
      });
      return [...remaining, { ...operation, targetYear }];
    });
  };

  const applyProductStatus = (
    product: AnnualProductCandidate,
    active: boolean,
  ) => {
    setPortfolioOperations((current) => {
      const withoutProductEdit = current.filter(
        (operation) =>
          operation.targetYear !== targetYear ||
          operation.kind !== 'product' ||
          operation.product_code !== product.product_code,
      );
      const originalActive = productActiveAfterOperations(
        product,
        withoutProductEdit.filter(
          (operation) => operation.targetYear === targetYear,
        ),
      );
      if (active === originalActive) return withoutProductEdit;
      return [
        ...withoutProductEdit,
        {
          targetYear,
          kind: 'product',
          product_code: product.product_code,
          active,
          originalActive,
          reason: product.reason,
          group_code: product.group_code,
          category: product.category,
          report_150_quantity: product.report_150_quantity,
          report_150_amount: product.report_150_amount,
        },
      ];
    });
  };

  const discardPortfolioChanges = () => {
    setPortfolioOperations((current) =>
      current.filter((operation) => operation.targetYear !== targetYear),
    );
  };

  return (
    <section className="annual-planning">
      <header className="planning-page-heading">
        <div>
          <h2>{currentStageLabel}</h2>
          <p>
            {currentStage === 'portfolio'
            ? 'Veja o resultado de 2026 por segmento e ajuste produtos, categorias ou segmentos. O impacto em volume e valor aparece na hora.'
              : currentStage === 'forecast'
                ? 'Gere uma previsão estatística de 12 meses a partir do portfólio aprovado.'
                : 'Revise e ajuste o orçamento mensal antes de aprovar a versão do ciclo.'}
          </p>
        </div>
        <div className="planning-heading-actions">
          <label className="year-picker">
            Ciclo
            <input
              type="number"
              min={new Date().getFullYear() + 1}
              max={new Date().getFullYear() + 10}
              value={targetYear}
              onChange={(event) => {
                const value = event.target.value;
                const nextYear = Number(value);
                if (value && Number.isInteger(nextYear)) {
                  setTargetYear(nextYear);
                  setProductOffset(0);
                  setBudgetOffset(0);
                  setSelectedGroup(undefined);
                  setSelectedCategory(undefined);
                  setSearch('');
                  setSearchInput('');
                  setCurrentStage('portfolio');
                }
              }}
            />
          </label>
          <button
            className="secondary-button"
            onClick={() => void reload()}
            disabled={loading || busy}
          >
            <RefreshCw size={14} className={loading ? 'spin' : undefined} />
            Atualizar base
          </button>
        </div>
      </header>

      {error && (
        <div className="notice error">
          <XCircle size={18} />
          {error}
        </div>
      )}
      {notice && (
        <div className="notice success">
          <CheckCircle2 size={18} />
          {notice}
        </div>
      )}

      <div className="planning-summary">
        <article className="planning-summary-card">
          <span className="summary-mark blue">01</span>
          <div>
            <small>Produtos ativos</small>
            <strong>
              {products ? activeProductCount.toLocaleString('pt-BR') : '—'}
            </strong>
            <span>{eligibleProductCount.toLocaleString('pt-BR')} produtos no ciclo</span>
          </div>
        </article>
        <article className="planning-summary-card">
          <span className="summary-mark green">B</span>
          <div>
            <small>Período de referência</small>
            <strong>
              {products
                ? formatMonthRange(
                    products.base_period_start,
                    products.base_period_end,
                  )
                : 'Carregando…'}
            </strong>
            <span>
              {products?.base_period_end
                ? 'Último mês fechado'
                : 'Período ainda sem mês fechado'}
            </span>
          </div>
        </article>
        <article className="planning-summary-card">
          <span className="summary-mark amber">{currentStageNumber}/3</span>
          <div>
            <small>Etapa atual</small>
            <strong>{currentStageLabel}</strong>
            <span>
              {currentStage === 'portfolio'
                ? 'Forecast liberado após aprovar o portfólio'
                : currentStage === 'forecast'
                  ? 'Gere 12 meses para iniciar o orçamento'
                  : 'Aprovação do orçamento é independente'}
            </span>
          </div>
        </article>
      </div>

      <div className="planning-workflow" aria-label="Etapas do ciclo S&OP">
        {workflowSteps.map((step, index) => {
          const active = currentStage === step.stage;
          return (
            <button
              type="button"
              className={`workflow-step${step.complete ? ' complete' : ''}${active ? ' active' : ''}`}
              key={step.title}
              onClick={() => setCurrentStage(step.stage)}
              disabled={!step.available}
              aria-current={active ? 'step' : undefined}
            >
              <span className="workflow-marker">
                {step.complete ? <CheckCircle2 size={16} /> : index + 1}
              </span>
              <div>
                <strong>{step.title}</strong>
                <small>{step.detail}</small>
              </div>
            </button>
          );
        })}
      </div>

      {currentStage !== 'portfolio' && overview?.latest_forecast &&
        overview.latest_forecast.products_without_history > 0 && (
          <div className="notice warning planning-notice">
            <AlertTriangle size={18} />
            {overview.latest_forecast.products_without_history} SKU(s) ativos sem
            histórico identificável não geraram linhas estatísticas.
          </div>
        )}

      {currentStage !== 'portfolio' && overview?.latest_forecast &&
        overview.latest_forecast.unresolved_account_count > 0 && (
          <details className="unresolved-details">
            <summary>
              <CircleHelp size={15} />
              {overview.latest_forecast.unresolved_account_count} conta(s) sem CPF/CNPJ
              válido — {overview.latest_forecast.unresolved_row_count} linhas e{' '}
              {overview.latest_forecast.unresolved_quantity} unidades fora da previsão
            </summary>
            <ul>
              {overview.latest_forecast.unresolved_accounts.map((account) => (
                <li key={`${account.customer_code}-${account.store_code}`}>
                  Conta {account.customer_code ?? '(vazia)'} / loja{' '}
                  {account.store_code ?? '(vazia)'}: {account.row_count} linhas,{' '}
                  {account.quantity} unidades
                </li>
              ))}
            </ul>
          </details>
        )}

      {currentStage === 'portfolio' && (
      <div className="planning-portfolio-layout">
        <PortfolioImpactPanel
          groups={portfolioGroups}
          totals={portfolioTotals}
          periodLabel={
            products
              ? `${formatMonthRange(products.base_period_start, products.base_period_end)} · ${products.base_year}`
              : `Ciclo ${targetYear - 1}`
          }
          loading={loading}
        />

        <section className="panel planning-section portfolio-workspace">
          <div className="panel-heading planning-panel-heading">
            <div>
              <h3>Portfólio ativo</h3>
              <p className="section-subtitle">
                Abra um segmento e uma categoria para revisar os produtos.
                Cada mudança atualiza o resultado de 2026 imediatamente.
              </p>
            </div>
            <span className="planning-candidate-count">
              {eligibleProductCount.toLocaleString('pt-BR')} produtos no ciclo
            </span>
          </div>

          <div className="portfolio-tree-toolbar">
            <div className="portfolio-tree-context" aria-live="polite">
              <strong>
                {selectedPortfolioCategory
                  ? `Categoria · ${selectedPortfolioCategory.category || 'Sem categoria'}`
                  : selectedPortfolioGroup
                    ? `Segmento · ${selectedPortfolioGroup.group_code || 'Sem segmento'}`
                    : 'Segmentos'}
              </strong>
              <small>
                {selectedPortfolioCategory
                  ? `${selectedPortfolioCategory.eligible_count.toLocaleString('pt-BR')} produtos nesta categoria`
                  : selectedPortfolioGroup
                    ? `${selectedPortfolioGroup.categories.length.toLocaleString('pt-BR')} categorias neste segmento`
                    : `${portfolioGroups.length.toLocaleString('pt-BR')} segmentos · expanda para explorar`}
              </small>
            </div>
            {selectedCategory !== undefined && (
              <form
                className="portfolio-tree-search"
                onSubmit={(event) => {
                  event.preventDefault();
                  setSearch(searchInput.trim());
                  setProductOffset(0);
                }}
              >
                <label className="planning-search">
                  <Search size={15} aria-hidden="true" />
                  <input
                    value={searchInput}
                    onChange={(event) => setSearchInput(event.target.value)}
                    placeholder="Buscar produto nesta categoria"
                    aria-label="Buscar produto nesta categoria"
                  />
                </label>
                <button
                  className="secondary-button"
                  type="submit"
                  disabled={loading || busy}
                >
                  Buscar
                </button>
              </form>
            )}
          </div>

          <div
            className="planning-table-wrap portfolio-tree-table-wrap"
            role="region"
            aria-label="Hierarquia do portfólio"
            aria-busy={loading}
            tabIndex={0}
          >
            <table className="planning-table portfolio-tree-table">
              <thead>
                <tr>
                  <th scope="col">Segmento / Categoria / SKU</th>
                  <th scope="col">Produtos</th>
                  <th scope="col">Quantidade Vendida</th>
                  <th scope="col">Valor Vendido</th>
                  <th scope="col">No portfólio</th>
                  <th scope="col">Ação</th>
                </tr>
              </thead>
              <tbody>
                {portfolioGroups.map((group) => {
                  const groupValue = group.group_code ?? '';
                  const groupLabel =
                    group.group_code || 'Sem segmento cadastrado';
                  const groupExpanded = selectedGroup === groupValue;
                  return (
                    <Fragment key={group.group_code ?? '__no_segment__'}>
                      <tr
                        className={`portfolio-tree-segment-row${groupExpanded ? ' expanded' : ''}`}
                      >
                        <td>
                          <button
                            type="button"
                            className="portfolio-tree-branch segment"
                            aria-expanded={groupExpanded}
                            aria-label={`${groupExpanded ? 'Recolher' : 'Expandir'} segmento ${groupLabel}`}
                            onClick={() => {
                              if (groupExpanded) {
                                setSelectedGroup(undefined);
                                setSelectedCategory(undefined);
                              } else {
                                setSelectedGroup(groupValue);
                                setSelectedCategory(undefined);
                              }
                              setSearch('');
                              setSearchInput('');
                              setProductOffset(0);
                            }}
                          >
                            <ChevronRight size={15} aria-hidden="true" />
                            <span className="portfolio-tree-node-copy">
                              <small>Segmento</small>
                              <strong>{groupLabel}</strong>
                            </span>
                          </button>
                        </td>
                        <td>{group.eligible_count.toLocaleString('pt-BR')}</td>
                        <td>
                          <div className="planning-quantity">
                            <strong>
                              {formatPortfolioQuantity(group.active_quantity)}
                            </strong>
                            <small>
                              de {formatPortfolioQuantity(group.eligible_quantity)}
                            </small>
                          </div>
                        </td>
                        <td>
                          <div className="planning-quantity">
                            <strong>
                              {formatPortfolioCurrency(group.active_value)}
                            </strong>
                            <small>
                              de {formatPortfolioCurrency(group.eligible_value)}
                            </small>
                          </div>
                        </td>
                        <td>
                          <span className="portfolio-active-count">
                            {group.active_count.toLocaleString('pt-BR')}
                            <small>/{group.eligible_count.toLocaleString('pt-BR')}</small>
                          </span>
                        </td>
                        <td>
                          <div className="portfolio-batch-actions">
                            <button
                              type="button"
                              aria-label={`Ativar todos os SKUs do segmento ${groupLabel}`}
                              onClick={() =>
                                applyPortfolioStatus({
                                  kind: 'segment',
                                  group_code: group.group_code,
                                  active: true,
                                })
                              }
                              disabled={
                                loading ||
                                busy ||
                                group.active_count === group.eligible_count
                              }
                            >
                              Ativar
                            </button>
                            <button
                              type="button"
                              aria-label={`Desativar todos os SKUs do segmento ${groupLabel}`}
                              onClick={() =>
                                applyPortfolioStatus({
                                  kind: 'segment',
                                  group_code: group.group_code,
                                  active: false,
                                })
                              }
                              disabled={loading || busy || group.active_count === 0}
                            >
                              Desativar
                            </button>
                          </div>
                        </td>
                      </tr>
                      {groupExpanded &&
                        group.categories.map((category) => {
                          const categoryValue = category.category ?? '';
                          const categoryLabel =
                            category.category || 'Sem categoria cadastrada';
                          const categoryExpanded =
                            selectedCategory === categoryValue;
                          return (
                            <Fragment
                              key={JSON.stringify([
                                group.group_code,
                                category.category,
                              ])}
                            >
                              <tr
                                className={`portfolio-tree-category-row${categoryExpanded ? ' expanded' : ''}`}
                              >
                                <td>
                                  <button
                                    type="button"
                                    className="portfolio-tree-branch category"
                                    aria-expanded={categoryExpanded}
                                    aria-label={`${categoryExpanded ? 'Recolher' : 'Expandir'} categoria ${categoryLabel}`}
                                    onClick={() => {
                                      setSelectedCategory(
                                        categoryExpanded ? undefined : categoryValue,
                                      );
                                      setSearch('');
                                      setSearchInput('');
                                      setProductOffset(0);
                                    }}
                                  >
                                    <ChevronRight size={14} aria-hidden="true" />
                                    <span className="portfolio-tree-node-copy">
                                      <small>Categoria</small>
                                      <strong>{categoryLabel}</strong>
                                    </span>
                                  </button>
                                </td>
                                <td>
                                  {category.eligible_count.toLocaleString('pt-BR')}
                                </td>
                                <td>
                                  <div className="planning-quantity">
                                    <strong>
                                      {formatPortfolioQuantity(
                                        category.active_quantity,
                                      )}
                                    </strong>
                                    <small>
                                      de{' '}
                                      {formatPortfolioQuantity(
                                        category.eligible_quantity,
                                      )}
                                    </small>
                                  </div>
                                </td>
                                <td>
                                  <div className="planning-quantity">
                                    <strong>
                                      {formatPortfolioCurrency(
                                        category.active_value,
                                      )}
                                    </strong>
                                    <small>
                                      de{' '}
                                      {formatPortfolioCurrency(
                                        category.eligible_value,
                                      )}
                                    </small>
                                  </div>
                                </td>
                                <td>
                                  <span className="portfolio-active-count">
                                    {category.active_count.toLocaleString('pt-BR')}
                                    <small>/{category.eligible_count.toLocaleString('pt-BR')}</small>
                                  </span>
                                </td>
                                <td>
                                  <div className="portfolio-batch-actions">
                                    <button
                                      type="button"
                                      aria-label={`Ativar todos os SKUs da categoria ${categoryLabel} do segmento ${groupLabel}`}
                                      onClick={() =>
                                        applyPortfolioStatus({
                                          kind: 'category',
                                          group_code: group.group_code,
                                          category: category.category,
                                          active: true,
                                        })
                                      }
                                      disabled={
                                        loading ||
                                        busy ||
                                        category.active_count ===
                                          category.eligible_count
                                      }
                                    >
                                      Ativar
                                    </button>
                                    <button
                                      type="button"
                                      aria-label={`Desativar todos os SKUs da categoria ${categoryLabel} do segmento ${groupLabel}`}
                                      onClick={() =>
                                        applyPortfolioStatus({
                                          kind: 'category',
                                          group_code: group.group_code,
                                          category: category.category,
                                          active: false,
                                        })
                                      }
                                      disabled={
                                        loading ||
                                        busy ||
                                        category.active_count === 0
                                      }
                                    >
                                      Desativar
                                    </button>
                                  </div>
                                </td>
                              </tr>
                              {categoryExpanded &&
                                !loading &&
                                products?.items.map((product) => (
                                  <tr
                                    className="portfolio-tree-sku-row"
                                    key={product.product_code}
                                  >
                                    <td>
                                      <div className="portfolio-tree-product">
                                        <span
                                          className="portfolio-tree-leaf"
                                          aria-hidden="true"
                                        />
                                        <span className="portfolio-tree-node-copy">
                                          <strong>{product.product_code}</strong>
                                          <small>
                                            {product.description ||
                                              'Sem descrição cadastrada'}
                                          </small>
                                        </span>
                                      </div>
                                    </td>
                                    <td>—</td>
                                    <td>
                                      <div className="planning-quantity">
                                        <strong>
                                          {formatPortfolioQuantity(
                                            toMetricNumber(
                                              product.report_150_quantity,
                                            ),
                                          )}
                                        </strong>
                                        <small>no ano-base</small>
                                      </div>
                                    </td>
                                    <td>
                                      <div className="planning-quantity">
                                        <strong>
                                          {formatPortfolioCurrency(
                                            toMetricNumber(
                                              product.report_150_amount,
                                            ),
                                          )}
                                        </strong>
                                        <small>no ano-base</small>
                                      </div>
                                    </td>
                                    <td>
                                      <label className="portfolio-sku-toggle">
                                        <input
                                          type="checkbox"
                                          checked={productActiveAfterOperations(
                                            product,
                                            pendingPortfolioOperations,
                                          )}
                                          disabled={loading || busy}
                                          aria-label={`${productActiveAfterOperations(product, pendingPortfolioOperations) ? 'Desativar' : 'Ativar'} produto ${product.product_code} no portfólio`}
                                          onChange={(event) =>
                                            applyProductStatus(
                                              product,
                                              event.target.checked,
                                            )
                                          }
                                        />
                                        <span>
                                          {productActiveAfterOperations(
                                            product,
                                            pendingPortfolioOperations,
                                          )
                                            ? 'Ativo'
                                            : 'Inativo'}
                                        </span>
                                      </label>
                                    </td>
                                    <td>Produto</td>
                                  </tr>
                                ))}
                              {categoryExpanded && loading && (
                                  <tr className="portfolio-tree-message-row">
                                    <td colSpan={6}>Carregando SKUs…</td>
                                  </tr>
                                )}
                              {categoryExpanded &&
                                !loading &&
                                products?.items.length === 0 && (
                                  <tr className="portfolio-tree-message-row">
                                    <td colSpan={6}>
                                      {search
                                        ? 'Nenhum SKU corresponde à busca.'
                                        : 'Nenhum SKU elegível nesta categoria.'}
                                    </td>
                                  </tr>
                                )}
                            </Fragment>
                          );
                        })}
                    </Fragment>
                  );
                })}
                {portfolioGroups.length === 0 && !loading && (
                  <tr className="portfolio-tree-message-row">
                    <td colSpan={6}>Nenhum segmento tem produtos neste ciclo.</td>
                  </tr>
                )}
                {loading && portfolioGroups.length === 0 && (
                  <tr className="portfolio-tree-message-row">
                    <td colSpan={6}>Carregando segmentos…</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="panel-footer planning-panel-footer portfolio-panel-footer">
            <div className="portfolio-footer-status">
              {selectedCategory !== undefined && (
                <div className="planning-pagination">
                  <button
                    className="icon-button"
                    onClick={() =>
                      setProductOffset(
                        Math.max(0, productOffset - PRODUCT_PAGE_SIZE),
                      )
                    }
                    disabled={productOffset === 0 || loading || busy}
                    aria-label="Página anterior de produtos"
                  >
                    <ChevronLeft size={16} />
                  </button>
                  <span>
                    {products && products.total > 0
                      ? `${productOffset + 1}–${Math.min(productOffset + products.items.length, products.total)} de ${products.total}`
                      : '0 produtos'}
                  </span>
                  <button
                    className="icon-button"
                    onClick={() =>
                      setProductOffset(productOffset + PRODUCT_PAGE_SIZE)
                    }
                    disabled={
                      !products ||
                      productOffset + PRODUCT_PAGE_SIZE >= products.total ||
                      loading ||
                      busy
                    }
                    aria-label="Próxima página de produtos"
                  >
                    <ChevronRight size={16} />
                  </button>
                </div>
              )}
              <span className="planning-page-note">
                {pendingPortfolioOperations.length > 0
                  ? `${pendingPortfolioOperations.length} alteração(ões) por salvar`
                  : `${activeProductCount.toLocaleString('pt-BR')} de ${eligibleProductCount.toLocaleString('pt-BR')} produtos ativos`}
              </span>
            </div>
            <div className="portfolio-actions">
              <button
                className="secondary-button"
                onClick={discardPortfolioChanges}
                disabled={
                  loading || busy || pendingPortfolioOperations.length === 0
                }
                title="Descarta todas as alterações ainda não salvas deste ciclo."
              >
                <RefreshCw size={14} /> Desfazer alterações
              </button>
              <button
                className="primary-button"
                onClick={savePortfolio}
                disabled={
                  loading || busy || pendingPortfolioOperations.length === 0
                }
                title="Salva todas as alterações feitas neste ciclo."
              >
                <Save size={14} /> Salvar alterações
              </button>
              <button
                className="secondary-button"
                onClick={doApprovePortfolio}
                disabled={
                  loading ||
                  busy ||
                  !overview?.portfolio ||
                  portfolioApproved ||
                  pendingPortfolioOperations.length > 0
                }
              >
                <ShieldCheck size={14} /> Aprovar portfólio
              </button>
            </div>
          </div>
          <p className="portfolio-approval-note">
            {pendingPortfolioOperations.length > 0
              ? 'Salve as alterações antes de aprovar.'
              : 'A aprovação do portfólio libera a etapa de forecast.'}
          </p>
        </section>
      </div>
      )}

      {currentStage === 'forecast' && (
      <div className="planning-stage-grid">
        <section className="panel planning-stage-card">
          <div className="planning-stage-heading">
            <h3><span className="step-number">2</span> Forecast estatístico</h3>
            <span className={`stage-status${overview?.latest_forecast ? ' complete' : ''}`}>
              {overview?.latest_forecast
                ? forecastIsStale
                  ? 'DESATUALIZADO'
                  : 'GERADO'
                : portfolioApproved
                  ? 'LIBERADO'
                  : 'AGUARDA APROVAÇÃO'}
            </span>
          </div>
          <p className="planning-stage-description">
            O motor seleciona o modelo por backtest temporal e calcula os próximos
            12 meses por SKU e cliente, mantendo CPF e CNPJ como identidades distintas.
          </p>
          <div className="planning-stage-actions">
            <small>
              {pendingPortfolioOperations.length > 0 ||
              pendingBudgetEdits.length > 0
                ? 'Salve as alterações pendentes antes de gerar o forecast.'
                : portfolioApproved
                  ? forecastIsStale
                    ? 'A versão atual do portfólio mudou; gere um novo forecast.'
                    : 'Pode gerar uma nova versão do forecast.'
                  : 'Aprove o portfólio para liberar o motor estatístico.'}
            </small>
            <button
              className="primary-button"
              onClick={startForecast}
              disabled={
                loading ||
                busy ||
                !portfolioApproved ||
                pendingPortfolioOperations.length > 0 ||
                pendingBudgetEdits.length > 0
              }
            >
              <Play size={14} />
              {overview?.latest_forecast ? 'Gerar nova versão' : 'Gerar 12 meses'}
            </button>
          </div>
          {forecastIsStale && (
            <div className="notice warning planning-notice">
              <AlertTriangle size={18} />
              Este forecast pertence a uma versão anterior do portfólio. Gere uma
              nova versão para continuar com os dados atuais.
            </div>
          )}
          <button
            type="button"
            className="text-button stage-back-button"
            onClick={() => setCurrentStage('portfolio')}
          >
            <ChevronLeft size={14} /> Voltar ao portfólio
          </button>
        </section>
        <aside className="panel planning-stage-insights">
          <div className="stage-insight-heading">
            <span className="planning-drop-mark" aria-hidden="true">
              <Droplet size={17} />
            </span>
            <div>
              <h3>Saída do motor</h3>
              <small>
                {overview?.latest_forecast
                  ? `Última versão · corte ${overview.latest_forecast.cutoff_month}`
                  : 'Resumo disponível após a primeira execução'}
              </small>
            </div>
          </div>
          {overview?.latest_forecast ? (
            <div className="planning-stage-metrics">
              <div>
                <small>Linhas previstas</small>
                <strong>
                  {overview.latest_forecast.line_count.toLocaleString('pt-BR')}
                </strong>
              </div>
              <div>
                <small>SKUs sem histórico</small>
                <strong>
                  {overview.latest_forecast.products_without_history.toLocaleString('pt-BR')}
                </strong>
              </div>
            </div>
          ) : (
            <div className="planning-stage-note">
              A execução gera 12 meses por SKU e cliente, usando o portfólio
              aprovado e os dados históricos disponíveis.
            </div>
          )}
          <div className="forecast-method-note">
            <strong>Regras da série</strong>
            <p>
              qtpedido do report 150 é a série prevista. O report 629 define
              elegibilidade e não soma volume ao forecast.
            </p>
          </div>
        </aside>
      </div>
      )}

      {currentStage === 'budget' && (
      <div className="planning-stage-grid">
        <section className="panel planning-stage-card budget-stage-card">
          <div className="planning-stage-heading">
            <h3><span className="step-number">3</span> Orçamento anual</h3>
            {overview?.latest_budget && (
              <span
                className={`stage-status${budgetApproved ? ' complete' : ''}`}
              >
                {overview.latest_budget.status.toUpperCase()}
              </span>
            )}
          </div>
          <p className="planning-stage-description">
            O rascunho parte do forecast e pode ser editado por mês. Aprovar o
            orçamento é uma decisão separada da aprovação do portfólio.
          </p>
          {budgetIsStale && (
            <div className="notice warning planning-notice">
              <AlertTriangle size={18} />
              Este orçamento foi criado com uma versão anterior do portfólio ou
              forecast. Gere um novo forecast para criar uma versão atualizada.
            </div>
          )}

          {!budget && !loading && (
            <div className="empty-state">
              O rascunho será criado após a geração do forecast anual.
            </div>
          )}
          {budget && (
            <>
              <div className="planning-budget-toolbar">
                <span>
                  Versão {budget.version_number} · {budget.total_pairs} combinações
                  SKU/cliente · {budget.status}
                </span>
                <div className="planning-budget-actions">
                  <button
                    className="primary-button"
                    onClick={saveBudget}
                    disabled={
                      loading ||
                      busy ||
                      budgetIsStale ||
                      !budgetIsDraft ||
                      pendingBudgetEdits.length === 0
                    }
                  >
                    <Save size={14} /> Salvar alterações
                  </button>
                  {budgetIsDraft && (
                    <button
                      className="secondary-button"
                      onClick={doApproveBudget}
                      disabled={
                        loading ||
                        busy ||
                        budgetIsStale ||
                        pendingBudgetEdits.length > 0
                      }
                    >
                      <ShieldCheck size={14} /> Aprovar orçamento
                    </button>
                  )}
                </div>
              </div>
              <div className="budget-groups">
                {budget.items.map((group) => (
                  <article
                    className="budget-group"
                    key={`${group.product_code}-${group.customer_tax_id_type}-${group.customer_tax_id}`}
                  >
                    <div className="budget-group-heading">
                      <div>
                        <strong>{group.product_code} · {group.product_description}</strong>
                        <small>
                          {group.customer_name} · {group.customer_tax_id_type}{' '}
                          {group.customer_tax_id}
                        </small>
                      </div>
                    </div>
                    <div className="budget-months">
                      {group.months.map((month) => {
                        const editKey = budgetEditKey(
                          targetYear,
                          budget.budget_id,
                          group,
                          month.month,
                        );
                        return (
                          <label key={month.month}>
                            <span>{month.month.slice(0, 7)}</span>
                            <small>
                              Forecast{' '}
                              {Number(month.forecast_quantity).toLocaleString('pt-BR')}
                            </small>
                            <input
                              type="number"
                              min="0"
                              step="0.000001"
                              value={
                                budgetEdits[editKey]?.budget_quantity ??
                                month.budget_quantity
                              }
                              disabled={
                                !budgetIsDraft ||
                                budgetIsStale ||
                                loading ||
                                busy
                              }
                              onChange={(event) => {
                                setBudgetEdits((current) => ({
                                  ...current,
                                  [editKey]: {
                                    targetYear,
                                    budgetId: budget.budget_id,
                                    product_code: group.product_code,
                                    customer_tax_id_type:
                                      group.customer_tax_id_type,
                                    customer_tax_id: group.customer_tax_id,
                                    target_month: month.month,
                                    budget_quantity: event.target.value,
                                  },
                                }));
                              }}
                            />
                          </label>
                        );
                      })}
                    </div>
                  </article>
                ))}
              </div>
              <div className="panel-footer">
                <div className="planning-pagination">
                  <button
                    className="icon-button"
                    onClick={() =>
                      setBudgetOffset(Math.max(0, budgetOffset - BUDGET_PAGE_SIZE))
                    }
                    disabled={budgetOffset === 0 || loading || busy}
                    aria-label="Página anterior do orçamento"
                  >
                    <ChevronLeft size={16} />
                  </button>
                  <span>
                    {budget.total_pairs > 0
                      ? `${budgetOffset + 1}–${Math.min(budgetOffset + budget.items.length, budget.total_pairs)} de ${budget.total_pairs}`
                      : '0 combinações'}
                  </span>
                  <button
                    className="icon-button"
                    onClick={() => setBudgetOffset(budgetOffset + BUDGET_PAGE_SIZE)}
                    disabled={
                      budgetOffset + BUDGET_PAGE_SIZE >= budget.total_pairs ||
                      loading ||
                      busy
                    }
                    aria-label="Próxima página do orçamento"
                  >
                    <ChevronRight size={16} />
                  </button>
                </div>
              </div>
            </>
          )}
          <button
            type="button"
            className="text-button stage-back-button"
            onClick={() => setCurrentStage('forecast')}
          >
            <ChevronLeft size={14} /> Voltar ao forecast
          </button>
        </section>
        <aside className="panel budget-insights">
          <div className="budget-insights-heading">
            <span className="planning-drop-mark" aria-hidden="true">
              <Droplet size={17} />
            </span>
            <div>
              <h3>Ritmo do orçamento</h3>
              <small>Forecast × orçamento por mês</small>
            </div>
          </div>
          {budget && budgetMonthlySummary.length > 0 ? (
            <>
              <p className="budget-chart-copy">
                Somatório das {budget.items.length} combinações exibidas nesta página.
              </p>
              <div
                className="budget-chart"
                role="img"
                aria-label={`Comparação mensal entre forecast e orçamento na página atual: ${budgetMonthlySummary
                  .map(
                    (month) =>
                      `${formatMonth(month.month, false)}: forecast ${month.forecast.toLocaleString('pt-BR')}, orçamento ${month.budget.toLocaleString('pt-BR')}`,
                  )
                  .join('; ')}`}
              >
                {budgetMonthlySummary.map((month) => (
                  <div
                    className="budget-chart-month"
                    key={month.month}
                    title={`${formatMonth(month.month, true)} · forecast ${month.forecast.toLocaleString('pt-BR')} · orçamento ${month.budget.toLocaleString('pt-BR')}`}
                  >
                    <div className="budget-chart-bars">
                      <span
                        className={`budget-chart-bar forecast${month.forecast > 0 ? ' has-value' : ''}`}
                        style={{
                          height: budgetMonthlyMax
                            ? `${Math.max((month.forecast / budgetMonthlyMax) * 100, month.forecast > 0 ? 3 : 0)}%`
                            : '0%',
                        }}
                      />
                      <span
                        className="budget-chart-bar budget"
                        style={{
                          height: budgetMonthlyMax
                            ? `${Math.max((month.budget / budgetMonthlyMax) * 100, month.budget > 0 ? 3 : 0)}%`
                            : '0%',
                        }}
                      />
                    </div>
                    <small>{formatMonth(month.month, false)}</small>
                  </div>
                ))}
              </div>
              <div className="budget-chart-legend">
                <span><i className="forecast" /> Forecast</span>
                <span><i className="budget" /> Orçamento</span>
              </div>
              <small className="budget-chart-caption">
                Valores agregados somente para as combinações desta página. A tabela
                continua sendo a referência para edição por SKU/cliente.
              </small>
            </>
          ) : (
            <div className="budget-empty">
              O comparativo mensal aparecerá após a geração do forecast e a criação
              do rascunho do orçamento.
            </div>
          )}
        </aside>
      </div>
      )}
    </section>
  );
}
