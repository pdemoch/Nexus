import {
  Activity,
  Database,
  HardDrive,
  Server,
  TableProperties,
} from 'lucide-react';
import { formatBytes, formatNumber } from '../../shared/formatters';
import type { Stats } from '../../types';

type ExtractionOverviewPanelProps = {
  stats: Stats | null;
  loading: boolean;
};

export function ExtractionOverviewPanel({
  stats,
  loading,
}: ExtractionOverviewPanelProps) {
  const updatedAt = stats?.measured_at
    ? new Date(stats.measured_at).toLocaleTimeString('pt-BR')
    : null;

  return (
    <section className="extraction-overview" aria-labelledby="extraction-overview-title">
      <header className="extraction-overview-heading">
        <div>
          <h2 id="extraction-overview-title">Status atual</h2>
          <p>Armazenamento Bronze, volume persistido e capacidade de execução.</p>
        </div>
        <span>
          {updatedAt
            ? `Atualizado às ${updatedAt}`
            : loading
              ? 'Carregando indicadores…'
              : 'Indicadores indisponíveis'}
        </span>
      </header>

      <div className="extraction-resource-grid">
        <article className="extraction-resource">
          <div className="extraction-resource-label">
            <TableProperties size={17} />
            <span>Linhas Bronze</span>
          </div>
          <strong>{stats ? formatNumber(stats.stored_rows) : '—'}</strong>
          <small>Total de linhas persistidas</small>
        </article>

        <article className="extraction-resource">
          <div className="extraction-resource-label">
            <HardDrive size={17} />
            <span>Arquivos Bronze</span>
          </div>
          <strong>{formatBytes(stats?.raw_storage_bytes)}</strong>
          <small>Artefatos brutos compactados</small>
        </article>

        <article className="extraction-resource">
          <div className="extraction-resource-label">
            <Database size={17} />
            <span>PostgreSQL</span>
          </div>
          <strong>{formatBytes(stats?.database_bytes)}</strong>
          <small>Tamanho atual do banco</small>
        </article>

        <article className="extraction-resource">
          <div className="extraction-resource-label">
            <HardDrive size={17} />
            <span>Espaço livre em disco</span>
          </div>
          <strong>{formatBytes(stats?.disk_free_bytes)}</strong>
          <small>Volume que contém os dados Bronze</small>
        </article>

        <article className="extraction-resource">
          <div className="extraction-resource-label">
            <Activity size={17} />
            <span>Execuções ativas</span>
          </div>
          <strong>{stats ? formatNumber(stats.active_runs) : '—'}</strong>
          <small>
            {stats
              ? `${formatNumber(stats.queued_runs)} na fila · ${formatNumber(stats.running_runs)} executando`
              : 'Fila e execução informadas pelo serviço'}
          </small>
        </article>

        <article className="extraction-resource">
          <div className="extraction-resource-label">
            <Server size={17} />
            <span>Workers configurados</span>
          </div>
          <strong>{stats ? formatNumber(stats.configured_workers) : '—'}</strong>
          <small>
            {stats
              ? `${formatNumber(stats.running_runs)} execução(ões) em andamento; saúde dos workers não medida`
              : 'Configuração do serviço, não disponibilidade ao vivo'}
          </small>
        </article>
      </div>
    </section>
  );
}
