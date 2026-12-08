import type { Product } from '../types';
import { compareAmounts } from './format';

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
        const price = product.current.price;
        const availability = product.current.availability ?? 'unknown';
        return (
            `${product.name} ${product.article ?? ''}`
                .toLocaleLowerCase('ru')
                .includes(filters.query.trim().toLocaleLowerCase('ru')) &&
            (!filters.source || product.sourceId === filters.source) &&
            (!filters.currency || product.currency === filters.currency) &&
            (filters.min === '' || (price !== null && compareAmounts(price, filters.min) >= 0)) &&
            (filters.max === '' || (price !== null && compareAmounts(price, filters.max) <= 0)) &&
            (!filters.availability || availability === filters.availability)
        );
    });
    return result.sort((left, right) => {
        const direction = filters.sort.endsWith('asc') ? 1 : -1;
        if (filters.sort.startsWith('price')) {
            if (left.current.price === null) return right.current.price === null ? 0 : 1;
            if (right.current.price === null) return -1;
            const currencyOrder = (left.currency ?? '').localeCompare(right.currency ?? '');
            return currencyOrder || compareAmounts(left.current.price, right.current.price) * direction;
        }
        if (filters.sort.startsWith('name')) {
            return left.name.localeCompare(right.name, 'ru') * direction;
        }
        return (Date.parse(left.current.observedAt) - Date.parse(right.current.observedAt)) * direction;
    });
}
