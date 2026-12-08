import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import type { Product } from '../../types';
import { money } from '../../utils/format';
import { EmptyState, ErrorMessage, Loading, Stat } from '../ui/Common';
import { PeriodSelect, PriceHistoryChart } from './PriceHistoryChart';
import { ForecastPanel } from './ForecastPanel';

export function ProductAnalysis({
    products,
    showStatistics = false,
    fixedProduct = false,
    initialId = '',
}: {
    products: Product[];
    showStatistics?: boolean;
    fixedProduct?: boolean;
    initialId?: string;
}) {
    const [selectedId, setSelectedId] = useState(initialId);
    const product = products.find((item) => item.id === selectedId) ?? products[0];
    if (!product) {
        return (
            <section className="panel">
                <EmptyState title="Пока нет данных для анализа">
                    <Link to="/sources">Добавить источник</Link>
                </EmptyState>
            </section>
        );
    }
    return (
        <>
            {!fixedProduct && (
                <section className="panel panel-body">
                    <label className="field">
                        <span>Предложение поставщика</span>
                        <select value={product.id} onChange={(event) => setSelectedId(event.target.value)}>
                            {products.map((item) => (
                                <option key={item.id} value={item.id}>
                                    {item.name} · {item.sourceName}
                                </option>
                            ))}
                        </select>
                    </label>
                </section>
            )}
            <AnalysisSeries key={product.id} product={product} showStatistics={showStatistics} />
        </>
    );
}

function AnalysisSeries({ product, showStatistics }: { product: Product; showStatistics: boolean }) {
    const [days, setDays] = useState(30);
    const state = useData(
        async () => {
            const query = new URLSearchParams({
                start: new Date(Date.now() - days * 86400000).toISOString(),
            });
            if (product.currency) query.set('currency', product.currency);
            if (product.unit) query.set('unit', product.unit);
            const [detail, stats, recommendations, comparison] = await Promise.all([
                product.history.length ? product : api.getProduct(product.id),
                api.analytics(product.id, query),
                showStatistics
                    ? api.recommendations(
                          product.id,
                          new URLSearchParams([...query].filter(([key]) => key !== 'start')),
                      )
                    : [],
                showStatistics && product.productId ? api.comparison(product.productId) : null,
            ]);
            return { detail, stats, recommendations, comparison, start: Date.parse(query.get('start')!) };
        },
        0,
        days,
    );

    const data = state.data;
    const history = data?.detail.history.filter((point) => Date.parse(point.observedAt) >= data.start) ?? [];
    const stats = data?.stats;
    const currency = stats?.currency ?? product.currency;
    const comparable = history.map((row) => ({
        ...row,
        price:
            row.currency === currency && row.unit === (stats?.price_unit ?? product.unit) ? row.price : null,
        quantity: row.unit === (stats?.price_unit ?? product.unit) ? row.quantity : null,
    }));
    return (
        <>
            <section className="panel" aria-label="Динамика цены">
                <div className="panel-heading">
                    <h2>Динамика цены</h2>
                    <PeriodSelect value={days} onChange={setDays} />
                </div>
                {state.isLoading && <Loading />}
                {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
                {data && !state.isLoading && <PriceHistoryChart history={comparable} currency={currency} />}
            </section>
            {showStatistics && stats && !state.isLoading && (
                <>
                    <section className="stats">
                        <Stat label="Текущая цена" value={money(stats.current_price, currency)} />
                        <Stat label="Минимум" value={money(stats.minimum, currency)} />
                        <Stat label="Максимум" value={money(stats.maximum, currency)} />
                        <Stat label="Средняя" value={money(stats.average, currency)} />
                        <Stat label="Медиана" value={money(stats.median, currency)} />
                        <Stat label="Абсолютное изменение" value={money(stats.absolute_change, currency)} />
                        <Stat
                            label="Изменение, %"
                            value={
                                stats.percentage_change == null
                                    ? '—'
                                    : Number(stats.percentage_change).toFixed(2)
                            }
                        />
                        <Stat label="Наблюдения с ценой" value={stats.observation_count} />
                        <Stat
                            label="Волатильность, коэффициент"
                            value={stats.volatility == null ? '—' : Number(stats.volatility).toFixed(4)}
                        />
                        <Stat label="Длительность, дней" value={stats.history_days?.toFixed(1) ?? '—'} />
                    </section>
                    <section className="panel">
                        <div className="panel-heading">
                            <h2>Динамика остатков</h2>
                        </div>
                        <PriceHistoryChart history={comparable} currency={null} quantity />
                    </section>
                    <section className="panel panel-body">
                        <h2>Рекомендации</h2>
                        {data?.recommendations.length ? (
                            <ul>
                                {data.recommendations.map((item) => (
                                    <li key={item.code}>
                                        {item.code === 'lower_supplier_unit_price'
                                            ? 'У другого поставщика ниже сопоставимая цена.'
                                            : item.message}
                                    </li>
                                ))}
                            </ul>
                        ) : (
                            <p className="muted">Для выбранного предложения рекомендаций пока нет.</p>
                        )}
                    </section>
                    {data?.comparison && (
                        <section className="panel panel-body">
                            <h2>Предложения поставщиков</h2>
                            {data.comparison.offers.length < 2 && (
                                <p className="muted">Других подтверждённых предложений пока нет.</p>
                            )}
                            <ul>
                                {data.comparison.offers.map((item) => (
                                    <li key={item.id}>
                                        <Link to={`/products/${item.id}`}>{item.source_name}</Link> ·{' '}
                                        {money(item.price, item.currency)}
                                    </li>
                                ))}
                            </ul>
                            {data.comparison.comparable_groups.map((group) => (
                                <p key={`${group.currency}/${group.price_unit}`}>
                                    Минимальная сопоставимая цена ({group.currency}/{group.price_unit}) —{' '}
                                    <Link to={`/products/${group.lowest_unit_price_offer_id}`}>
                                        открыть предложение
                                    </Link>
                                </p>
                            ))}
                        </section>
                    )}
                </>
            )}
            {showStatistics && <ForecastPanel key={product.id} product={product} />}
        </>
    );
}
