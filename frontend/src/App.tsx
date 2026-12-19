import { useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import {
  Activity,
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  Clock3,
  Database,
  FileSpreadsheet,
  HardDrive,
  PanelLeftClose,
  PanelLeftOpen,
  Play,
  RefreshCw,
  Server,
  TableProperties,
  XCircle,
} from 'lucide-react';
import { ExtractionPanel } from './features/extractions/ExtractionPanel';
import { ExtractionMonitorPanel } from './features/extractions/ExtractionMonitorPanel';
import { ExtractionOverviewPanel } from './features/extractions/ExtractionOverviewPanel';
import { PadronizacaoImportPanel } from './features/extractions/PadronizacaoImportPanel';
import { AnnualPlanningPanel } from './features/planning/AnnualPlanningPanel';
import { ValidationPanel } from './features/validation/ValidationPanel';
import { createRuns } from './shared/api/client';
import { formatBytes, formatNumber } from './shared/formatters';
import { useWorkbenchData } from './shared/hooks/useWorkbenchData';
import type { ExtractionRun } from './types';

const today = () => {
  const date = new Date();
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
};

const rollingWindowStart = (endDate: string) => {
  const [year, month] = endDate.split('-').map(Number);
  const monthIndex = year * 12 + month - 4;
  const startYear = Math.floor(monthIndex / 12);
  const startMonth = monthIndex - startYear * 12 + 1;
  return `${startYear}-${String(startMonth).padStart(2, '0')}-01`;
};

export default function App() {
  const {
    datasets,
    runs,
    stats,
    loading,
    error,
    setError,
    refresh,
  } = useWorkbenchData();
  const [selected, setSelected] = useState<number[]>([]);
  const [startDate, setStartDate] = useState(today());
  const [endDate, setEndDate] = useState(today());
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState('');
  const [expanded, setExpanded] = useState<number | null>(null);
  const [activeView, setActiveView] = useState<
    'extraction' | 'validation' | 'planning'
  >('extraction');
  const [extractionView, setExtractionView] = useState<
    'overview' | 'padronizacao' | 'reports' | 'monitor'
  >('overview');
  const [monitorRunIds, setMonitorRunIds] = useState<string[]>([]);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const selectionInitialized = useRef(false);
  const refreshWindowInitialized = useRef(false);
  const serverRefreshWindow =
    stats?.refresh_window_start && stats.refresh_window_end
      ? {
          start: stats.refresh_window_start,
          end: stats.refresh_window_end,
        }
      : null;
  const refreshWindowEnd = serverRefreshWindow?.end ?? today();
  const refreshWindowStart =
    serverRefreshWindow?.start ?? rollingWindowStart(refreshWindowEnd);

  useEffect(() => {
    if (!selectionInitialized.current) {
      if (datasets.length === 0) return;
      setSelected(datasets.map((item) => item.report_id));
      selectionInitialized.current = true;
      return;
    }
    setSelected((current) => {
      const next = current.filter((id) =>
        datasets.some((item) => item.report_id === id),
      );
      return next.length === current.length ? current : next;
    });
  }, [datasets]);

  useEffect(() => {
    if (
      !stats?.refresh_window_start ||
      !stats.refresh_window_end ||
      refreshWindowInitialized.current
    ) return;
    setStartDate(stats.refresh_window_start);
    setEndDate(stats.refresh_window_end);
    refreshWindowInitialized.current = true;
  }, [stats]);

  const latestRunByReport = useMemo(() => {
    const result = new Map<number, ExtractionRun>();
    for (const run of runs) {
      if (!result.has(run.report_id)) result.set(run.report_id, run);
    }
    return result;
  }, [runs]);

  const toggleDataset = (reportId: number) => {
    setSelected((current) =>
      current.includes(reportId)
        ? current.filter((id) => id !== reportId)
        : [...current, reportId],
    );
  };

  const enqueue = async () => {
    if (selected.length === 0) {
      setError('Selecione pelo menos um relatório.');
      return;
    }
    if (datasets.some((item) => selected.includes(item.report_id) && item.extraction_mode === 'date')) {
      if (!startDate || !endDate || startDate > endDate) {
        setError('Informe um intervalo de datas válido.');
        return;
      }
    }

    const containsDateReports = datasets.some(
      (item) => selected.includes(item.report_id) && item.extraction_mode === 'date',
    );
    if (
      containsDateReports &&
      !window.confirm(
        (() => {
          const dateReportCount = datasets.filter(
            (item) => selected.includes(item.report_id) && item.extraction_mode === 'date',
          ).length;
          const dayCount =
            Math.floor(
              (Date.parse(`${endDate}T00:00:00Z`) - Date.parse(`${startDate}T00:00:00Z`)) /
                86_400_000,
            ) + 1;
          const estimatedCalls =
            dayCount * dateReportCount + selected.length - dateReportCount;
          return `Serão enfileirados ${selected.length} relatório(s), com aproximadamente ${formatNumber(estimatedCalls)} chamadas Gobi (${dateReportCount} temporais × ${formatNumber(dayCount)} dias, mais snapshots). Os dias de cada relatório temporal são consultados sequencialmente; execuções diferentes usam até ${stats ? formatNumber(stats.configured_workers) : 'indisponível'} workers em paralelo. Continuar?`;
        })(),
      )
    ) {
      return;
    }

    setSubmitting(true);
    setError('');
    setNotice('');
    try {
      const payload = await createRuns({
        report_ids: selected,
        start_date: startDate,
        end_date: endDate,
      });
      if (payload.runs.length > 0) {
        setNotice('');
        setMonitorRunIds(payload.runs.map((run) => run.run_id));
        setExtractionView('monitor');
      } else {
        setNotice('A solicitação não retornou execuções para acompanhar.');
      }
      await refresh();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Falha ao enfileirar as extrações.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className={`app-layout${sidebarCollapsed ? ' sidebar-collapsed' : ''}`}>
      <aside className="app-sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark">N2</div>
          <div className="sidebar-brand-copy">
            <strong>Nexus 2.0</strong>
            <small>Linea Alimentos · local</small>
          </div>
          <button
            className="sidebar-toggle"
            onClick={() => setSidebarCollapsed((current) => !current)}
            aria-label={sidebarCollapsed ? 'Expandir menu lateral' : 'Recolher menu lateral'}
            title={sidebarCollapsed ? 'Expandir menu lateral' : 'Recolher menu lateral'}
          >
            {sidebarCollapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
          </button>
        </div>
        <nav className="sidebar-nav" aria-label="Navegação principal">
          <button
            className={activeView === 'extraction' ? 'active' : ''}
            onClick={() => setActiveView('extraction')}
            aria-current={activeView === 'extraction' ? 'page' : undefined}
            title="Extrações"
          >
            <Play size={17} />
            <span>Extrações</span>
          </button>
          <button
            className={activeView === 'validation' ? 'active' : ''}
            onClick={() => setActiveView('validation')}
            aria-current={activeView === 'validation' ? 'page' : undefined}
            title="Validação de dados"
          >
            <FileSpreadsheet size={17} />
            <span>Validação de dados</span>
          </button>
          <button
            className={activeView === 'planning' ? 'active' : ''}
            onClick={() => setActiveView('planning')}
            aria-current={activeView === 'planning' ? 'page' : undefined}
            title="Planejamento anual"
          >
            <CalendarDays size={17} />
            <span>Planejamento anual</span>
          </button>
        </nav>
        <div className="sidebar-footer">
          <span className="sidebar-status-dot" aria-hidden="true" />
          <div>
            <strong>AMBIENTE LOCAL</strong>
            <small>Dados deste ambiente</small>
          </div>
        </div>
      </aside>

      <main className="app-main">
        <header className="topbar">
          <div className="topbar-context">
            <h1>
              {activeView === 'planning'
                ? 'Planejamento anual'
                : activeView === 'validation'
                  ? 'Validação de dados'
                  : 'Extrações'}
            </h1>
          </div>
          <div className="topbar-tools">
            <span className="session-indicator">
              <i aria-hidden="true" />
              Ambiente local
            </span>
            {(activeView === 'extraction' || activeView === 'validation') && (
              <button
                className="icon-button"
                onClick={() => void refresh()}
                title="Atualizar"
                aria-label="Atualizar dados"
              >
                <RefreshCw size={17} />
              </button>
            )}
          </div>
        </header>

        {(activeView === 'validation' ||
          (activeView === 'extraction' && extractionView !== 'monitor')) && (
          <section className={`intro${activeView === 'extraction' ? ' extraction-intro' : ''}`}>
            <div>
              {activeView === 'extraction' ? (
                <>
                  <h2>Do Gobi ao Bronze, com rastreabilidade.</h2>
                  <p className="intro-copy">
                    Acompanhe a fila, escolha relatórios e períodos e grave as
                    respostas brutas sem transformar a origem.
                  </p>
                </>
              ) : (
                <>
                  <p className="eyebrow">DESCOBERTA E INGESTÃO</p>
                  <h2>Conhecer os dados antes de modelar.</h2>
                  <p className="intro-copy">
                    Extraia os relatórios para arquivos brutos isolados, descubra os
                    esquemas e meça o volume antes de construir as tabelas analíticas.
                  </p>
                </>
              )}
            </div>
            <div className="local-pill">
              {activeView === 'extraction' ? <Play size={15} /> : <Server size={15} />}
              {activeView === 'extraction' ? 'Disparo manual' : 'Restrito a este computador'}
            </div>
          </section>
        )}

        {activeView === 'extraction' && stats && !stats.gobi_token_configured && (
          <div className="notice warning">
            <AlertTriangle size={18} />
            <div>
              <strong>Token Gobi não configurado.</strong>
              <span>
                Defina GOBI_TOKEN no arquivo nexus2/.env e reinicie os serviços.
              </span>
            </div>
          </div>
        )}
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

        {activeView === 'extraction' && extractionView !== 'monitor' && (
          <nav className="extraction-view-nav" aria-label="Visões das extrações">
            <button
              type="button"
              aria-current={extractionView === 'overview' ? 'page' : undefined}
              onClick={() => setExtractionView('overview')}
            >
              Visão geral
            </button>
            <button
              type="button"
              aria-current={extractionView === 'padronizacao' ? 'page' : undefined}
              onClick={() => setExtractionView('padronizacao')}
            >
              Padronização
            </button>
            <button
              type="button"
              aria-current={extractionView === 'reports' ? 'page' : undefined}
              onClick={() => setExtractionView('reports')}
            >
              Relatórios Gobi
            </button>
            {monitorRunIds.length > 0 && (
              <button
                type="button"
                aria-label="Abrir acompanhamento"
                onClick={() => setExtractionView('monitor')}
              >
                Acompanhamento
              </button>
            )}
          </nav>
        )}

        {activeView === 'validation' && (
          <section className="metrics-grid">
            <MetricCard
              icon={<Database size={19} />}
              label="Banco PostgreSQL"
              value={formatBytes(stats?.database_bytes)}
              detail="Metadados e execuções"
            />
            <MetricCard
              icon={<HardDrive size={19} />}
              label="Arquivos brutos"
              value={formatBytes(stats?.raw_storage_bytes)}
              detail="JSONL compactado em disco"
            />
            <MetricCard
              icon={<TableProperties size={19} />}
              label="Linhas extraídas"
              value={formatNumber(stats?.stored_rows ?? 0)}
              detail={`${stats?.completed_runs ?? 0} execução(ões) concluída(s)`}
            />
            <MetricCard
              icon={<Activity size={19} />}
              label="Na fila"
              value={formatNumber(stats?.queued_runs ?? 0)}
              detail="Aguardando worker"
            />
            <MetricCard
              icon={<Clock3 size={19} />}
              label="Executando"
              value={formatNumber(stats?.running_runs ?? 0)}
              detail={`de ${formatNumber(stats?.configured_workers ?? 0)} workers configurados`}
            />
          </section>
        )}

        {activeView === 'planning' ? (
          <AnnualPlanningPanel />
        ) : activeView === 'validation' ? (
          <ValidationPanel datasets={datasets} />
        ) : extractionView === 'overview' ? (
          <ExtractionOverviewPanel stats={stats} loading={loading} />
        ) : extractionView === 'padronizacao' ? (
          <PadronizacaoImportPanel />
        ) : extractionView === 'monitor' ? (
          <ExtractionMonitorPanel
            runIds={monitorRunIds}
            runs={runs}
            onBack={() => setExtractionView('reports')}
            onRefresh={() => void refresh()}
          />
        ) : (
          <ExtractionPanel
            datasets={datasets}
            latestRunByReport={latestRunByReport}
            selected={selected}
            startDate={startDate}
            endDate={endDate}
            maxDate={refreshWindowEnd}
            loading={loading}
            submitting={submitting}
            tokenConfigured={stats?.gobi_token_configured ?? null}
            refreshWindowStart={refreshWindowStart}
            refreshWindowEnd={refreshWindowEnd}
            expanded={expanded}
            onStartDateChange={setStartDate}
            onEndDateChange={setEndDate}
            onToggleDataset={toggleDataset}
            onToggleAll={() =>
              setSelected(
                selected.length === datasets.length
                  ? []
                  : datasets.map((dataset) => dataset.report_id),
              )
            }
            onEnqueue={() => void enqueue()}
            onSelectRefreshWindow={() => {
              setStartDate(refreshWindowStart);
              setEndDate(refreshWindowEnd);
            }}
            onSelectFullHistory={() => {
              setStartDate('2021-01-01');
              setEndDate(refreshWindowEnd);
            }}
            onToggleExpanded={(reportId) =>
              setExpanded(expanded === reportId ? null : reportId)
            }
          />
        )}

        <footer className="page-footer">
          <span>Nexus 2.0 · Local Data Workbench</span>
          <span>Dados brutos no disco local · PostgreSQL separado do legado</span>
        </footer>
      </main>
    </div>
  );
}

function MetricCard({
  icon,
  label,
  value,
  detail,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  detail: string;
}) {
  return (
    <article className="metric-card">
      <div className="metric-icon">{icon}</div>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </article>
  );
}
