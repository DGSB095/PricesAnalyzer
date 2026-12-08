import { Monitor, Moon, Sun } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { ErrorMessage, Loading, PageHeader } from '../../components/ui/Common';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import './Settings.css';

export function Settings() {
    const { theme, setTheme } = useTheme();
    const state = useData(api.health);
    const health = state.data;
    return (
        <>
            <PageHeader title="Настройки" description="Настройте внешний вид рабочего пространства." />
            <section className="panel settings-panel">
                <div className="panel-heading">
                    <h2>Оформление</h2>
                </div>
                <div className="panel-body">
                    <p className="muted">Системная тема следует настройкам вашего устройства.</p>
                    <fieldset className="theme-options">
                        <legend className="sr-only">Цветовая тема</legend>
                        {(
                            [
                                ['light', 'Светлая', Sun],
                                ['dark', 'Тёмная', Moon],
                                ['system', 'Системная', Monitor],
                            ] as const
                        ).map(([value, label, Icon]) => (
                            <label key={value} className={theme === value ? 'selected' : ''}>
                                <Icon size={24} />
                                <span>{label}</span>
                                <input
                                    type="radio"
                                    name="theme"
                                    value={value}
                                    checked={theme === value}
                                    onChange={() => setTheme(value)}
                                />
                            </label>
                        ))}
                    </fieldset>
                    <p className="small muted settings-note" role="status">
                        Выбранная тема применяется сразу.
                    </p>
                </div>
            </section>
            <section className="panel settings-panel">
                <div className="panel-heading">
                    <h2>Состояние системы</h2>
                    <button onClick={state.reload}>Обновить состояние</button>
                </div>
                <div className="panel-body">
                    {state.isLoading && <Loading />}
                    {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
                    {health && (
                        <dl className="details-grid">
                            {(
                                [
                                    ['Go', health.go],
                                    ['Python', health.python],
                                    ['SQLite', health.sqlite],
                                    ['Chromium установлен', health.chromium],
                                    ['Ollama', health.ollama],
                                    ['Модель установлена', health.qwen],
                                    ['Фоновый обработчик', health.worker],
                                ] as const
                            ).map(([label, ready]) => (
                                <div key={label}>
                                    <dt>{label}</dt>
                                    <dd>{ready ? 'Доступен' : 'Недоступен'}</dd>
                                </div>
                            ))}
                            <div>
                                <dt>Планировщик</dt>
                                <dd>
                                    {health.scheduler
                                        ? 'Работает'
                                        : health.python && !health.schedulerEnabled
                                          ? 'Выключен'
                                          : 'Недоступен'}
                                </dd>
                            </div>
                            <div>
                                <dt>Модель</dt>
                                <dd>{health.model || '—'}</dd>
                            </div>
                        </dl>
                    )}
                    {health?.python && (!health.ollama || !health.qwen) && (
                        <p className="notice">
                            Для нового сбора запустите Ollama и проверьте наличие указанной модели.
                            Сохранённые данные доступны.
                        </p>
                    )}
                </div>
            </section>
        </>
    );
}
