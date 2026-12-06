import { Monitor, Moon, Sun } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { PageHeader } from '../../components/ui/Common';
import './Settings.css';

export function Settings() {
    const { theme, setTheme } = useTheme();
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
        </>
    );
}
