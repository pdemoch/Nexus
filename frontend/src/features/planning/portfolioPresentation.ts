import type {
  AnnualProductCategorySummary,
  AnnualProductGroupSummary,
} from '../../types';

export type PortfolioCategorySummary = Omit<
  AnnualProductCategorySummary,
  'eligible_quantity' | 'active_quantity' | 'eligible_value' | 'active_value'
> & {
  eligible_quantity: number;
  active_quantity: number;
  eligible_value: number;
  active_value: number;
};

export type PortfolioGroupSummary = Omit<
  AnnualProductGroupSummary,
  | 'eligible_quantity'
  | 'active_quantity'
  | 'eligible_value'
  | 'active_value'
  | 'categories'
> & {
  eligible_quantity: number;
  active_quantity: number;
  eligible_value: number;
  active_value: number;
  categories: PortfolioCategorySummary[];
};

export type PortfolioTotals = Pick<
  PortfolioGroupSummary,
  | 'eligible_quantity'
  | 'active_quantity'
  | 'eligible_value'
  | 'active_value'
>;

const PORTFOLIO_CURRENCY_FORMATTER = new Intl.NumberFormat('pt-BR', {
  style: 'currency',
  currency: 'BRL',
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});

export function toMetricNumber(value: string | number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function formatPortfolioQuantity(value: number): string {
  return value.toLocaleString('pt-BR', { maximumFractionDigits: 0 });
}

export function formatPortfolioCurrency(value: number): string {
  return PORTFOLIO_CURRENCY_FORMATTER.format(value);
}

export function formatPortfolioShare(value: number, total: number): string {
  if (total <= 0 || value <= 0) return '0%';
  return `${Math.round((value / total) * 100)}%`;
}
