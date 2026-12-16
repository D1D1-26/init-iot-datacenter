import { api } from '@/lib/api';
import { useCallback, useEffect, useRef, useState } from 'react';

/** Mengambil data berulang. Berhenti saat tab tersembunyi, dan data terakhir tetap tampil jika server putus. */
export function usePoll<T>(path: string | null, intervalMs = 2000) {
    const [data, setData] = useState<T | null>(null);
    const [error, setError] = useState<string | null>(null);
    const refreshRef = useRef<() => void>(() => {});

    useEffect(() => {
        if (!path) return;
        let timer: number | undefined;
        let controller: AbortController | null = null;
        let stopped = false;

        const load = async () => {
            window.clearTimeout(timer);
            controller?.abort();
            const mine = (controller = new AbortController());
            try {
                const next = await api<T>(path, { signal: mine.signal });
                if (stopped || mine.signal.aborted) return;
                setData(next);
                setError(null);
            } catch (e) {
                if (stopped || mine.signal.aborted) return;
                setError(e instanceof TypeError ? 'Server tidak terjangkau.' : (e as Error).message);
            }
            if (!document.hidden) timer = window.setTimeout(load, intervalMs);
        };
        const onVisible = () => {
            if (!document.hidden) load();
        };

        refreshRef.current = load;
        load();
        document.addEventListener('visibilitychange', onVisible);
        return () => {
            stopped = true;
            controller?.abort();
            window.clearTimeout(timer);
            document.removeEventListener('visibilitychange', onVisible);
        };
    }, [path, intervalMs]);

    const refresh = useCallback(() => refreshRef.current(), []);
    return { data, error, refresh };
}
