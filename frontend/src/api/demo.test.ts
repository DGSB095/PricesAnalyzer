import { beforeEach, describe, expect, it, vi } from 'vitest';
import { demoApi } from './demo';

beforeEach(() => {
    const storage = new Map<string, string>();
    vi.stubGlobal('localStorage', {
        getItem: (key: string) => storage.get(key) ?? null,
        setItem: (key: string, value: string) => storage.set(key, value),
    });
});

describe('demo source lifecycle', () => {
    it('persists creation, rejects duplicate URLs, edits, runs and deletes a source', async () => {
        const source = await demoApi.createSource({ name: 'Тест', url: 'https://example.com/catalog' });
        expect((await demoApi.getSources()).some((item) => item.id === source.id)).toBe(true);
        await expect(demoApi.createSource({ name: 'Дубликат', url: source.url })).rejects.toThrow(
            'уже добавлен',
        );
        await demoApi.updateSource(source.id, { name: 'Новое название', url: source.url });
        const run = await demoApi.startRun(source.id);
        expect(run.sourceName).toBe('Новое название');
        expect(run.productCount).toBe(0);
        expect(run.message).toContain('не запрашивался');
        await demoApi.deleteSource(source.id);
        expect((await demoApi.getSources()).some((item) => item.id === source.id)).toBe(false);
        expect((await demoApi.getRuns()).some((item) => item.id === run.id)).toBe(true);
    });
});
