import { afterEach, describe, expect, it, vi } from 'vitest';
import { request } from './client';

afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
});

function prepare() {
    vi.stubEnv('VITE_API_URL', 'https://api.example.com/api/');
    vi.stubGlobal('window', globalThis);
}

describe('HTTP client', () => {
    it('uses the configured base URL and serializes request options', async () => {
        prepare();
        const fetchMock = vi.fn().mockResolvedValue(
            new Response('{"id":"1"}', {
                headers: { 'Content-Type': 'application/json' },
            }),
        );
        vi.stubGlobal('fetch', fetchMock);
        expect(await request('/sources', { method: 'POST', body: '{}' })).toEqual({ id: '1' });
        expect(fetchMock).toHaveBeenCalledWith(
            'https://api.example.com/api/sources',
            expect.objectContaining({ method: 'POST' }),
        );
    });

    it('does not replace server and connection errors with demo data', async () => {
        prepare();
        vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 500 })));
        await expect(request('/products')).rejects.toThrow('HTTP 500');
        vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
        await expect(request('/products')).rejects.toThrow('Проверьте соединение');
    });

    it('handles empty delete responses and rejects HTML fallback', async () => {
        prepare();
        vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
        expect(await request('/sources/1', { method: 'DELETE' })).toBeUndefined();
        vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html></html>')));
        await expect(request('/sources')).rejects.toThrow('неожиданный ответ');
    });
});
