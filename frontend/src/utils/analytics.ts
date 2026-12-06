import type { Observation } from '../types';

export function observationsInPeriod(history: Observation[], days: number, now = Date.now()) {
    const start = now - days * 24 * 60 * 60 * 1000;
    return history
        .filter((item) => {
            const time = new Date(item.observedAt).getTime();
            return time >= start && time <= now && Number.isFinite(Number(item.price));
        })
        .sort((left, right) => left.observedAt.localeCompare(right.observedAt));
}

export function priceStatistics(history: Observation[]) {
    if (!history.length) {
        return null;
    }
    const prices = history.map((item) => Number(item.price));
    const first = prices[0];
    return {
        min: Math.min(...prices),
        max: Math.max(...prices),
        average: prices.reduce((sum, price) => sum + price, 0) / prices.length,
        change: prices.length > 1 && first !== 0 ? ((prices[prices.length - 1] - first) / first) * 100 : null,
    };
}
