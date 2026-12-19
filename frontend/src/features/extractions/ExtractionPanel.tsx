import {
  Activity,
  CheckCircle2,
  ChevronDown,
  Clock3,
  LoaderCircle,
  Play,
  XCircle,
} from 'lucide-react';
import { formatBytes, formatNumber } from '../../shared/formatters';
import type { Dataset, ExtractionRun } from '../../types';

type ExtractionPanelProps = {
  datasets: Dataset[];
  latestRunByReport: ReadonlyMap<number, ExtractionRun>;
  selected: number[];
  startDate: string;
  endDate: string;
  maxDate: string;
  loading: boolean;
  submitting: boolean;
  tokenConfigured: boolean | null;
  refreshWindowStart: string;
  refreshWindowEnd: string;
  expanded: number | null;
  onStartDateChange: (value: string) => void;
  onEndDateChange: (value: string) => void;
  onToggleDataset: (reportId: number) => void;
  onToggleAll: () => void;
  onEnqueue: () => void;
  onSelectRefreshWindow: () => void;
  onSelectFullHistory: () => void;
  onToggleExpanded: (reportId: number) => void;
};

function StatusBadge({ status }: { status: string }) {
  const config = {
    queued: { label: 'Na fila', className: 'queued', icon: Clock3 },
    running: { label: 'Executando', className: 'running', icon: LoaderCircle },
    completed: { label: 'Concluída', className: 'completed', icon: CheckCircle2 },
    failed: { label: 'Falhou', className: 'failed', icon: XCircle },
  }[status] ?? { label: status, className: 'queued', icon: Activity };
  const Icon = config.icon;

  return (
    <span className={`status-badge ${config.className}`}>
      <Icon size={14} className={status === 'running' ? 'spin' : ''} />
      {config.label}
    </span>
  );
}

export function ExtractionPanel({
  datasets,
  latestRunByReport,
  selected,
  startDate,
  endDate,
  maxDate,
  loading,
  submitting,
  tokenConfigured,
  refreshWindowStart,
  refreshWindowEnd,
  expanded,
  onStartDateChange,
  onEndDateChange,
  onToggleDataset,
  onToggleAll,
  onEnqueue,
  onSelectRefreshWindow,
  onSelectFullHistory,
  onToggleExpanded,
}: ExtractionPanelProps) {
  const datedCount = datasets.filter((dataset) => dataset.extraction_mode === 'date').length;
  const catalogLoading = loading && datasets.length === 0;

  return (
    <div className="extraction-surface">
      <section className="report-selection-view">
        <div className="panel datasets-panel">
          <div className="panel-heading">
            <div>
              <h3>
                Relatórios Gobi{' '}
                <span className="count">
                  {catalogLoading ? '…' : formatNumber(datasets.length)}
                </span>
              </h3>
            </div>
            <div className="dataset-heading-actions">
              <span className="dataset-selection-count">
                {catalogLoading
                  ? 'Catálogo carregando'
                  : `${formatNumber(selected.length)} de ${formatNumber(datasets.length)} selecionado(s)`}
              </span>
              <button
                type="button"
                className="text-button"
                disabled={loading || datasets.length === 0}
                onClick={onToggleAll}
              >
                {selected.length > 0 && selected.length === datasets.length
                  ? 'Limpar seleção'
                  : 'Selecionar todos'}
              </button>
              {tokenConfigured !== true && (
                <small id="extraction-token-hint" className="enqueue-hint">
                  {tokenConfigured === false
                    ? 'Configure um token GOBI no serviço para habilitar o enfileiramento.'
                    : 'A configuração do GOBI ainda não foi confirmada; atualize os dados para tentar novamente.'}
                </small>
              )}
              <button
                type="button"
                className="primary-button"
                disabled={
                  submitting ||
                  selected.length === 0 ||
                  tokenConfigured !== true
                }
                aria-describedby={
                  tokenConfigured === true ? undefined : 'extraction-token-hint'
                }
                onClick={onEnqueue}
              >
                {submitting ? (
                  <LoaderCircle size={16} className="spin" />
                ) : (
                  <Play size={16} />
                )}
                Enfileirar extração
              </button>
            </div>
          </div>

          <div className="date-controls">
            <label>
              <span>Início do histórico</span>
              <input
                type="date"
                value={startDate}
                max={endDate || maxDate}
                onChange={(event) => onStartDateChange(event.target.value)}
              />
            </label>
            <label>
              <span>Data final</span>
              <input
                type="date"
                value={endDate}
                min={startDate}
                max={maxDate}
                onChange={(event) => onEndDateChange(event.target.value)}
              />
            </label>
            <div className="date-presets">
              <button
                type="button"
                className="secondary-button"
                onClick={onSelectRefreshWindow}
              >
                Aplicar janela automática · 3 meses
              </button>
              <button
                type="button"
                className="secondary-button"
                onClick={onSelectFullHistory}
              >
                Histórico completo · desde 2021
              </button>
            </div>
            <span className="date-hint">
              {catalogLoading
                ? 'Carregando catálogo de relatórios…'
                : `${datedCount} relatórios temporais · janela de 3 meses: ${refreshWindowStart || '—'} a ${refreshWindowEnd}. Aplicar um período não inicia a extração.`}
            </span>
          </div>

          <div className="dataset-list">
            {catalogLoading ? (
              <div className="empty-state">
                <LoaderCircle className="spin" /> Carregando catálogo…
              </div>
            ) : datasets.length === 0 ? (
              <div className="empty-state">
                Nenhum relatório disponível no catálogo.
              </div>
            ) : (
              datasets.map((dataset) => {
                const latest =
                  latestRunByReport.get(dataset.report_id) ?? dataset.latest_run;
                const isExpanded = expanded === dataset.report_id;
                return (
                  <article
                    className={`dataset-row ${selected.includes(dataset.report_id) ? 'selected' : ''}`}
                    key={dataset.report_id}
                  >
                    <label className="dataset-main">
                      <input
                        type="checkbox"
                        checked={selected.includes(dataset.report_id)}
                        onChange={() => onToggleDataset(dataset.report_id)}
                      />
                      <span className="report-id">{dataset.report_id}</span>
                      <span className="dataset-name">
                        <strong>{dataset.name}</strong>
                        <small>
                          {dataset.retention_policy === 'daily_history'
                            ? 'Snapshot com histórico diário'
                            : dataset.extraction_mode === 'date'
                              ? 'Histórico por data'
                              : 'Snapshot atual'}
                        </small>
                      </span>
                      <span className={`retention ${dataset.retention_policy}`}>
                        {dataset.retention_policy === 'history'
                          ? 'Histórico'
                          : dataset.retention_policy === 'daily_history'
                            ? 'Histórico diário'
                            : 'Substitui o atual'}
                      </span>
                    </label>
                    <div className="dataset-result">
                      {latest ? (
                        <>
                          <StatusBadge status={latest.status} />
                          {latest.status === 'completed' && (
                            <span>
                              {formatNumber(dataset.stored_rows)} linhas armazenadas ·{' '}
                              {formatBytes(dataset.stored_bytes)}
                            </span>
                          )}
                          {latest.status === 'running' && (
                            <span>
                              {formatNumber(latest.progress_current)}/
                              {formatNumber(latest.progress_total)}{' '}
                              {dataset.extraction_mode === 'date' ? 'dias' : 'etapas'}
                            </span>
                          )}
                          <button
                            type="button"
                            className="expand-button"
                            aria-label={`Detalhes do report ${dataset.report_id}`}
                            aria-expanded={isExpanded}
                            onClick={() => onToggleExpanded(dataset.report_id)}
                          >
                            <ChevronDown
                              size={16}
                              className={isExpanded ? 'rotated' : ''}
                            />
                          </button>
                        </>
                      ) : (
                        <span className="muted">Ainda não extraído</span>
                      )}
                    </div>
                    {isExpanded && latest && (
                      <div className="dataset-details">
                        <div><b>Execução:</b> {latest.run_id}</div>
                        <div>
                          <b>JSON recebido (sem compressão):</b>{' '}
                          {formatBytes(latest.source_bytes)}
                        </div>
                        <div>
                          <b>Arquivo bruto:</b>{' '}
                          {latest.artifact_paths?.join(', ') || '—'}
                        </div>
                        {latest.error_message && (
                          <div className="detail-error">
                            <b>Erro:</b> {latest.error_message}
                          </div>
                        )}
                        {latest.schema && (
                          <div className="schema-list">
                            <b>Campos observados ({Object.keys(latest.schema).length})</b>
                            <div>
                              {Object.entries(latest.schema).map(([field, types]) => (
                                <span className="schema-chip" key={field}>
                                  {field}<small>{types.join(' | ')}</small>
                                </span>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </article>
                );
              })
            )}
          </div>

          <div className="panel-footer">
            <span>
              {catalogLoading
                ? 'Catálogo indisponível'
                : `${formatNumber(selected.length)} de ${formatNumber(datasets.length)} selecionado(s)`}
            </span>
          </div>
        </div>

      </section>
    </div>
  );
}
