import { useEffect } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
    Activity,
    BarChart3,
    Database,
    History,
    LayoutDashboard,
    Monitor,
    Moon,
    Package,
    Radar,
    Search,
    Settings,
    Sun,
} from 'lucide-react';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import { useTheme } from '../../context/ThemeContext';
import './Layout.css';

const navigation = [
    { path: '/', label: 'Обзор', icon: LayoutDashboard },
    { path: '/sources', label: 'Источники', icon: Database },
    { path: '/products', label: 'Товары', icon: Package },
    { path: '/search', label: 'Поиск', icon: Search },
    { path: '/monitoring', label: 'Мониторинг', icon: Radar },
    { path: '/analytics', label: 'Аналитика', icon: BarChart3 },
    { path: '/history', label: 'История запусков', icon: History },
];

export function Layout() {
    const { theme, setTheme } = useTheme();
    const location = useLocation();
    const system = useData(api.health);
    const current = navigation.find((item) =>
        item.path === '/' ? location.pathname === '/' : location.pathname.startsWith(item.path),
    );
    const title = current?.label || (location.pathname === '/settings' ? 'Настройки' : 'Страница не найдена');

    useEffect(() => {
        document.title = `${title} · PricesAnalyzer`;
        document.querySelector<HTMLElement>('#main-content')?.focus();
    }, [location.pathname, title]);

    return (
        <div className="app-layout">
            <a className="skip-link" href="#main-content">
                Перейти к содержимому
            </a>
            <aside className="sidebar">
                <NavLink className="brand" to="/" aria-label="PricesAnalyzer — обзор">
                    <span className="brand-mark">
                        <Activity size={21} />
                    </span>
                    <span>PricesAnalyzer</span>
                </NavLink>
                <div className="nav-caption">РАБОЧЕЕ ПРОСТРАНСТВО</div>
                <nav aria-label="Основная навигация">
                    {navigation.map(({ path, label, icon: Icon }) => (
                        <NavLink key={path} to={path} end={path === '/'} title={label}>
                            <Icon size={18} />
                            <span>{label}</span>
                        </NavLink>
                    ))}
                </nav>
                <div className="sidebar-bottom">
                    <nav aria-label="Настройки">
                        <NavLink to="/settings" title="Настройки">
                            <Settings size={18} />
                            <span>Настройки</span>
                        </NavLink>
                    </nav>
                    <div className="theme-switch" role="group" aria-label="Цветовая тема">
                        {(
                            [
                                ['light', 'Светлая', Sun],
                                ['dark', 'Тёмная', Moon],
                                ['system', 'Системная', Monitor],
                            ] as const
                        ).map(([value, label, Icon]) => (
                            <button
                                key={value}
                                title={label}
                                aria-label={label}
                                aria-pressed={theme === value}
                                onClick={() => setTheme(value)}
                            >
                                <Icon size={16} />
                            </button>
                        ))}
                    </div>
                    <div className="version">
                        PricesAnalyzer <span>v0.1.0</span>
                    </div>
                </div>
            </aside>
            <div className="workspace">
                <header className="topbar">
                    <span>Рабочее пространство</span>
                    <span>/</span>
                    <strong>{title}</strong>
                </header>
                <main id="main-content" tabIndex={-1}>
                    <div className="content">
                        {system.data?.demo && (
                            <div className="mode-banner">
                                <span className="mode-label">Демо</span>
                                Отдельная база для демонстрации. Учебная история и реальные сборы различаются
                                по источнику.
                            </div>
                        )}
                        <Outlet />
                    </div>
                </main>
            </div>
        </div>
    );
}
