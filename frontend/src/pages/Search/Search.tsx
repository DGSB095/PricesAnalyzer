import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import type { SearchResult } from '../../types';
import { money } from '../../utils/format';
import { EmptyState, ErrorMessage, Loading, PageHeader } from '../../components/ui/Common';

function Results({ initial }: { initial: SearchResult }) {
    const [poll, setPoll] = useState(initial.status === 'pending' ? 3500 : 0);
    const [added, setAdded] = useState<string[]>([]);
    const [error, setError] = useState('');
    const [busy, setBusy] = useState('');
    const state = useData(
        async () => {
            const result = await api.searchStatus(initial.id);
            if (result.status !== 'pending') setPoll(0);
            return result;
        },
        poll,
        initial.id,
    );
    const result = state.data ?? initial;
    return (
        <section className="panel">
            <div className="panel-heading">
                <h2>Результаты</h2>
                <span role="status">
                    {
                        {
                            pending: 'Сбор в процессе',
                            failed: 'Сбор завершился ошибкой',
                            partial: 'Частичный результат',
                            completed: 'Поиск завершён',
                        }[result.status]
                    }
                </span>
            </div>
            {(state.error || error) && <ErrorMessage message={state.error || error} retry={state.reload} />}
            {result.runs.length > 0 && (
                <div className="panel-body actions">
                    {result.runs.map((run, index) => (
                        <Link key={run.id} to={`/history/${run.id}`}>
                            Запуск {index + 1}
                        </Link>
                    ))}
                </div>
            )}
            {Object.keys(result.submission_errors).length > 0 && (
                <p className="panel-body muted">Часть источников не удалось поставить в очередь.</p>
            )}
            {!result.results.length && (
                <EmptyState title={result.status === 'pending' ? 'Ожидаем результаты' : 'Совпадений нет'} />
            )}
            {!!result.results.length && (
                <div className="table-scroll">
                    <table>
                        <thead>
                            <tr>
                                <th>Название</th>
                                <th>Источник</th>
                                <th>Артикул</th>
                                <th>Цена</th>
                                <th>Действия</th>
                            </tr>
                        </thead>
                        <tbody>
                            {result.results.map(({ offer_id, offer }) => (
                                <tr key={offer_id}>
                                    <td>
                                        <Link to={`/products/${offer_id}`}>
                                            {offer.name ?? 'Без названия'}
                                        </Link>
                                    </td>
                                    <td>{offer.source_name}</td>
                                    <td>{offer.article ?? '—'}</td>
                                    <td>{money(offer.price, offer.currency)}</td>
                                    <td>
                                        <button
                                            disabled={!!busy || added.includes(offer_id)}
                                            onClick={async () => {
                                                setBusy(offer_id);
                                                setError('');
                                                try {
                                                    await api.addWatch({
                                                        offer_id,
                                                        monitoring_interval: 86400,
                                                        is_active: true,
                                                    });
                                                    setAdded((items) => [...items, offer_id]);
                                                } catch (reason) {
                                                    setError(
                                                        reason instanceof Error
                                                            ? reason.message
                                                            : 'Не удалось добавить цель.',
                                                    );
                                                } finally {
                                                    setBusy('');
                                                }
                                            }}
                                        >
                                            {added.includes(offer_id) ? 'Добавлено' : 'В мониторинг'}
                                        </button>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
        </section>
    );
}

export function Search() {
    const sources = useData(api.getSources);
    const [result, setResult] = useState<SearchResult | null>(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [selected, setSelected] = useState<string[]>([]);
    return (
        <>
            <PageHeader
                title="Поиск по источникам"
                description="Найдите предложение по названию, артикулу или характеристикам."
            />
            {sources.error && <ErrorMessage message={sources.error} retry={sources.reload} />}
            {sources.isLoading && !sources.data && <Loading />}
            {sources.data?.length === 0 && (
                <EmptyState title="Сначала добавьте источник">
                    <Link to="/sources">К источникам</Link>
                </EmptyState>
            )}
            {!!sources.data?.length && (
                <form
                    className="panel panel-body"
                    onSubmit={async (event) => {
                        event.preventDefault();
                        const fields = new FormData(event.currentTarget);
                        setBusy(true);
                        setError('');
                        try {
                            setResult(
                                await api.search({
                                    name: String(fields.get('name') ?? '').trim(),
                                    article: String(fields.get('article') ?? '').trim() || undefined,
                                    manufacturer:
                                        String(fields.get('manufacturer') ?? '').trim() || undefined,
                                    description: String(fields.get('description') ?? '').trim() || undefined,
                                    source_ids: selected,
                                    scan_if_empty: fields.get('scan') === 'on',
                                }),
                            );
                        } catch (reason) {
                            setError(reason instanceof Error ? reason.message : 'Поиск недоступен.');
                        } finally {
                            setBusy(false);
                        }
                    }}
                >
                    {error && <ErrorMessage message={error} />}
                    <div className="actions">
                        <label className="field">
                            <span>Название</span>
                            <input name="name" required maxLength={250} />
                        </label>
                        <label className="field">
                            <span>Артикул</span>
                            <input name="article" maxLength={120} />
                        </label>
                        <label className="field">
                            <span>Производитель</span>
                            <input name="manufacturer" maxLength={150} />
                        </label>
                        <label className="field">
                            <span>Характеристики</span>
                            <input name="description" maxLength={500} />
                        </label>
                    </div>
                    <fieldset>
                        <legend>Источники</legend>
                        {sources.data?.map((source) => (
                            <label key={source.id} className="search-source">
                                <input
                                    type="checkbox"
                                    checked={selected.includes(source.id)}
                                    disabled={selected.length >= 10 && !selected.includes(source.id)}
                                    onChange={() =>
                                        setSelected((ids) =>
                                            ids.includes(source.id)
                                                ? ids.filter((id) => id !== source.id)
                                                : [...ids, source.id],
                                        )
                                    }
                                />{' '}
                                {source.name}
                            </label>
                        ))}
                    </fieldset>
                    <div className="actions">
                        <label>
                            <input type="checkbox" name="scan" /> Если нет совпадений, запустить сбор в
                            выбранных источниках
                        </label>
                        <button className="primary" disabled={busy || !selected.length}>
                            Найти предложения
                        </button>
                    </div>
                </form>
            )}
            {result && <Results key={result.id} initial={result} />}
        </>
    );
}
