import { Link, useParams } from 'react-router-dom';
import { api, isDemo } from '../../api';
import { useData } from '../../hooks/useData';
import { EmptyState, ErrorMessage, Loading, PageHeader, Status } from '../../components/ui/Common';
import { dateTime } from '../../utils/format';
import './History.css';

export function History() {
    const { id } = useParams();
    const state = useData(api.getRuns, isDemo ? 0 : 10000);
    const runs = [...(state.data || [])].sort((left, right) => right.startedAt.localeCompare(left.startedAt));
    const selected = id ? runs.find((run) => run.id === id) : undefined;

    return (
        <>
            <PageHeader
                title="История запусков"
                description="Результаты сбора данных и состояние обработки источников."
            />
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {state.isLoading && !state.data && <Loading />}
            {id && state.data && !selected && (
                <EmptyState title="Запуск не найден">
                    <Link to="/history">Вся история</Link>
                </EmptyState>
            )}
            {selected && (
                <section className="panel panel-body detail-panel">
                    <h2>{selected.sourceName}</h2>
                    <dl className="details-grid run-details">
                        <div>
                            <dt>Дата запуска</dt>
                            <dd>{dateTime(selected.startedAt)}</dd>
                        </div>
                        <div>
                            <dt>Статус</dt>
                            <dd>
                                <Status value={selected.status} />
                            </dd>
                        </div>
                        <div>
                            <dt>Найдено товаров</dt>
                            <dd>{selected.productCount}</dd>
                        </div>
                        <div>
                            <dt>Количество ошибок</dt>
                            <dd>{selected.errorCount}</dd>
                        </div>
                        <div>
                            <dt>Продолжительность</dt>
                            <dd>
                                {selected.durationSeconds === null ? '—' : `${selected.durationSeconds} с`}
                            </dd>
                        </div>
                    </dl>
                    {selected.message && <p>{selected.message}</p>}
                    {selected.details && (
                        <details>
                            <summary>Технические подробности</summary>
                            <pre>{selected.details}</pre>
                        </details>
                    )}
                    <Link to="/history">Вся история запусков</Link>
                </section>
            )}
            {!id && state.data && (
                <section className="panel">
                    {!runs.length ? (
                        <EmptyState title="Запусков пока нет">
                            <p>Запустите сбор на странице источников.</p>
                            <Link to="/sources">К источникам</Link>
                        </EmptyState>
                    ) : (
                        <div className="table-scroll">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Источник</th>
                                        <th>Дата запуска</th>
                                        <th>Статус</th>
                                        <th>Длительность</th>
                                        <th className="numeric">Товары</th>
                                        <th className="numeric">Ошибки</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {runs.map((run) => (
                                        <tr key={run.id}>
                                            <td>
                                                <Link to={`/history/${encodeURIComponent(run.id)}`}>
                                                    {run.sourceName}
                                                </Link>
                                            </td>
                                            <td>{dateTime(run.startedAt)}</td>
                                            <td>
                                                <Status value={run.status} />
                                            </td>
                                            <td>
                                                {run.durationSeconds === null
                                                    ? '—'
                                                    : `${run.durationSeconds} с`}
                                            </td>
                                            <td className="numeric">{run.productCount}</td>
                                            <td className="numeric">{run.errorCount}</td>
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
