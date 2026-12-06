import { describe, expect, it } from 'vitest';
import type { Product } from '../types';
import { filterProducts, type ProductFilters } from './products';

const filters: ProductFilters = {
    query: '',
    source: '',
    min: '',
    max: '',
    availability: '',
    sort: 'price-asc',
    currency: '',
};
const products: Product[] = [
    {
        id: '1',
        name: 'Бумага A4',
        sourceId: 's1',
        sourceName: 'Офис',
        currency: 'RUB',
        unit: 'шт.',
        url: null,
        current: { price: '200', quantity: null, availability: null, observedAt: '2026-12-01' },
        history: [],
    },
    {
        id: '2',
        name: 'Бумага A3',
        sourceId: 's2',
        sourceName: 'Опт',
        currency: 'RUB',
        unit: 'шт.',
        url: null,
        current: { price: '100', quantity: 0, availability: 'out_of_stock', observedAt: '2026-12-02' },
        history: [],
    },
    {
        id: '3',
        name: 'Бумага A4',
        sourceId: 's1',
        sourceName: 'Офис',
        currency: 'GBP',
        unit: 'шт.',
        url: null,
        current: { price: '10', quantity: 5, availability: 'in_stock', observedAt: '2026-12-03' },
        history: [],
    },
];

describe('product filtering', () => {
    it('combines name, source, range and currency filters without mutating data', () => {
        const result = filterProducts(products, {
            ...filters,
            query: ' БУМАГА ',
            source: 's1',
            min: '150',
            currency: 'RUB',
        });
        expect(result.map((item) => item.id)).toEqual(['1']);
        expect(products[0].current.quantity).toBeNull();
    });

    it('distinguishes unknown availability from no stock', () => {
        expect(
            filterProducts(products, { ...filters, availability: 'unknown' }).map((item) => item.id),
        ).toEqual(['1']);
        expect(
            filterProducts(products, { ...filters, availability: 'out_of_stock' }).map((item) => item.id),
        ).toEqual(['2']);
    });

    it('sorts prices within currency groups without conversion', () => {
        expect(filterProducts(products, filters).map((item) => item.id)).toEqual(['3', '2', '1']);
        expect(filterProducts(products, { ...filters, sort: 'date-desc' }).map((item) => item.id)).toEqual([
            '3',
            '2',
            '1',
        ]);
    });
});
