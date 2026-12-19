import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  FileUp,
  LoaderCircle,
  RefreshCw,
  Upload,
} from 'lucide-react';
import {
  getPadronizacaoImports,
  uploadPadronizacaoWorkbook,
} from '../../shared/api/client';
import { formatBytes, formatNumber } from '../../shared/formatters';
import type { PadronizacaoImport } from '../../types';

const MAX_FILE_BYTES = 25 * 1024 * 1024;
const dateFormatter = new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'short',
  timeStyle: 'short',
});

export function PadronizacaoImportPanel() {
  const [imports, setImports] = useState<PadronizacaoImport[]>([]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [historyError, setHistoryError] = useState('');
  const [uploadError, setUploadError] = useState('');
  const [notice, setNotice] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);

  const refreshImports = useCallback(async () => {
    setLoading(true);
    setHistoryError('');
    try {
      setImports(await getPadronizacaoImports());
    } catch (error) {
      setHistoryError(
        error instanceof Error
          ? error.message
          : 'Não foi possível carregar as importações.',
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshImports();
  }, [refreshImports]);

  const selectFile = (file: File | undefined) => {
    setUploadError('');
    setNotice('');
    if (!file) {
      setSelectedFile(null);
      return;
    }
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      setSelectedFile(null);
      setUploadError('Selecione uma planilha no formato .xlsx.');
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setSelectedFile(null);
      setUploadError('O arquivo excede o limite de 25 MB.');
      return;
    }
    setSelectedFile(file);
  };

  const importFile = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedFile || uploading) return;

    setUploading(true);
    setUploadError('');
    setNotice('');
    try {
      const imported = await uploadPadronizacaoWorkbook(selectedFile);
      setNotice(
        `${imported.source_filename} foi guardado no Bronze com ${formatNumber(imported.row_count)} linhas.`,
      );
      setSelectedFile(null);
      if (fileInput.current) fileInput.current.value = '';
      await refreshImports();
    } catch (error) {
      setUploadError(
        error instanceof Error
          ? error.message
          : 'Não foi possível guardar a planilha no Bronze.',
      );
    } finally {
      setUploading(false);
    }
  };

  return (
    <section className="panel padronizacao-import-panel" aria-labelledby="padronizacao-import-title">
      <div className="padronizacao-import-heading">
        <div>
          <h3 id="padronizacao-import-title">Importar Padronização para o Bronze</h3>
          <p>
            O arquivo original e as células da aba “Plano de paletização” ficam
            preservados como recebidos. Esta etapa não cruza produtos nem converte
            quantidades.
          </p>
        </div>
        <form className="padronizacao-import-form" onSubmit={importFile}>
          <label className="padronizacao-file-button">
            <FileUp size={16} />
            <span>Selecionar .xlsx</span>
            <input
              ref={fileInput}
              type="file"
              accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              onChange={(event) => selectFile(event.currentTarget.files?.[0])}
              disabled={uploading}
            />
          </label>
          <button
            className="primary-button"
            type="submit"
            disabled={!selectedFile || uploading}
          >
            {uploading ? (
              <LoaderCircle size={16} className="spin" />
            ) : (
              <Upload size={16} />
            )}
            Guardar no Bronze
          </button>
        </form>
      </div>

      <div className="padronizacao-import-feedback" aria-live="polite">
        {selectedFile && (
          <span>
            Arquivo selecionado: <strong>{selectedFile.name}</strong> ·{' '}
            {formatBytes(selectedFile.size)}
          </span>
        )}
        {!selectedFile && !uploadError && !notice && (
          <span>Arquivo .xlsx de até 25 MB.</span>
        )}
        {uploadError && (
          <span className="padronizacao-import-error" role="alert">
            <AlertCircle size={15} />
            {uploadError}
          </span>
        )}
        {notice && <span className="padronizacao-import-success">{notice}</span>}
      </div>

      <div className="padronizacao-import-history">
        <div className="padronizacao-import-history-heading">
          <strong>Importações recentes</strong>
          <button
            className="icon-button"
            type="button"
            onClick={() => void refreshImports()}
            disabled={loading}
            aria-label="Atualizar importações"
            title="Atualizar importações"
          >
            {loading ? (
              <LoaderCircle size={15} className="spin" />
            ) : (
              <RefreshCw size={15} />
            )}
          </button>
        </div>
        {historyError ? (
          <p className="padronizacao-import-history-error" role="alert">
            {historyError}
          </p>
        ) : loading && imports.length === 0 ? (
          <p className="padronizacao-import-empty">
            <LoaderCircle size={15} className="spin" />
            Carregando histórico…
          </p>
        ) : imports.length === 0 ? (
          <p className="padronizacao-import-empty">
            Nenhuma planilha foi importada para o Bronze neste ambiente.
          </p>
        ) : (
          <ul className="padronizacao-import-list">
            {imports.map((item) => (
              <li key={item.import_id}>
                <div className="padronizacao-import-file">
                  <strong title={item.source_filename}>{item.source_filename}</strong>
                  <small>
                    {dateFormatter.format(new Date(item.imported_at))} ·{' '}
                    {formatNumber(item.row_count)} linhas · {formatBytes(item.source_bytes)}
                  </small>
                </div>
                <details className="padronizacao-import-hash">
                  <summary>SHA-256</summary>
                  <code>{item.source_sha256}</code>
                </details>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
