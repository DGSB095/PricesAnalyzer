import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ExternalLink } from 'lucide-react';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import type { Product } from '../../types';
import { EmptyState, ErrorMessage, Loading, PageHeader } from '../../components/ui/Common';
import { ProductAnalysis } from '../../components/charts/ProductAnalysis';
import { availability, dateTime, money, safeUrl } from '../../utils/format';
import './ProductDetails.css';

function OfferDetails({ id }: { id: string }) {
    const [watchId, setWatchId] = useState('');
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState('');
    const [error, setError] = useState('');
    const state = useData(
        async () => {
            const [product, watches] = await Promise.all([api.getProduct(id), api.watches()]);
            const watch = watches.find((item) => item.offer_id === id);
            return { product, watch };
        },
        watchId ? 3000 : 0,
        id,
    );
    const product = state.data?.product;
    const watch = state.data?.watch;
    const comparison = useData(
        () => (product?.productId ? api.comparison(product.productId) : Promise.resolve(null)),
        0,
        product?.productId,
    );
    async function action(manual: boolean) {
        setBusy(true);
        setError('');
        setMessage('');
        try {
            const target =
                watch ??
                (await api.addWatch({ offer_id: id, monitoring_interval: 86400, is_active: !manual }));
            if (manual) {
                await api.checkWatch(target.id);
                setWatchId(target.id);
                setMessage('Проверка поставлена в очередь. История обновится автоматически.');
            } else {
                if (!target.is_active) await api.updateWatch(target.id, { ...target, is_active: true });
                setMessage('Предложение добавлено в мониторинг.');
            }
            state.reload();
        } catch (reason) {
            setError(reason instanceof Error ? reason.message : 'Действие не выполнено.');
        } finally {
            setBusy(false);
        }
    }

    if (!product) {
        return state.error ? (
            <ErrorMessage message={state.error} retry={state.reload} />
        ) : state.isLoading ? (
            <Loading />
        ) : (
            <EmptyState title="Предложение не найдено">
                <Link to="/products">К товарам</Link>
            </EmptyState>
        );
    }
    const original = safeUrl(product.url);
    const peers = comparison.data?.offers.filter((item) => item.id !== product.id) ?? [];
    return (
        <>
            <PageHeader title={product.name} description={product.sourceName}>
                {original && (
                    <a className="button" href={original} target="_blank" rel="noreferrer">
                        У поставщика <ExternalLink size={16} />
                    </a>
                )}
                <Link className="button" to={`/analytics?offer=${product.id}`}>
                    Аналитика и прогноз
                </Link>
            </PageHeader>
            {(state.error || error) && <ErrorMessage message={state.error || error} retry={state.reload} />}
            {message && (
                <div className="notice" role="status">
                    {message}
                </div>
            )}
            {watchId && watch && (
                <div className="notice" role="status">
                    {watch.is_running
                        ? 'Проверка выполняется'
                        : watch.last_error
                          ? 'Проверка завершилась ошибкой'
                          : 'Проверка завершена'}{' '}
                    · <Link to="/monitoring">К мониторингу</Link>
                </div>
            )}
            <section className="panel panel-body detail-panel">
                <dl className="details-grid">
                    <div>
                        <dt>Артикул</dt>
                        <dd>{product.article ?? '—'}</dd>
                    </div>
                    <div>
                        <dt>Производитель</dt>
                        <dd>{product.manufacturer ?? '—'}</dd>
                    </div>
                    <div>
                        <dt>Цена</dt>
                        <dd>{money(product.current.price, product.currency)}</dd>
                    </div>
                    <div>
                        <dt>Количество</dt>
                        <dd>{product.current.quantity ?? '—'}</dd>
                    </div>
                    <div>
                        <dt>Наличие</dt>
                        <dd>{availability(product.current.availability)}</dd>
                    </div>
                    <div>
                        <dt>Источник</dt>
                        <dd>
                            <Link to={`/sources/${product.sourceId}`}>{product.sourceName}</Link>
                        </dd>
                    </div>
                    <div>
                        <dt>Первое наблюдение</dt>
                        <dd>{dateTime(product.history[0]?.observedAt ?? product.createdAt ?? null)}</dd>
                    </div>
                    <div>
                        <dt>Последнее наблюдение</dt>
                        <dd>{dateTime(product.current.observedAt)}</dd>
                    </div>
                    <div>
                        <dt>Последняя известная цена на дату</dt>
                        <dd>{dateTime(product.priceObservedAt ?? null)}</dd>
                    </div>
                </dl>
                <h2>Описание</h2>
                <p>{product.description || 'Нет данных'}</p>
                <div className="actions">
                    {watch?.is_active ? (
                        <Link to="/monitoring">В мониторинге</Link>
                    ) : (
                        <button disabled={busy || !!watch?.is_running} onClick={() => void action(false)}>
                            Добавить в мониторинг
                        </button>
                    )}
                    <button disabled={busy || !!watch?.is_running} onClick={() => void action(true)}>
                        Обновить предложение
                    </button>
                </div>
            </section>
            <ProductAnalysis products={[product]} fixedProduct />
            <History product={product} />
            {comparison.error && <ErrorMessage message={comparison.error} retry={comparison.reload} />}
            {peers.length > 0 && (
                <section className="panel panel-body">
                    <h2>Другие предложения этого товара</h2>
                    <ul>
                        {peers.map((peer) => (
                            <li key={peer.id}>
                                <Link to={`/products/${peer.id}`}>{peer.source_name}</Link> ·{' '}
                                {money(peer.price, peer.currency)}
                            </li>
                        ))}
                    </ul>
                </section>
            )}
        </>
    );
}

function History({ product }: { product: Product }) {
    return (
        <section className="panel">
            <div className="panel-heading">
                <h2>История цены и количества</h2>
                <span className="muted small">{product.history.length} записей</span>
            </div>
            {!product.history.length ? (
                <EmptyState title="Наблюдений пока нет" />
            ) : (
                <div className="table-scroll">
                    <table>
                        <thead>
                            <tr>
                                <th>Время</th>
                                <th>Цена</th>
                                <th>Количество</th>
                                <th>Наличие</th>
                            </tr>
                        </thead>
                        <tbody>
                            {[...product.history].reverse().map((row) => (
                                <tr key={row.observedAt}>
                                    <td>{dateTime(row.observedAt)}</td>
                                    <td>{money(row.price, row.currency ?? null)}</td>
                                    <td>{row.quantity ?? '—'}</td>
                                    <td>{availability(row.availability)}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
        </section>
    );
}

export function ProductDetails() {
    const { id = '' } = useParams();
    return <OfferDetails key={id} id={id} />;
}
