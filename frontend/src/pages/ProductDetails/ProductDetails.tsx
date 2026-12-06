import { Link, useParams } from 'react-router-dom';
import { ExternalLink } from 'lucide-react';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import { EmptyState, ErrorMessage, Loading, PageHeader, Stat } from '../../components/ui/Common';
import { ProductAnalysis } from '../../components/charts/ProductAnalysis';
import { dateTime, money, safeUrl } from '../../utils/format';
import { priceStatistics } from '../../utils/analytics';
import './ProductDetails.css';

export function ProductDetails() {
    const { id } = useParams();
    const state = useData(api.getProducts);
    if (state.isLoading) {
        return <Loading />;
    }
    if (state.error) {
        return <ErrorMessage message={state.error} retry={state.reload} />;
    }
    const product = state.data?.find((item) => item.id === id);
    if (!product) {
        return (
            <EmptyState title="Товар не найден">
                <Link to="/products">Вернуться в каталог</Link>
            </EmptyState>
        );
    }
    const history = [...product.history].sort((left, right) =>
        left.observedAt.localeCompare(right.observedAt),
    );
    const stats = priceStatistics(history);
    const originalUrl = safeUrl(product.url);

    return (
        <>
            <PageHeader
                title={product.name}
                description={`${product.sourceName} · Единица измерения: ${product.unit}`}
            >
                {originalUrl && (
                    <a className="button" href={originalUrl} target="_blank" rel="noreferrer">
                        <ExternalLink size={16} />
                        Открыть у поставщика
                    </a>
                )}
            </PageHeader>
            <div className="stats">
                <Stat label="Текущая цена" value={money(product.current.price, product.currency)} />
                <Stat
                    label="Доступное количество"
                    value={product.current.quantity ?? '—'}
                    note={product.current.quantity === null ? 'Количество не указано' : product.unit}
                />
                <Stat
                    label="Минимум за всю историю"
                    value={stats ? money(stats.min, product.currency) : '—'}
                />
                <Stat
                    label="Максимум за всю историю"
                    value={stats ? money(stats.max, product.currency) : '—'}
                />
            </div>
            <p className="muted">Последнее обновление: {dateTime(product.current.observedAt)}</p>
            <ProductAnalysis key={product.id} products={[product]} fixedProduct />
            <section className="panel">
                <div className="panel-heading">
                    <h2>История наблюдений</h2>
                    <span className="muted small">{history.length} записей</span>
                </div>
                {!history.length ? (
                    <EmptyState title="История пока не накоплена" />
                ) : (
                    <div className="table-scroll observation-table">
                        <table>
                            <thead>
                                <tr>
                                    <th>Дата наблюдения</th>
                                    <th className="numeric">Цена</th>
                                    <th className="numeric">Количество</th>
                                    <th>Наличие</th>
                                </tr>
                            </thead>
                            <tbody>
                                {[...history].reverse().map((item) => (
                                    <tr key={item.observedAt}>
                                        <td>{dateTime(item.observedAt)}</td>
                                        <td className="numeric">{money(item.price, product.currency)}</td>
                                        <td className="numeric">{item.quantity ?? '—'}</td>
                                        <td>
                                            {item.availability === null
                                                ? 'Не указано'
                                                : { in_stock: 'В наличии', out_of_stock: 'Нет в наличии' }[
                                                      item.availability
                                                  ]}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </section>
        </>
    );
}
