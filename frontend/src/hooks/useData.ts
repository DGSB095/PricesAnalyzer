import { useEffect, useRef, useState } from 'react';

export function useData<T>(loader: () => Promise<T>, refreshInterval = 0, key: unknown = null) {
    const [data, setData] = useState<T | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [isLoading, setLoading] = useState(true);
    const [revision, setRevision] = useState(0);
    const loaderRef = useRef(loader);
    loaderRef.current = loader;

    useEffect(() => {
        let active = true;
        let timer: number | undefined;
        setLoading(true);
        setError(null);
        async function load() {
            try {
                const result = await loaderRef.current();
                if (active) {
                    setData(result);
                    setError(null);
                }
            } catch (reason) {
                if (active)
                    setError(reason instanceof Error ? reason.message : 'Не удалось загрузить данные.');
            } finally {
                if (active) {
                    setLoading(false);
                    if (refreshInterval) timer = window.setTimeout(load, refreshInterval);
                }
            }
        }
        void load();
        return () => {
            active = false;
            window.clearTimeout(timer);
        };
    }, [key, revision, refreshInterval]);

    return { data, error, isLoading, reload: () => setRevision((value) => value + 1) };
}
