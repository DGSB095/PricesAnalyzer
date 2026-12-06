import type { DataApi } from '../types';
import { request } from './client';
import { isProduct, isRun, isSource, validate, validateList } from './validation';

// Proposed adapter only. These endpoints do not exist in the current Python CLI.
export const httpApi: DataApi = {
    getSources: async () => validateList(await request('/sources'), isSource),
    createSource: async (input) =>
        validate(
            await request('/sources', {
                method: 'POST',
                body: JSON.stringify(input),
            }),
            isSource,
        ),
    updateSource: async (id, input) =>
        validate(
            await request(`/sources/${encodeURIComponent(id)}`, {
                method: 'PATCH',
                body: JSON.stringify(input),
            }),
            isSource,
        ),
    deleteSource: (id) => request<void>(`/sources/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    startRun: async (id) =>
        validate(await request(`/sources/${encodeURIComponent(id)}/runs`, { method: 'POST' }), isRun),
    getProducts: async () => validateList(await request('/products'), isProduct),
    getRuns: async () => validateList(await request('/runs'), isRun),
};
