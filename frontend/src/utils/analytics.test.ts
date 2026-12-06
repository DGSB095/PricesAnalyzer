import { describe, expect, it } from 'vitest';
import { observationsInPeriod, priceStatistics } from './analytics';
import type { Observation } from '../types';

const observation = (date: string, price: string): Observation => ({
    observedAt: date,
    price,
    quantity: null,
    availability: null,
});

describe('price analysis', () => {
    it('filters a period against current time, excludes future data, and sorts observations', () => {
        const history = [
            observation('2026-12-03T00:00:00Z', '120'),
            observation('2026-11-01T00:00:00Z', '90'),
            observation('2026-12-02T00:00:00Z', '100'),
            observation('2026-12-05T00:00:00Z', '130'),
        ];
        const result = observationsInPeriod(history, 7, Date.parse('2026-12-04T00:00:00Z'));
        expect(result.map((item) => item.price)).toEqual(['100', '120']);
        expect(priceStatistics(result)).toEqual({ min: 100, max: 120, average: 110, change: 20 });
    });

    it('does not fabricate statistics or divide by zero', () => {
        expect(priceStatistics([])).toBeNull();
        expect(priceStatistics([observation('2026-12-01', '100')])?.change).toBeNull();
        expect(
            priceStatistics([observation('2026-12-01', '0'), observation('2026-12-02', '10')])?.change,
        ).toBeNull();
    });
});
