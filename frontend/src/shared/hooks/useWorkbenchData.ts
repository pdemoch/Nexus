import { useCallback, useEffect, useRef, useState } from 'react';
import { getDatasets, getRuns, getStats } from '../api/client';
import type { Dataset, ExtractionRun, Stats } from '../../types';

const REFRESH_INTERVAL_MS = 5000;

export function useWorkbenchData() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [runs, setRuns] = useState<ExtractionRun[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const refreshInFlight = useRef(false);
  const mounted = useRef(false);

  const refresh = useCallback(async () => {
    if (refreshInFlight.current) return;
    refreshInFlight.current = true;

    try {
      const [datasetData, runData, statsData] = await Promise.all([
        getDatasets(),
        getRuns(),
        getStats(),
      ]);
      if (!mounted.current) return;
      setDatasets(datasetData);
      setRuns(runData);
      setStats(statsData);
      setError('');
    } catch (requestError) {
      if (!mounted.current) return;
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Falha ao carregar os dados locais.',
      );
    } finally {
      refreshInFlight.current = false;
      if (mounted.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    mounted.current = true;

    const poll = async () => {
      await refresh();
      if (!cancelled) {
        timer = window.setTimeout(() => void poll(), REFRESH_INTERVAL_MS);
      }
    };

    void poll();
    return () => {
      cancelled = true;
      mounted.current = false;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [refresh]);

  return {
    datasets,
    runs,
    stats,
    loading,
    error,
    setError,
    refresh,
  };
}
