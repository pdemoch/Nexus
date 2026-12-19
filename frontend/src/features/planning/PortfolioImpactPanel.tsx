import type { CSSProperties } from 'react';
import {
  formatPortfolioCurrency,
  formatPortfolioQuantity,
  formatPortfolioShare,
  type PortfolioGroupSummary,
  type PortfolioTotals,
} from './portfolioPresentation';

const PORTFOLIO_DROP_PATH =
  'M80 10C68 28 35 62 29 94c-8 39 15 64 51 64s59-25 51-64C125 62 92 28 80 10Z';
const LIQUID_TOP = 12;
const LIQUID_BOTTOM = 158;
const LIQUID_HEIGHT = LIQUID_BOTTOM - LIQUID_TOP;
const SEGMENT_PALETTE = [
  { base: '#80513f', dark: '#56372d', light: '#b67c5f' },
  { base: '#438c73', dark: '#28644f', light: '#73b69a' },
  { base: '#d2a33e', dark: '#9f741f', light: '#f0ce75' },
  { base: '#397da3', dark: '#23546f', light: '#72afd0' },
  { base: '#8170a6', dark: '#554873', light: '#b0a1d0' },
  { base: '#c76c55', dark: '#914937', light: '#e49d82' },
  { base: '#6e8460', dark: '#4b5c41', light: '#a6ba91' },
];

type PortfolioMetric = 'quantity' | 'value';

function PortfolioLiquidDrop({
  label,
  metric,
  groups,
  activeTotal,
  eligibleTotal,
}: {
  label: string;
  metric: PortfolioMetric;
  groups: PortfolioGroupSummary[];
  activeTotal: number;
  eligibleTotal: number;
}) {
  let filledHeight = 0;
  const layers = groups
    .map((group, index) => ({
      group,
      color: SEGMENT_PALETTE[index % SEGMENT_PALETTE.length],
    }))
    .sort((left, right) => {
      const leftPrimary =
        metric === 'quantity'
          ? left.group.eligible_quantity
          : left.group.eligible_value;
      const rightPrimary =
        metric === 'quantity'
          ? right.group.eligible_quantity
          : right.group.eligible_value;
      if (leftPrimary !== rightPrimary) return rightPrimary - leftPrimary;

      const leftSecondary =
        metric === 'quantity'
          ? left.group.eligible_value
          : left.group.eligible_quantity;
      const rightSecondary =
        metric === 'quantity'
          ? right.group.eligible_value
          : right.group.eligible_quantity;
      return rightSecondary - leftSecondary;
    })
    .map(({ group, color }, index) => {
      const amount =
        metric === 'quantity' ? group.active_quantity : group.active_value;
      const height =
        eligibleTotal > 0
          ? (LIQUID_HEIGHT * amount) / eligibleTotal
          : 0;
      const y = LIQUID_BOTTOM - filledHeight - height;
      filledHeight += height;
      return { group, index, color, height, y };
    });
  const surfaceY = LIQUID_BOTTOM - filledHeight;
  const gradientPrefix = `portfolio-${metric}`;
  const share = eligibleTotal > 0 ? (activeTotal / eligibleTotal) * 100 : 0;

  return (
    <div className="portfolio-liquid-metric">
      <div className="portfolio-liquid-label">
        <strong>{label}</strong>
        <span>{formatPortfolioShare(activeTotal, eligibleTotal)}</span>
      </div>
      <svg
        className="portfolio-liquid-drop"
        viewBox="0 0 160 170"
        role="img"
        aria-label={`${label}: ${share.toFixed(1)} por cento ativo no ano-base`}
      >
        <defs>
          <clipPath id={`${gradientPrefix}-clip`}>
            <path d={PORTFOLIO_DROP_PATH} />
          </clipPath>
          <linearGradient id={`${gradientPrefix}-glass`} x1="0" x2="1">
            <stop offset="0" stopColor="#ffffff" stopOpacity=".04" />
            <stop offset=".48" stopColor="#ffffff" stopOpacity=".35" />
            <stop offset="1" stopColor="#163c32" stopOpacity=".12" />
          </linearGradient>
          {layers.map(({ index, color }) => (
            <linearGradient
              key={index}
              id={`${gradientPrefix}-segment-${index}`}
              x1="0"
              x2="1"
            >
              <stop offset="0" stopColor={color.dark} />
              <stop offset=".45" stopColor={color.light} />
              <stop offset="1" stopColor={color.base} />
            </linearGradient>
          ))}
        </defs>
        <path className="portfolio-liquid-base" d={PORTFOLIO_DROP_PATH} />
        <g clipPath={`url(#${gradientPrefix}-clip)`}>
          {layers.map(({ group, index, height, y }) => (
            <rect
              key={group.group_code ?? '__no_segment__'}
              className="portfolio-liquid-layer"
              x="8"
              y="0"
              width="144"
              height={LIQUID_HEIGHT}
              transform={`translate(0 ${y}) scale(1 ${height / LIQUID_HEIGHT})`}
              fill={`url(#${gradientPrefix}-segment-${index})`}
            />
          ))}
          <ellipse
            className="portfolio-liquid-surface"
            cx="80"
            rx="38"
            ry="2.6"
            style={
              {
                '--surface-y': `${surfaceY}px`,
                opacity: activeTotal > 0 ? 1 : 0,
              } as CSSProperties
            }
          />
          <rect
            className="portfolio-liquid-sheen"
            x="0"
            y="0"
            width="160"
            height="170"
            fill={`url(#${gradientPrefix}-glass)`}
          />
        </g>
        <path
          className="portfolio-liquid-highlight"
          d="M66 31C56 47 42 65 38 84"
        />
        <path className="portfolio-liquid-outline" d={PORTFOLIO_DROP_PATH} />
      </svg>
    </div>
  );
}

export function PortfolioImpactPanel({
  groups,
  totals,
  periodLabel,
  loading,
}: {
  groups: PortfolioGroupSummary[];
  totals: PortfolioTotals;
  periodLabel: string;
  loading: boolean;
}) {
  return (
    <aside
      className="panel portfolio-impact-panel"
      aria-label="Impacto do portfólio no ano-base"
    >
      <div className="portfolio-impact-heading">
        <h3>Resultado do ano-base</h3>
        <p>{periodLabel}</p>
      </div>
      {groups.length === 0 ? (
        <p className="portfolio-impact-empty" aria-live="polite">
          {loading
            ? 'Carregando o resultado do ano-base…'
            : 'Não há produtos para representar neste ciclo.'}
        </p>
      ) : (
        <>
          <div className="portfolio-liquid-pair">
            <PortfolioLiquidDrop
              label="Volume"
              metric="quantity"
              groups={groups}
              activeTotal={totals.active_quantity}
              eligibleTotal={totals.eligible_quantity}
            />
            <PortfolioLiquidDrop
              label="Valor"
              metric="value"
              groups={groups}
              activeTotal={totals.active_value}
              eligibleTotal={totals.eligible_value}
            />
          </div>
          <div
            className="portfolio-impact-totalizers"
            aria-live="polite"
            aria-atomic="true"
          >
            <div>
              <span>Quantidade Vendida</span>
              <strong>{formatPortfolioQuantity(totals.active_quantity)}</strong>
              <small>
                de {formatPortfolioQuantity(totals.eligible_quantity)} no
                ano-base
              </small>
            </div>
            <div>
              <span>Valor Vendido</span>
              <strong>{formatPortfolioCurrency(totals.active_value)}</strong>
              <small>
                de {formatPortfolioCurrency(totals.eligible_value)} no ano-base
              </small>
            </div>
          </div>
          <div className="portfolio-impact-legend">
            <div className="portfolio-impact-legend-heading">
              <strong>Participação por segmento</strong>
              <span>Volume</span>
              <span>Valor</span>
            </div>
            <ul>
              {groups.map((group, index) => {
                const color =
                  SEGMENT_PALETTE[index % SEGMENT_PALETTE.length];
                return (
                  <li key={group.group_code ?? '__no_segment__'}>
                    <span className="portfolio-impact-segment">
                      <i style={{ backgroundColor: color.base }} />
                      {group.group_code || 'Sem segmento'}
                    </span>
                    <span>
                      {formatPortfolioShare(
                        group.active_quantity,
                        totals.eligible_quantity,
                      )}
                    </span>
                    <span>
                      {formatPortfolioShare(
                        group.active_value,
                        totals.eligible_value,
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        </>
      )}
    </aside>
  );
}
