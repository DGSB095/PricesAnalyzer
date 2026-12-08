import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import type { Product, Watch, WatchInput } from '../../types';
import { dateTime, money } from '../../utils/format';
import { EmptyState, ErrorMessage, Loading, PageHeader } from '../../components/ui/Common';

function MonitorForm({ offers, item, onSaved }: { offers: Product[]; item?: Watch; onSaved: () => void }) {
    const [target, setTarget] = useState(
        item?.offer_id ? `offer:${item.offer_id}` : item?.product_id ? `product:${item.product_id}` : '',
    );
    const [interval, setIntervalValue] = useState(String(item?.monitoring_interval ?? 86400));
    const [price, setPrice] = useState(item?.target_price ?? '');
    const [currency, setCurrency] = useState(item?.target_currency ?? '');
    const [enabled, setEnabled] = useState(Boolean(item?.is_active ?? true));
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const products = [
        ...new Map(
            offers.filter((offer) => offer.productId).map((offer) => [offer.productId, offer]),
        ).values(),
    ];
    return (
        <form
            className="panel-body actions"
            onSubmit={async (event) => {
                event.preventDefault();
                const [type, identifier] = target.split(':');
                if (!identifier) return;
                const input: WatchInput = {
                    offer_id: type === 'offer' ? identifier : null,
                    product_id: type === 'product' ? identifier : null,
                    monitoring_interval: Number(interval),
                    is_active: enabled,
                    target_price: price || null,
                    target_currency: price ? currency.trim().toUpperCase() : null,
                };
                setError('');
                setBusy(true);
                try {
                    if (item) await api.updateWatch(item.id, input);
                    else await api.addWatch(input);
                    onSaved();
                } catch (reason) {
                    setError(reason instanceof Error ? reason.message : 'Не удалось сохранить мониторинг.');
                } finally {
                    setBusy(false);
                }
            }}
        >
            {error && <ErrorMessage message={error} />}
            {!item && (
                <label className="field">
                    <span>Цель мониторинга</span>
                    <select value={target} required onChange={(event) => setTarget(event.target.value)}>
                        <option value="">Выберите цель</option>
                        <optgroup label="Предложения">
                            {offers.map((offer) => (
                                <option key={offer.id} value={`offer:${offer.id}`}>
                                    {offer.name} · {offer.sourceName}
                                </option>
                            ))}
                        </optgroup>
                        <optgroup label="Логические товары">
                            {products.map((offer) => (
                                <option key={offer.productId} value={`product:${offer.productId}`}>
                                    {offer.name}
                                </option>
                            ))}
                        </optgroup>
                    </select>
                </label>
            )}
            <label className="field">
                <span>Интервал, секунд</span>
                <input
                    type="number"
                    min="60"
                    max="31536000"
                    value={interval}
                    required
                    onChange={(event) => setIntervalValue(event.target.value)}
                />
            </label>
            <label className="field">
                <span>Целевая цена</span>
                <input
                    type="number"
                    min="0"
                    step="any"
                    value={price}
                    onChange={(event) => setPrice(event.target.value)}
                />
            </label>
            <label className="field">
                <span>Валюта цели</span>
                <input
                    value={currency}
                    required={price !== ''}
                    pattern="[a-zA-Z]{3}"
                    maxLength={3}
                    placeholder="GBP"
                    onChange={(event) => setCurrency(event.target.value)}
                />
            </label>
            <label>
                <input
                    type="checkbox"
                    checked={enabled}
                    onChange={(event) => setEnabled(event.target.checked)}
                />{' '}
                Автоматическая проверка
            </label>
            <button type="submit" className="primary" disabled={busy}>
                {item ? 'Сохранить настройки' : 'Добавить в мониторинг'}
            </button>
        </form>
    );
}

function CheckLog({ item }: { item: Watch }) {
    const state = useData(
        async () => {
            const [checks, stats, recommendations] = await Promise.all([
                api.watchHistory(item.id),
                item.offer_id ? api.analytics(item.offer_id, new URLSearchParams()) : null,
                item.offer_id ? api.recommendations(item.offer_id) : [],
            ]);
            return { checks, stats, recommendations };
        },
        5000,
        item.id,
    );
    return (
        <section className="panel panel-body">
            <h2>Проверки · {item.name ?? 'Без названия'}</h2>
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {state.isLoading && !state.data && <Loading />}
            {state.data?.stats && (
                <p>
                    Изменение за доступную историю —{' '}
                    {money(state.data.stats.absolute_change, state.data.stats.currency)}
                </p>
            )}
            {state.data?.recommendations.some((entry) => entry.code === 'target_reached') && (
                <p className="notice">Достигнута целевая цена.</p>
            )}
            {state.data && !state.data.checks.length && <p className="muted">Проверок пока нет.</p>}
            {state.data?.checks.map((check) => (
                <p key={check.id}>
                    {dateTime(check.started_at)} ·{' '}
                    {check.error ? check.error : check.finished_at ? 'Завершена' : 'Выполняется'}
                    {check.runs.map((run) => (
                        <span key={run.id}>
                            {' '}
                            · <Link to={`/history/${run.id}`}>Запуск источника</Link>
                        </span>
                    ))}
                </p>
            ))}
        </section>
    );
}

export function Monitor() {
    const state = useData(api.watches, 4000);
    const offers = useData(api.getProducts);
    const [edit, setEdit] = useState('');
    const [log, setLog] = useState('');
    const [busy, setBusy] = useState('');
    const [error, setError] = useState('');
    const [message, setMessage] = useState('');
    async function action(item: Watch, remove: boolean) {
        if (remove && !window.confirm('Удалить цель мониторинга? История предложения сохранится.')) return;
        setBusy(item.id);
        setError('');
        setMessage('');
        try {
            if (remove) {
                await api.deleteWatch(item.id);
                setMessage('Цель удалена.');
            } else {
                await api.checkWatch(item.id);
                setLog(item.id);
                setMessage('Проверка поставлена в очередь.');
            }
            state.reload();
        } catch (reason) {
            setError(reason instanceof Error ? reason.message : 'Действие не выполнено.');
        } finally {
            setBusy('');
        }
    }
    const selected = state.data?.find((item) => item.id === log);
    return (
        <>
            <PageHeader title="Мониторинг" description="Следите за ценой и наличием у поставщиков." />
            {error && <ErrorMessage message={error} />}
            {message && (
                <div className="notice" role="status">
                    {message}
                </div>
            )}
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {offers.error && <ErrorMessage message={offers.error} retry={offers.reload} />}
            {state.isLoading && !state.data && <Loading />}
            {state.data && (
                <section className="panel">
                    {state.data.length === 0 ? (
                        <EmptyState title="Целей мониторинга пока нет" />
                    ) : (
                        <div className="table-scroll">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Товар или предложение</th>
                                        <th>Цена</th>
                                        <th>Цель</th>
                                        <th>Последняя проверка</th>
                                        <th>Следующая проверка</th>
                                        <th>Статус</th>
                                        <th>Действия</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {state.data.map((item) => (
                                        <tr key={item.id}>
                                            <td>
                                                {item.offer_id ? (
                                                    <Link to={`/products/${item.offer_id}`}>
                                                        {item.name ?? 'Предложение'}
                                                    </Link>
                                                ) : (
                                                    (item.name ?? 'Логический товар')
                                                )}
                                                <div className="muted small">{item.source_name}</div>
                                            </td>
                                            <td>{money(item.price, item.currency)}</td>
                                            <td>{money(item.target_price, item.target_currency)}</td>
                                            <td>{dateTime(item.last_checked_at)}</td>
                                            <td>{item.is_active ? dateTime(item.next_check_at) : '—'}</td>
                                            <td>
                                                {item.is_running
                                                    ? 'Выполняется'
                                                    : item.last_error
                                                      ? 'Ошибка проверки'
                                                      : item.is_active
                                                        ? 'Включён'
                                                        : 'Выключен'}
                                            </td>
                                            <td>
                                                <div className="actions">
                                                    <button
                                                        disabled={busy !== '' || !!item.is_running}
                                                        onClick={() => void action(item, false)}
                                                    >
                                                        Проверить
                                                    </button>
                                                    <button onClick={() => setLog(item.id)}>История</button>
                                                    <button
                                                        disabled={!!item.is_running}
                                                        onClick={() =>
                                                            setEdit(edit === item.id ? '' : item.id)
                                                        }
                                                    >
                                                        Настроить
                                                    </button>
                                                    <button
                                                        className="danger"
                                                        disabled={busy !== '' || !!item.is_running}
                                                        onClick={() => void action(item, true)}
                                                    >
                                                        Удалить
                                                    </button>
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                    {edit && state.data.find((item) => item.id === edit) && (
                        <MonitorForm
                            key={edit}
                            offers={offers.data ?? []}
                            item={state.data.find((item) => item.id === edit)}
                            onSaved={() => {
                                setEdit('');
                                setMessage('Настройки сохранены.');
                                state.reload();
                            }}
                        />
                    )}
                </section>
            )}
            {selected && <CheckLog key={selected.id} item={selected} />}
            {!!offers.data?.length && (
                <section className="panel">
                    <div className="panel-heading">
                        <h2>Добавить цель</h2>
                    </div>
                    <MonitorForm
                        offers={offers.data}
                        onSaved={() => {
                            setMessage('Цель сохранена.');
                            state.reload();
                        }}
                    />
                </section>
            )}
        </>
    );
}
