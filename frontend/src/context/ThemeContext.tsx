import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';

type Theme = 'light' | 'dark' | 'system';
const ThemeContext = createContext<{ theme: Theme; setTheme: (theme: Theme) => void } | null>(null);

function readTheme(): Theme {
    try {
        const value = localStorage.getItem('prices-analyzer-theme');
        if (value === 'light' || value === 'dark') {
            return value;
        }
    } catch {
        /* System preference still works when storage is unavailable. */
    }
    return 'system';
}

export function ThemeProvider({ children }: { children: ReactNode }) {
    const [theme, setTheme] = useState<Theme>(readTheme);

    useEffect(() => {
        const media = matchMedia('(prefers-color-scheme: dark)');
        function applyTheme() {
            const dark = theme === 'dark' || (theme === 'system' && media.matches);
            document.documentElement.dataset.theme = dark ? 'dark' : 'light';
        }
        applyTheme();
        try {
            localStorage.setItem('prices-analyzer-theme', theme);
        } catch {
            /* Theme remains usable for the current session. */
        }
        media.addEventListener('change', applyTheme);
        return () => media.removeEventListener('change', applyTheme);
    }, [theme]);

    return <ThemeContext.Provider value={{ theme, setTheme }}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
    const value = useContext(ThemeContext);
    if (!value) {
        throw new Error('ThemeProvider is required');
    }
    return value;
}
