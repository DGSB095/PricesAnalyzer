import { useEffect, useRef, useState } from 'react';

export function useData<T>(loader: () => Promise<T>, refreshInterval = 0) {
    const [data, setData] = useState<T | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [isLoading, setLoading] = useState(true);
    const [revision, setRevision] = useState(0);
    const loaderRef = useRef(loader);
    loaderRef.current = loader;

    useEffect(() => {
        let active = true;
        setLoading(true);
        setError(null);
        loaderRef
            .current()
            .then((result) => {
                if (active) {
                    setData(result);
                }
            })
            .catch((reason: unknown) => {
                if (active) {
                    setError(reason instanceof Error ? reason.message : 'Не удалось загрузить данные.');
                }
            })
            .finally(() => {
                if (active) {
                    setLoading(false);
                }
            });
        return () => {
            active = false;
        };
    }, [revision]);

    useEffect(() => {
        if (!refreshInterval) {
            return;
        }
        const timer = window.setInterval(() => setRevision((value) => value + 1), refreshInterval);
        return () => window.clearInterval(timer);
    }, [refreshInterval]);

    return { data, error, isLoading, reload: () => setRevision((value) => value + 1) };
}
