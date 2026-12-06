import type { Product } from '../types';

export interface ProductFilters {
    query: string;
    source: string;
    min: string;
    max: string;
    availability: string;
    sort: string;
    currency: string;
}

export function filterProducts(products: Product[], filters: ProductFilters) {
    const result = products.filter((product) => {
        const price = Number(product.current.price);
        const availability = product.current.availability ?? 'unknown';
        return (
            product.name.toLocaleLowerCase('ru').includes(filters.query.trim().toLocaleLowerCase('ru')) &&
            (!filters.source || product.sourceId === filters.source) &&
            (!filters.currency || product.currency === filters.currency) &&
            (filters.min === '' || price >= Number(filters.min)) &&
            (filters.max === '' || price <= Number(filters.max)) &&
            (!filters.availability || availability === filters.availability)
        );
    });
    return result.sort((left, right) => {
        const direction = filters.sort.endsWith('asc') ? 1 : -1;
        if (filters.sort.startsWith('price')) {
            const currencyOrder = left.currency.localeCompare(right.currency);
            return currencyOrder || (Number(left.current.price) - Number(right.current.price)) * direction;
        }
        if (filters.sort.startsWith('name')) {
            return left.name.localeCompare(right.name, 'ru') * direction;
        }
        return (Date.parse(left.current.observedAt) - Date.parse(right.current.observedAt)) * direction;
    });
}
