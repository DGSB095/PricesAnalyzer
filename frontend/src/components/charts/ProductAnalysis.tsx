import { useState } from 'react';
import { Link } from 'react-router-dom';
import type { Product } from '../../types';
import { observationsInPeriod, priceStatistics } from '../../utils/analytics';
import { money } from '../../utils/format';
import { EmptyState, Stat } from '../ui/Common';
import { PeriodSelect, PriceHistoryChart } from './PriceHistoryChart';

export function ProductAnalysis({
    products,
    showStatistics = false,
    fixedProduct = false,
}: {
    products: Product[];
    showStatistics?: boolean;
    fixedProduct?: boolean;
}) {
    const [sourceId, setSourceId] = useState('');
    const [selectedId, setSelectedId] = useState('');
    const [days, setDays] = useState(30);
    const visibleProducts = products.filter((product) => !sourceId || product.sourceId === sourceId);
    const product = visibleProducts.find((item) => item.id === selectedId) || visibleProducts[0];
    const history = observationsInPeriod(product?.history || [], days);
    const stats = priceStatistics(history);
    const sources = [...new Map(products.map((item) => [item.sourceId, item.sourceName])).entries()];

    if (!products.length) {
        return (
            <section className="panel">
                <EmptyState title="Пока нет данных для анализа">
                    <p>Добавьте источник и соберите первые предложения.</p>
                    <Link to="/sources">Перейти к источникам</Link>
                </EmptyState>
            </section>
        );
    }

    return (
        <>
            <section className="panel" aria-label="Динамика цены">
                <div className="panel-heading">
                    <h2>Динамика цены</h2>
                    <PeriodSelect value={days} onChange={setDays} />
                </div>
                {!fixedProduct && (
                    <div className="analysis-controls">
                        {showStatistics && (
                            <label>
                                <span>Источник</span>
                                <select
                                    value={sourceId}
                                    onChange={(event) => {
                                        setSourceId(event.target.value);
                                        setSelectedId('');
                                    }}
                                >
                                    <option value="">Все источники</option>
                                    {sources.map(([id, name]) => (
                                        <option key={id} value={id}>
                                            {name}
                                        </option>
                                    ))}
                                </select>
                            </label>
                        )}
                        <label className="product-select">
                            <span>Товарное предложение</span>
                            <select
                                value={product?.id || ''}
                                onChange={(event) => setSelectedId(event.target.value)}
                            >
                                {visibleProducts.map((item) => (
                                    <option key={item.id} value={item.id}>
                                        {item.name} · {item.sourceName}
                                    </option>
                                ))}
                            </select>
                        </label>
                    </div>
                )}
                {product && <PriceHistoryChart history={history} currency={product.currency} />}
                <div className="table-footer">
                    <span className="muted small">{history.length} наблюдений за период · Без прогноза</span>
                    {!fixedProduct && product && (
                        <Link to={`/products/${encodeURIComponent(product.id)}`}>История наблюдений</Link>
                    )}
                </div>
            </section>
            {showStatistics && product && stats && (
                <div className="stats">
                    <Stat label="Минимальная цена" value={money(stats.min, product.currency)} />
                    <Stat label="Максимальная цена" value={money(stats.max, product.currency)} />
                    <Stat
                        label="Средняя цена"
                        value={money(stats.average, product.currency)}
                        note="По наблюдениям выбранного предложения"
                    />
                    <Stat
                        label="Изменение за период"
                        value={
                            stats.change === null
                                ? '—'
                                : `${stats.change > 0 ? '+' : ''}${stats.change.toFixed(1)}%`
                        }
                        note="От первого до последнего наблюдения"
                    />
                </div>
            )}
        </>
    );
}
