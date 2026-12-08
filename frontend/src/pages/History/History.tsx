import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import { EmptyState, ErrorMessage, Loading, PageHeader, Status } from '../../components/ui/Common';
import { dateTime } from '../../utils/format';
import type { Run } from '../../types';
import './History.css';

const active = (run: Run) => ['pending', 'running'].includes(run.status);
const duration = (run: Run) => (run.durationSeconds == null ? '—' : `${Math.round(run.durationSeconds)} с`);
const task = (run: Run) => (run.taskType === 'monitoring' ? 'Мониторинг' : 'Парсинг');
const stages: Record<string, string> = {
    open: 'Загрузка страницы',
    screenshot: 'Создание скриншота',
    recognition: 'Распознавание товаров',
    detail_open: 'Загрузка подробной страницы',
    normalization: 'Проверка полей',
    save: 'Сохранение',
};

function RunDetails({ id }: { id: string }) {
    const navigate = useNavigate();
    const [poll, setPoll] = useState(2000);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const state = useData(
        async () => {
            const run = await api.getRun(id);
            if (!active(run)) setPoll(0);
            return run;
        },
        poll,
        id,
    );
    const run = state.data;
    async function repeat(sourceId: string) {
        setBusy(true);
        setError('');
        try {
            const next = await api.startRun(sourceId);
            navigate(`/history/${next.id}`);
        } catch (reason) {
            setError(reason instanceof Error ? reason.message : 'Повторный запуск не принят.');
        } finally {
            setBusy(false);
        }
    }
    return (
        <>
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {state.isLoading && !run && <Loading />}
            {run && (
                <section className="panel panel-body detail-panel">
                    <h2>{run.sourceName}</h2>
                    <dl className="details-grid run-details">
                        <div>
                            <dt>Тип задачи</dt>
                            <dd>{task(run)}</dd>
                        </div>
                        <div>
                            <dt>Статус</dt>
                            <dd>
                                <Status value={run.status} />
                            </dd>
                        </div>
                        <div>
                            <dt>Начало</dt>
                            <dd>{dateTime(run.startedAt)}</dd>
                        </div>
                        <div>
                            <dt>Завершение</dt>
                            <dd>{run.finishedAt ? dateTime(run.finishedAt) : '—'}</dd>
                        </div>
                        <div>
                            <dt>Длительность</dt>
                            <dd>{duration(run)}</dd>
                        </div>
                        <div>
                            <dt>Обработано страниц</dt>
                            <dd>{run.pagesProcessed ?? 0}</dd>
                        </div>
                        <div>
                            <dt>Найдено и сохранено</dt>
                            <dd>{run.productCount}</dd>
                        </div>
                        <div>
                            <dt>Создано / обновлено</dt>
                            <dd>
                                {run.productsCreated ?? 0} / {run.productsUpdated ?? 0}
                            </dd>
                        </div>
                        <div>
                            <dt>Ошибки</dt>
                            <dd>{run.errorCount}</dd>
                        </div>
                    </dl>
                    {active(run) && (
                        <div role="status">
                            <progress aria-label="Выполнение задачи" />{' '}
                            <span>{stages[run.stage ?? ''] ?? 'Ожидание обработки'}</span>
                        </div>
                    )}
                    {run.message && <p role="status">{run.message}</p>}
                    {run.details && (
                        <details>
                            <summary>Ошибки по страницам</summary>
                            <p>{run.details}</p>
                        </details>
                    )}
                    {error && <ErrorMessage message={error} />}
                    <div className="actions">
                        <Link to="/history">Вся история запусков</Link>
                        <Link to={`/products?source=${run.sourceId}`}>Товары источника</Link>
                        {!active(run) && run.taskType !== 'monitoring' && (
                            <button disabled={busy} onClick={() => void repeat(run.sourceId)}>
                                Запустить повторно
                            </button>
                        )}
                    </div>
                </section>
            )}
        </>
    );
}

function RunList() {
    const state = useData(() => api.getRuns(), 5000);
    return (
        <>
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {state.isLoading && !state.data && <Loading />}
            {state.data && (
                <section className="panel">
                    {state.data.length === 0 ? (
                        <EmptyState title="Запусков пока нет">
                            <Link to="/sources">К источникам</Link>
                        </EmptyState>
                    ) : (
                        <div className="table-scroll">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Источник</th>
                                        <th>Тип</th>
                                        <th>Начало</th>
                                        <th>Статус</th>
                                        <th>Длительность</th>
                                        <th>Страницы</th>
                                        <th>Предложения</th>
                                        <th>Ошибки</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {state.data.map((run) => (
                                        <tr key={run.id}>
                                            <td>
                                                <Link to={`/history/${run.id}`}>{run.sourceName}</Link>
                                            </td>
                                            <td>{task(run)}</td>
                                            <td>{dateTime(run.startedAt)}</td>
                                            <td>
                                                <Status value={run.status} />
                                            </td>
                                            <td>{duration(run)}</td>
                                            <td>{run.pagesProcessed}</td>
                                            <td>{run.productCount}</td>
                                            <td>{run.errorCount}</td>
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

export function History() {
    const { id } = useParams();
    return (
        <>
            <PageHeader title="История запусков" description="Результаты сбора и фоновых проверок." />
            {id ? <RunDetails key={id} id={id} /> : <RunList />}
        </>
    );
}
