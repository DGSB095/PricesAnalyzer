import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Search } from 'lucide-react';
import { Link } from 'react-router-dom';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import { ErrorMessage, Loading, PageHeader } from '../../components/ui/Common';
import { ProductTable } from '../../components/tables/ProductTable';
import { filterProducts, type ProductFilters } from '../../utils/products';
import './Products.css';

const pageSize = 20;

export function Products() {
    const state = useData(async () => {
        const [products, sources] = await Promise.all([api.getProducts(), api.getSources()]);
        return { products, sources };
    }, 10000);
    const [params, setParams] = useSearchParams();
    const [page, setPage] = useState(1);
    const filters: ProductFilters = {
        query: params.get('q') || '',
        source: params.get('source') || '',
        min: params.get('min') || '',
        max: params.get('max') || '',
        availability: params.get('availability') || '',
        sort: params.get('sort') || 'date-desc',
        currency: params.get('currency') || '',
    };

    function updateFilter(key: string, value: string) {
        const next = new URLSearchParams(params);
        if (value) {
            next.set(key, value);
        } else {
            next.delete(key);
        }
        setParams(next, { replace: true });
        setPage(1);
    }

    const products = filterProducts(state.data?.products || [], filters);
    const currencies = [...new Set(state.data?.products.map((product) => product.currency))].filter(
        (currency): currency is string => currency !== null,
    );
    const totalPages = Math.max(1, Math.ceil(products.length / pageSize));
    const currentPage = Math.min(page, totalPages);
    const invalidRange =
        filters.min !== '' && filters.max !== '' && Number(filters.min) > Number(filters.max);

    return (
        <>
            <PageHeader title="Товары" description="Все собранные предложения в одном каталоге.">
                <Link className="button" to="/search">
                    Поиск по источникам
                </Link>
                <span className="muted">
                    {state.data ? `${state.data.products.length} предложений` : 'Загрузка…'}
                </span>
            </PageHeader>
            <div className="product-filters">
                <label className="search-field">
                    <Search size={17} />
                    <input
                        aria-label="Поиск по названию"
                        placeholder="Поиск по названию товара…"
                        value={filters.query}
                        onChange={(event) => updateFilter('q', event.target.value)}
                    />
                </label>
                <label>
                    <span>Источник</span>
                    <select
                        value={filters.source}
                        onChange={(event) => updateFilter('source', event.target.value)}
                    >
                        <option value="">Все источники</option>
                        {state.data?.sources.map((source) => (
                            <option key={source.id} value={source.id}>
                                {source.name}
                            </option>
                        ))}
                    </select>
                </label>
                <label>
                    <span>Наличие</span>
                    <select
                        value={filters.availability}
                        onChange={(event) => updateFilter('availability', event.target.value)}
                    >
                        <option value="">Любое</option>
                        <option value="in_stock">В наличии</option>
                        <option value="out_of_stock">Нет в наличии</option>
                        <option value="unknown">Не указано</option>
                    </select>
                </label>
                <label>
                    <span>Цена от</span>
                    <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="От"
                        value={filters.min}
                        onChange={(event) => updateFilter('min', event.target.value)}
                    />
                </label>
                <label>
                    <span>Цена до</span>
                    <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="До"
                        value={filters.max}
                        onChange={(event) => updateFilter('max', event.target.value)}
                    />
                </label>
                {currencies.length > 1 && (
                    <label>
                        <span>Валюта</span>
                        <select
                            value={filters.currency}
                            onChange={(event) => updateFilter('currency', event.target.value)}
                        >
                            <option value="">Все валюты</option>
                            {currencies.map((currency) => (
                                <option key={currency}>{currency}</option>
                            ))}
                        </select>
                    </label>
                )}
            </div>
            {invalidRange && <ErrorMessage message="Минимальная цена не должна превышать максимальную." />}
            {currencies.length > 1 && !filters.currency && (
                <div className="notice">
                    Цены в разных валютах не конвертируются. Сортировка по цене группирует предложения по
                    валюте.
                </div>
            )}
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {state.isLoading && <Loading />}
            {!state.isLoading && state.data && (
                <section className="panel" aria-label="Каталог товаров">
                    <div className="panel-heading">
                        <span className="muted small">Найдено: {products.length}</span>
                        <div className="actions">
                            {params.size > 0 && (
                                <button
                                    onClick={() => {
                                        setParams({});
                                        setPage(1);
                                    }}
                                >
                                    Сбросить фильтры
                                </button>
                            )}
                            <select
                                aria-label="Сортировка"
                                value={filters.sort}
                                onChange={(event) => updateFilter('sort', event.target.value)}
                            >
                                <option value="date-desc">Сначала новые</option>
                                <option value="date-asc">Сначала старые</option>
                                <option value="name-asc">Название: А–Я</option>
                                <option value="name-desc">Название: Я–А</option>
                                <option value="price-asc">Цена: по возрастанию</option>
                                <option value="price-desc">Цена: по убыванию</option>
                            </select>
                        </div>
                    </div>
                    <ProductTable
                        products={products.slice((currentPage - 1) * pageSize, currentPage * pageSize)}
                    />
                    <div className="table-footer">
                        <span className="muted small">
                            Страница {currentPage} из {totalPages}
                        </span>
                        <div className="actions">
                            <button disabled={currentPage === 1} onClick={() => setPage(currentPage - 1)}>
                                Назад
                            </button>
                            <button
                                disabled={currentPage === totalPages}
                                onClick={() => setPage(currentPage + 1)}
                            >
                                Далее
                            </button>
                        </div>
                    </div>
                </section>
            )}
        </>
    );
}
