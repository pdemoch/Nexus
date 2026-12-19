import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock3,
  LoaderCircle,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import { formatNumber } from '../../shared/formatters';
import type { ExtractionRun } from '../../types';

type ExtractionMonitorPanelProps = {
  runIds: string[];
  runs: ExtractionRun[];
  onBack: () => void;
  onRefresh: () => void;
};

function runStatus(status: ExtractionRun['status']) {
  return {
    queued: { label: 'Na fila', icon: Clock3 },
    running: { label: 'Executando', icon: LoaderCircle },
    completed: { label: 'Concluída', icon: CheckCircle2 },
    failed: { label: 'Falhou', icon: XCircle },
  }[status];
}

export function ExtractionMonitorPanel({
  runIds,
  runs,
  onBack,
  onRefresh,
}: ExtractionMonitorPanelProps) {
  const monitoredRuns = runIds
    .map((runId) => runs.find((run) => run.run_id === runId))
    .filter((run): run is ExtractionRun => run !== undefined);
  const queuedCount = monitoredRuns.filter((run) => run.status === 'queued').length;
  const runningCount = monitoredRuns.filter((run) => run.status === 'running').length;
  const failedCount = monitoredRuns.filter((run) => run.status === 'failed').length;
  const allFinished =
    monitoredRuns.length === runIds.length &&
    monitoredRuns.length > 0 &&
    queuedCount === 0 &&
    runningCount === 0;

  return (
    <section className="extraction-monitor" aria-labelledby="extraction-monitor-title">
      <header className="extraction-monitor-header">
        <div>
          <h2 id="extraction-monitor-title">
            {allFinished
              ? failedCount > 0
                ? 'Processo finalizado com falhas'
                : 'Processo concluído'
              : 'Processo em andamento'}
          </h2>
          <p>
            {runIds.length} relatório(s) neste envio · estado atualizado
            automaticamente a cada 5 segundos.
          </p>
        </div>
        <div className="extraction-monitor-actions">
          <button type="button" className="secondary-button" onClick={onRefresh}>
            <RefreshCw size={15} />
            Atualizar agora
          </button>
          <button type="button" className="secondary-button" onClick={onBack}>
            <ArrowLeft size={15} />
            Voltar aos relatórios
          </button>
        </div>
      </header>

      <section className="monitor-runs-section" aria-labelledby="monitor-runs-title">
        <div className="monitor-section-heading">
          <div>
            <h3 id="monitor-runs-title">Progresso por relatório</h3>
            <p>Conclusão ou falha da execução é a confirmação final do processo.</p>
          </div>
        </div>
        {monitoredRuns.length === 0 ? (
          <div className="monitor-empty" role="status">
            <LoaderCircle size={18} className="spin" />
            Aguardando a atualização das execuções…
          </div>
        ) : (
          <div className="monitor-run-list">
            {monitoredRuns.map((run) => {
              const status = runStatus(run.status);
              const StatusIcon = status.icon;
              const progressValue =
                run.progress_total > 0
                  ? Math.min(run.progress_current, run.progress_total)
                  : 0;
              const period = run.start_date
                ? `${run.start_date} → ${run.end_date ?? '—'}`
                : run.snapshot_date ?? 'Snapshot atual';
              return (
                <article className={`monitor-run monitor-run-${run.status}`} key={run.run_id}>
                  <div className="monitor-run-heading">
                    <div className="monitor-run-identity">
                      <span className="report-id">{run.report_id}</span>
                      <div>
                        <strong>{run.report_name}</strong>
                        <small>{period} · execução {run.run_id}</small>
                      </div>
                    </div>
                    <span className={`monitor-run-status monitor-run-status-${run.status}`}>
                      <StatusIcon
                        size={14}
                        className={run.status === 'running' ? 'spin' : ''}
                      />
                      {status.label}
                    </span>
                  </div>
                  {run.status === 'queued' || run.status === 'running' ? (
                    <div className="monitor-run-progress">
                      <progress
                        max={Math.max(run.progress_total, 1)}
                        value={progressValue}
                        aria-label={`Progresso de ${run.report_name}`}
                      />
                      <span>
                        {run.status === 'queued'
                          ? 'Aguardando worker'
                          : `${formatNumber(run.progress_current)} de ${formatNumber(run.progress_total)} etapas`}
                      </span>
                    </div>
                  ) : (
                    <div className="monitor-run-result">
                      {run.status === 'completed'
                        ? `${formatNumber(run.row_count)} linhas gravadas em Bronze`
                        : run.error_message || 'A execução falhou sem uma mensagem detalhada.'}
                    </div>
                  )}
                  {run.status === 'failed' && run.error_message && (
                    <p className="monitor-run-error" role="alert">
                      <AlertTriangle size={14} />
                      {run.error_message}
                    </p>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>
    </section>
  );
}
