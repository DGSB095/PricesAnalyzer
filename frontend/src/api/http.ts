import type {
    Product,
    Run,
    Source,
    SourceInput,
    OverviewData,
    SystemState,
    Watch,
    WatchInput,
    WatchCheck,
    SearchInput,
    SearchResult,
    AnalyticsData,
    Forecast,
    Recommendation,
    Comparison,
} from '../types';
import { request } from './client';
import { isProduct, isRun, isSource, validate, validateList } from './validation';

const id = encodeURIComponent;
const offerPath = (key: string) => `/offers/${id(key)}`;
const watchPath = (key: string) => `/watchlist/${id(key)}`;
const sourcePath = (key: string) => `/sources/${id(key)}`;

function send<T>(path: string, method: 'POST' | 'PUT' | 'PATCH', input: unknown) {
    return request<T>(path, { method, body: JSON.stringify(input) });
}

async function pagedOffers() {
    const offers: Product[] = [];
    const size = 200;
    for (let offset = 0; ; offset += size) {
        const batch = validateList(await request(`/offers?limit=${size}&offset=${offset}`), isProduct);
        offers.push(...batch);
        if (batch.length < size) return offers;
    }
}

export const httpApi = {
    getSources: async () => validateList(await request('/sources'), isSource),
    getSource: async (key: string) => validate(await request(sourcePath(key)), isSource),
    createSource: (input: SourceInput) => send<Source>('/sources', 'POST', input),
    updateSource: (key: string, input: SourceInput) => send<Source>(sourcePath(key), 'PATCH', input),
    deleteSource: (key: string) => request<void>(sourcePath(key), { method: 'DELETE' }),
    startRun: (key: string) => request<Run>(`${sourcePath(key)}/runs`, { method: 'POST' }),
    getProducts: pagedOffers,
    getProduct: async (key: string) => {
        const [item, history] = await Promise.all([
            request(offerPath(key)),
            request<Product['history']>(`${offerPath(key)}/history`),
        ]);
        return { ...validate(item, isProduct), history };
    },
    getRuns: async (source?: string) =>
        validateList(await request(source ? `/runs?source_id=${id(source)}` : '/runs'), isRun),
    getRun: async (key: string) => validate(await request(`/runs/${id(key)}`), isRun),
    overview: () => request<OverviewData>('/overview'),
    health: () => request<SystemState>('/health'),
    analytics: (key: string, query: URLSearchParams) =>
        request<AnalyticsData>(`${offerPath(key)}/analytics?${query}`),
    forecast: (key: string, query: URLSearchParams) =>
        request<Forecast>(`${offerPath(key)}/forecast?${query}`),
    recommendations: (key: string, query = new URLSearchParams()) =>
        request<Recommendation[]>(`${offerPath(key)}/recommendations?${query}`),
    comparison: (key: string) => request<Comparison>(`/products/${id(key)}/comparison`),
    watches: () => request<Watch[]>('/watchlist'),
    addWatch: (input: WatchInput) => send<Watch>('/watchlist', 'POST', input),
    updateWatch: (key: string, input: WatchInput) => send<Watch>(watchPath(key), 'PUT', input),
    deleteWatch: (key: string) => request<void>(watchPath(key), { method: 'DELETE' }),
    checkWatch: (key: string) => request<Watch>(`${watchPath(key)}/check`, { method: 'POST' }),
    watchHistory: (key: string) => request<WatchCheck[]>(`${watchPath(key)}/history`),
    search: (input: SearchInput) => send<SearchResult>('/searches', 'POST', input),
    searchStatus: (key: string) => request<SearchResult>(`/searches/${id(key)}`),
};
