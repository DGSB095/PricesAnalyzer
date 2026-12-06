import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ExternalLink, Pencil, Play, Trash2 } from 'lucide-react';
import { api, isDemo } from '../../api';
import { useData } from '../../hooks/useData';
import {
    AddSourceButton,
    EmptyState,
    ErrorMessage,
    Loading,
    PageHeader,
    Status,
} from '../../components/ui/Common';
import { dateTime, safeUrl } from '../../utils/format';

export function Sources() {
    const state = useData(api.getSources, isDemo ? 0 : 10000);
    const [busy, setBusy] = useState<string | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [message, setMessage] = useState<string | null>(null);

    async function performAction(id: string, action: 'run' | 'delete') {
        if (busy) {
            return;
        }
        if (
            action === 'delete' &&
            !window.confirm('Удалить источник и его товарные предложения? История запусков сохранится.')
        ) {
            return;
        }
        setBusy(id);
        setError(null);
        setMessage(null);
        try {
            if (action === 'run') {
                const run = await api.startRun(id);
                setMessage(isDemo ? run.message : 'Запуск принят. Статус обновится автоматически.');
            } else {
                await api.deleteSource(id);
                setMessage('Источник удалён.');
            }
            state.reload();
        } catch (reason) {
            setError(reason instanceof Error ? reason.message : 'Не удалось выполнить действие.');
        } finally {
            setBusy(null);
        }
    }

    return (
        <>
            <PageHeader title="Источники" description="Управляйте каталогами и сбором товарных предложений.">
                <AddSourceButton />
            </PageHeader>
            {error && <ErrorMessage message={error} />}
            {message && (
                <div className="notice" role="status">
                    {message}
                </div>
            )}
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {state.isLoading && !state.data && <Loading />}
            {state.data && (
                <section className="panel" aria-label="Подключённые источники">
                    <div className="panel-heading">
                        <h2>Подключённые источники</h2>
                        <span className="muted small">{state.data.length} всего</span>
                    </div>
                    {!state.data.length ? (
                        <EmptyState title="Добавьте первый источник">
                            <p>Укажите адрес каталога, из которого нужно собирать товары.</p>
                            <AddSourceButton />
                        </EmptyState>
                    ) : (
                        <div className="table-scroll">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Название / URL</th>
                                        <th>Статус</th>
                                        <th className="numeric">Товары</th>
                                        <th>Обновлено</th>
                                        <th>Действия</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {state.data.map((source) => (
                                        <tr key={source.id}>
                                            <td>
                                                <Link to={`/sources/${encodeURIComponent(source.id)}`}>
                                                    {source.name}
                                                </Link>
                                                <div className="small muted">{source.url}</div>
                                            </td>
                                            <td>
                                                <Status value={source.status} />
                                            </td>
                                            <td className="numeric">{source.productCount}</td>
                                            <td className="muted">{dateTime(source.updatedAt)}</td>
                                            <td>
                                                <div className="actions">
                                                    <button
                                                        onClick={() => performAction(source.id, 'run')}
                                                        disabled={
                                                            busy !== null ||
                                                            ['running', 'disabled'].includes(source.status)
                                                        }
                                                        aria-label={`Запустить: ${source.name}`}
                                                    >
                                                        <Play size={14} />
                                                        {busy === source.id ? 'Подождите…' : 'Запустить'}
                                                    </button>
                                                    <Link
                                                        className="button"
                                                        to={`/sources/${encodeURIComponent(source.id)}/edit`}
                                                        aria-label={`Редактировать: ${source.name}`}
                                                        title="Редактировать"
                                                    >
                                                        <Pencil size={14} />
                                                    </Link>
                                                    <button
                                                        className="danger"
                                                        disabled={
                                                            busy !== null || source.status === 'running'
                                                        }
                                                        onClick={() => performAction(source.id, 'delete')}
                                                        aria-label={`Удалить: ${source.name}`}
                                                        title="Удалить"
                                                    >
                                                        <Trash2 size={14} />
                                                    </button>
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </section>
            )}
        </>
    );
}

export function SourceInformation({ id }: { id: string }) {
    const state = useData(api.getSources);
    if (state.isLoading) {
        return <Loading />;
    }
    if (state.error) {
        return <ErrorMessage message={state.error} retry={state.reload} />;
    }
    const source = state.data?.find((item) => item.id === id);
    if (!source) {
        return (
            <EmptyState title="Источник не найден">
                <Link to="/sources">К источникам</Link>
            </EmptyState>
        );
    }
    return (
        <>
            <PageHeader title={source.name} description="Информация об источнике товарных предложений.">
                <Link className="button" to={`/sources/${encodeURIComponent(id)}/edit`}>
                    <Pencil size={16} />
                    Редактировать
                </Link>
            </PageHeader>
            <section className="panel panel-body detail-panel">
                <dl className="details-grid">
                    <div>
                        <dt>Адрес каталога</dt>
                        <dd>
                            <a href={safeUrl(source.url)} target="_blank" rel="noreferrer">
                                {source.url} <ExternalLink size={13} />
                            </a>
                        </dd>
                    </div>
                    <div>
                        <dt>Статус</dt>
                        <dd>
                            <Status value={source.status} />
                        </dd>
                    </div>
                    <div>
                        <dt>Найдено товаров</dt>
                        <dd>{source.productCount}</dd>
                    </div>
                    <div>
                        <dt>Обновлено</dt>
                        <dd>{dateTime(source.updatedAt)}</dd>
                    </div>
                </dl>
                <Link className="button" to={`/products?source=${encodeURIComponent(id)}`}>
                    Товары источника
                </Link>
            </section>
            <Link to="/sources">Все источники</Link>
        </>
    );
}
