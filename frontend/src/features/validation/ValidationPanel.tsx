import { useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  FileSpreadsheet,
  LoaderCircle,
  Search,
  XCircle,
} from 'lucide-react';
import {
  getDatasetExportUrl,
  getDatasetPartitions,
  getDatasetRows,
  getPadronizacaoImportRows,
  getPadronizacaoImports,
} from '../../shared/api/client';
import { formatNumber } from '../../shared/formatters';
import type {
  Dataset,
  DatasetPartitions,
  PadronizacaoImport,
  PadronizacaoImportRowsPage,
  PadronizacaoRawCell,
  PreviewResponse,
} from '../../types';

export function ValidationPanel({ datasets }: { datasets: Dataset[] }) {
  const initialReportId = datasets.some((dataset) => dataset.report_id === 150)
    ? 150
    : datasets[0]?.report_id ?? 0;
  const [sourceKey, setSourceKey] = useState(`report:${initialReportId}`);
  const [catalog, setCatalog] = useState<DatasetPartitions | null>(null);
  const [padronizacaoImports, setPadronizacaoImports] = useState<PadronizacaoImport[]>([]);
  const [selectedImportId, setSelectedImportId] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [previewKey, setPreviewKey] = useState('');
  const [page, setPage] = useState(0);
  const [loadingCatalog, setLoadingCatalog] = useState(false);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [loadingImports, setLoadingImports] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [padronizacaoError, setPadronizacaoError] = useState('');
  const previewRequestId = useRef(0);
  const previewAbortController = useRef<AbortController | null>(null);
  const pageSize = 50;
  const isPadronizacao = sourceKey === 'padronizacao';
  const reportId = isPadronizacao ? 0 : Number(sourceKey.slice('report:'.length));

  const selectedImport = padronizacaoImports.find(
    (item) => item.import_id === selectedImportId,
  );
  const currentSnapshot = !isPadronizacao && catalog?.retention_policy === 'current';
  const periodReady = isPadronizacao
    ? Boolean(selectedImport)
    : currentSnapshot || Boolean(startDate && endDate && startDate <= endDate);
  const queryKey = isPadronizacao
    ? `padronizacao:${selectedImportId}`
    : `report:${reportId}:${currentSnapshot ? 'current' : `${startDate}:${endDate}`}`;
  const currentPreview = preview && previewKey === queryKey ? preview : null;

  useEffect(() => {
    const controller = new AbortController();
    setLoadingImports(true);
    void getPadronizacaoImports(100, controller.signal)
      .then((payload) => {
        setPadronizacaoImports(payload);
        setSelectedImportId((current) =>
          payload.some((item) => item.import_id === current)
            ? current
            : payload[0]?.import_id ?? '',
        );
        setPadronizacaoError('');
      })
      .catch((requestError: unknown) => {
        if (requestError instanceof DOMException && requestError.name === 'AbortError') return;
        setPadronizacaoError(
          requestError instanceof Error
            ? requestError.message
            : 'Falha ao carregar o histórico da Padronização.',
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingImports(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!reportId) {
      setCatalog(null);
      setStartDate('');
      setEndDate('');
      setLoadingCatalog(false);
      return;
    }
    const controller = new AbortController();
    setLoadingCatalog(true);
    setCatalog(null);
    setPreview(null);
    setError('');
    setNotice('');
    void getDatasetPartitions(reportId, controller.signal)
      .then((payload) => {
        setCatalog(payload);
        const latestDate = payload.newest_date;
        if (latestDate) {
          setStartDate(`${latestDate.slice(0, 7)}-01`);
          setEndDate(latestDate);
        } else {
          setStartDate('');
          setEndDate('');
        }
      })
      .catch((requestError: unknown) => {
        if (requestError instanceof DOMException && requestError.name === 'AbortError') return;
        setError(
          requestError instanceof Error
            ? requestError.message
            : 'Falha ao carregar o catálogo de partições.',
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingCatalog(false);
      });
    return () => controller.abort();
  }, [reportId]);

  useEffect(() => {
    if (!reportId && !isPadronizacao && datasets.length > 0) {
      setSourceKey(
        `report:${
        datasets.some((dataset) => dataset.report_id === 150)
          ? 150
          : datasets[0].report_id
        }`,
      );
    }
  }, [datasets, isPadronizacao, reportId]);

  useEffect(() => {
    previewRequestId.current += 1;
    previewAbortController.current?.abort();
    setPreview(null);
    setPreviewKey('');
    setPage(0);
    setError('');
    setNotice('');
  }, [queryKey]);

  const exportUrl = (() => {
    if (isPadronizacao || !catalog || !periodReady || !currentPreview?.total_rows) return '';
    return getDatasetExportUrl(
      reportId,
      currentSnapshot ? undefined : startDate,
      currentSnapshot ? undefined : endDate,
    );
  })();

  const loadPreview = async (targetPage = 0) => {
    if ((!isPadronizacao && !catalog) || !periodReady) {
      if (isPadronizacao && !selectedImportId) {
        setError('Selecione uma importação da Padronização para consultar.');
      } else {
        setError('Selecione um intervalo válido para consultar os dados.');
      }
      return;
    }
    const requestId = ++previewRequestId.current;
    previewAbortController.current?.abort();
    const controller = new AbortController();
    previewAbortController.current = controller;
    setLoadingPreview(true);
    setError('');
    setNotice('');
    const params = new URLSearchParams({
      offset: String(targetPage * pageSize),
      limit: String(pageSize),
    });
    if (!isPadronizacao && !currentSnapshot) {
      params.set('start_date', startDate);
      params.set('end_date', endDate);
    }
    try {
      const payload = isPadronizacao
        ? normalizePadronizacaoRows(
            await getPadronizacaoImportRows(
              selectedImportId,
              params,
              controller.signal,
            ),
          )
        : await getDatasetRows(reportId, params, controller.signal);
      if (requestId !== previewRequestId.current) return;
      setPreview(payload);
      setPreviewKey(queryKey);
      setPage(targetPage);
    } catch (requestError) {
      if (controller.signal.aborted) return;
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Falha ao consultar os registros locais.',
      );
    } finally {
      if (requestId === previewRequestId.current) setLoadingPreview(false);
    }
  };

  const formatCell = (value: unknown) => {
    if (value == null) return '—';
    if (isPadronizacaoCell(value)) {
      return value.value == null ? '—' : String(value.value);
    }
    if (typeof value === 'object') return JSON.stringify(value);
    return String(value);
  };

  const firstRow = currentPreview && currentPreview.total_rows > 0
    ? currentPreview.offset + 1
    : 0;
  const lastRow = currentPreview
    ? Math.min(currentPreview.offset + currentPreview.rows.length, currentPreview.total_rows)
    : 0;

  return (
    <section className="panel validation-panel">
      <div className="panel-heading">
        <div>
          <h3>Validação de dados</h3>
        </div>
        <FileSpreadsheet size={20} className="heading-icon" />
      </div>

      <div className={`validation-controls${isPadronizacao ? ' padronizacao-source' : ''}`}>
        <label>
          <span>Fonte Bronze</span>
          <select
            value={sourceKey}
            onChange={(event) => {
              setSourceKey(event.target.value);
            }}
            disabled={datasets.length === 0}
          >
            {datasets.map((dataset) => (
              <option key={dataset.report_id} value={`report:${dataset.report_id}`}>
                {dataset.name} · {dataset.report_id}
              </option>
            ))}
            <option value="padronizacao">
              Padronização · {padronizacaoImports.length} importação(ões)
            </option>
          </select>
        </label>

        {isPadronizacao ? (
          <label>
            <span>Versão importada</span>
            <select
              value={selectedImportId}
              onChange={(event) => setSelectedImportId(event.target.value)}
              disabled={loadingImports || padronizacaoImports.length === 0}
            >
              {padronizacaoImports.map((item) => (
                <option key={item.import_id} value={item.import_id}>
                  {item.source_filename} · {item.row_count} linhas · {item.imported_at.slice(0, 10)}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <>
            <label>
              <span>Início da extração</span>
              <input
                type="date"
                value={startDate}
                min={catalog?.oldest_date ?? undefined}
                max={endDate || catalog?.newest_date || undefined}
                onChange={(event) => setStartDate(event.target.value)}
                disabled={!catalog || currentSnapshot}
              />
            </label>
            <label>
              <span>Fim da extração</span>
              <input
                type="date"
                value={endDate}
                min={startDate || catalog?.oldest_date || undefined}
                max={catalog?.newest_date ?? undefined}
                onChange={(event) => setEndDate(event.target.value)}
                disabled={!catalog || currentSnapshot}
              />
            </label>
          </>
        )}

        <button
          className="secondary-button"
          onClick={() => void loadPreview(0)}
          disabled={
            loadingCatalog ||
            (isPadronizacao && loadingImports) ||
            loadingPreview ||
            (isPadronizacao ? !selectedImport : !periodReady)
          }
        >
          {loadingPreview ? <LoaderCircle size={15} className="spin" /> : <Search size={15} />}
          Consultar
        </button>
      </div>

      <div className="validation-summary">
        {isPadronizacao && loadingImports ? (
          <span><LoaderCircle size={14} className="spin" /> Carregando importações...</span>
        ) : isPadronizacao && selectedImport ? (
          <>
            <span><b>{formatNumber(selectedImport.row_count)}</b> linhas brutas</span>
            <span>{selectedImport.source_filename}</span>
            <span>Importada em {selectedImport.imported_at.slice(0, 10)}</span>
          </>
        ) : isPadronizacao ? (
          <span>Nenhuma importação da Padronização disponível.</span>
        ) : loadingCatalog ? (
          <span><LoaderCircle size={14} className="spin" /> Carregando catálogo...</span>
        ) : catalog ? (
          <>
            <span><b>{formatNumber(catalog.total_rows)}</b> linhas armazenadas</span>
            <span>{formatNumber(catalog.partition_count)} partições</span>
            <span>
              {currentSnapshot
                ? 'Snapshot atual'
                : `Dados de extração: ${catalog.oldest_date ?? '—'} a ${catalog.newest_date ?? '—'}`}
            </span>
          </>
        ) : (
          <span>Selecione um relatório para consultar os arquivos.</span>
        )}
      </div>

      {error && <div className="notice error validation-notice"><XCircle size={16} />{error}</div>}
      {isPadronizacao && padronizacaoError && (
        <div className="notice error validation-notice"><XCircle size={16} />{padronizacaoError}</div>
      )}
      {notice && <div className="notice success validation-notice"><CheckCircle2 size={16} />{notice}</div>}

      <div className="validation-results-heading">
        <div>
          <strong>{currentPreview ? `${formatNumber(currentPreview.total_rows)} linhas ${isPadronizacao ? 'na importação' : 'no período'}` : 'Prévia dos registros'}</strong>
          <small>
            {isPadronizacao
              ? 'Células e tipos são exibidos conforme foram importados; nenhuma conversão é aplicada.'
              : 'A data exibida é a partição da extração, não necessariamente a data de negócio do registro.'}
          </small>
        </div>
        {exportUrl && currentPreview && (
          <a
            className={`primary-button export-button ${!currentPreview.total_rows ? 'disabled' : ''}`}
            href={currentPreview.total_rows ? exportUrl : undefined}
            target="_blank"
            rel="noreferrer"
            aria-disabled={!currentPreview.total_rows}
            onClick={(event) => {
              if (!currentPreview.total_rows) event.preventDefault();
              else setNotice('A exportação Excel foi solicitada; o arquivo será baixado pelo navegador.');
            }}
          >
            <FileSpreadsheet size={16} />
            Exportar período para Excel
          </a>
        )}
      </div>

      <div className="validation-table-wrap">
        {loadingPreview ? (
          <div className="empty-state"><LoaderCircle className="spin" /> Lendo partições...</div>
        ) : !currentPreview ? (
          <div className="empty-state">
            {isPadronizacao
              ? 'Selecione uma importação e clique em Consultar.'
              : 'Defina o período da extração e clique em Consultar.'}
          </div>
        ) : currentPreview.rows.length === 0 ? (
          <div className="empty-state">
            {isPadronizacao
              ? 'Nenhuma linha encontrada nesta importação.'
              : 'Nenhuma linha encontrada no período selecionado.'}
          </div>
        ) : (
          <table className="validation-table">
            <thead>
              <tr>
                <th>{isPadronizacao ? 'Linha Excel' : 'Data extração'}</th>
                {currentPreview.columns.map((column) => <th key={column}>{column}</th>)}
              </tr>
            </thead>
            <tbody>
              {currentPreview.rows.map((row, rowIndex) => (
                <tr key={`${row.extraction_date}-${rowIndex}`}>
                  <td>{row.extraction_date}</td>
                  {currentPreview.columns.map((column) => (
                    <td key={column} title={formatCell(row.data[column])}>
                      {formatCell(row.data[column])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {currentPreview && currentPreview.total_rows > 0 && (
        <div className="validation-pagination">
          <span>
            Mostrando {formatNumber(firstRow)}–{formatNumber(lastRow)} de {formatNumber(currentPreview.total_rows)}
          </span>
          <div>
            <button
              className="icon-button"
              onClick={() => void loadPreview(page - 1)}
              disabled={page === 0 || loadingPreview}
              aria-label="Página anterior"
            >
              <ChevronLeft size={17} />
            </button>
            <span>Página {formatNumber(page + 1)} de {formatNumber(Math.ceil(currentPreview.total_rows / pageSize))}</span>
            <button
              className="icon-button"
              onClick={() => void loadPreview(page + 1)}
              disabled={lastRow >= currentPreview.total_rows || loadingPreview}
              aria-label="Próxima página"
            >
              <ChevronRight size={17} />
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

function normalizePadronizacaoRows(page: PadronizacaoImportRowsPage): PreviewResponse {
  const columns = uniqueHeaderLabels(page.headers);
  return {
    report_id: 0,
    report_name: page.source_filename,
    start_date: null,
    end_date: null,
    total_rows: page.total_rows,
    offset: page.offset,
    limit: page.limit,
    columns,
    rows: page.rows.map((row) => ({
      extraction_date: String(row.source_row_number),
      data: Object.fromEntries(
        columns.map((column, index) => [
          column,
          row.raw_cells[index] ?? null,
        ]),
      ),
    })),
  };
}

function uniqueHeaderLabels(headers: PadronizacaoRawCell[]): string[] {
  const seen = new Set<string>();
  return headers.map((header, index) => {
    const baseLabel =
      header.value == null || String(header.value).trim() === ''
        ? `Coluna ${index + 1}`
        : String(header.value).replace(/\s+/g, ' ').trim();
    const label = seen.has(baseLabel) ? `${baseLabel} (${index + 1})` : baseLabel;
    seen.add(label);
    return label;
  });
}

function isPadronizacaoCell(value: unknown): value is PadronizacaoRawCell {
  return (
    typeof value === 'object' &&
    value !== null &&
    'type' in value &&
    'value' in value
  );
}

