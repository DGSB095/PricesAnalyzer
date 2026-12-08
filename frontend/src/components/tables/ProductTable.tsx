import { Link } from 'react-router-dom';
import type { Product } from '../../types';
import { availability, dateTime, money, safeUrl } from '../../utils/format';
import { EmptyState } from '../ui/Common';

export function ProductTable({ products }: { products: Product[] }) {
    if (!products.length) {
        return (
            <EmptyState title="Товары не найдены">
                <p>Измените фильтры или запустите сбор данных из источника.</p>
            </EmptyState>
        );
    }
    return (
        <div className="table-scroll">
            <table>
                <caption className="sr-only">Товарные предложения</caption>
                <thead>
                    <tr>
                        <th>Название</th>
                        <th>Артикул</th>
                        <th>Источник</th>
                        <th className="numeric">Цена</th>
                        <th className="numeric">Количество</th>
                        <th>Наличие</th>
                        <th>Обновлено</th>
                    </tr>
                </thead>
                <tbody>
                    {products.map((product) => (
                        <tr key={product.id}>
                            <td>
                                <Link to={`/products/${encodeURIComponent(product.id)}`}>{product.name}</Link>
                                {safeUrl(product.url) && (
                                    <div className="small">
                                        <a href={safeUrl(product.url)} target="_blank" rel="noreferrer">
                                            У поставщика
                                        </a>
                                    </div>
                                )}
                            </td>
                            <td>{product.article ?? '—'}</td>
                            <td className="muted">{product.sourceName}</td>
                            <td className="numeric">{money(product.current.price, product.currency)}</td>
                            <td className="numeric">{product.current.quantity ?? '—'}</td>
                            <td>{availability(product.current.availability)}</td>
                            <td className="muted">{dateTime(product.current.observedAt)}</td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}
