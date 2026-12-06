import type { DataApi, Observation, Product, Run, Source, SourceInput } from '../types';

const storageKey = 'prices-analyzer-demo-v1';

interface DemoData {
    sources: Source[];
    products: Product[];
    runs: Run[];
}

function createSeed(): DemoData {
    const now = new Date();
    const sources: Source[] = [
        {
            id: 'office',
            name: 'Офис Маркет',
            url: 'https://office.example.com/catalog',
            status: 'success',
            productCount: 3,
            updatedAt: now.toISOString(),
        },
        {
            id: 'supply',
            name: 'Снабжение Плюс',
            url: 'https://supply.example.com/catalog',
            status: 'success',
            productCount: 2,
            updatedAt: now.toISOString(),
        },
        {
            id: 'reserve',
            name: 'Оптовый каталог',
            url: 'https://wholesale.example.com/catalog',
            status: 'pending',
            productCount: 0,
            updatedAt: null,
        },
    ];
    const offers = [
        { name: 'Бумага офисная A4, 500 листов', source: sources[0], price: 349, quantity: 240 },
        { name: 'Картридж лазерный, чёрный', source: sources[0], price: 2850, quantity: 32 },
        { name: 'Папка-регистратор, 75 мм', source: sources[0], price: 189, quantity: null },
        { name: 'Бумага офисная A3, 500 листов', source: sources[1], price: 790, quantity: 85 },
        { name: 'Ручка шариковая, набор 10 шт.', source: sources[1], price: 215, quantity: 0 },
    ];
    const products = offers.map((offer, index): Product => {
        const history: Observation[] = Array.from({ length: 14 }, (_, day) => {
            const date = new Date(now);
            date.setDate(date.getDate() - (13 - day) * 2);
            const price = offer.price + (13 - day) * (index + 2) + Math.sin(day * 1.4) * 8;
            return {
                observedAt: date.toISOString(),
                price: day === 13 ? String(offer.price) : price.toFixed(2),
                quantity: offer.quantity,
                availability: offer.quantity === 0 ? 'out_of_stock' : 'in_stock',
            };
        });
        return {
            id: `demo-offer-${index + 1}`,
            name: offer.name,
            sourceId: offer.source.id,
            sourceName: offer.source.name,
            url: null,
            currency: 'RUB',
            unit: 'шт.',
            current: history[history.length - 1],
            history,
        };
    });
    return {
        sources,
        products,
        runs: sources.slice(0, 2).map((source): Run => ({
            id: `seed-${source.id}`,
            sourceId: source.id,
            sourceName: source.name,
            startedAt: now.toISOString(),
            status: 'success',
            durationSeconds: 12,
            productCount: source.productCount,
            errorCount: 0,
            message: 'Учебный запуск. Данные созданы локально, сайт не запрашивался.',
            details: null,
        })),
    };
}

function readData(): DemoData {
    const saved = localStorage.getItem(storageKey);
    if (saved) {
        try {
            const data = JSON.parse(saved) as DemoData;
            if (Array.isArray(data.sources) && Array.isArray(data.products) && Array.isArray(data.runs)) {
                return data;
            }
        } catch {
            throw new Error('Демонстрационные данные повреждены. Очистите данные сайта в браузере.');
        }
        throw new Error('Формат демонстрационных данных не поддерживается. Очистите данные сайта.');
    }
    const data = createSeed();
    saveData(data);
    return data;
}

function saveData(data: DemoData) {
    try {
        localStorage.setItem(storageKey, JSON.stringify(data));
    } catch {
        throw new Error('Не удалось сохранить демоданные. Разрешите локальное хранилище браузера.');
    }
}

function findSource(data: DemoData, id: string): Source {
    const source = data.sources.find((item) => item.id === id);
    if (!source) {
        throw new Error('Источник уже удалён. Обновите список.');
    }
    return source;
}

function ensureUnique(data: DemoData, input: SourceInput, id?: string) {
    if (data.sources.some((source) => source.url === input.url && source.id !== id)) {
        throw new Error('Источник с таким URL уже добавлен.');
    }
}

export const demoApi: DataApi = {
    async getSources() {
        return readData().sources;
    },
    async getProducts() {
        return readData().products;
    },
    async getRuns() {
        return readData().runs;
    },
    async createSource(input) {
        const data = readData();
        ensureUnique(data, input);
        const source: Source = {
            ...input,
            id: crypto.randomUUID(),
            status: 'pending',
            productCount: 0,
            updatedAt: null,
        };
        data.sources.push(source);
        saveData(data);
        return source;
    },
    async updateSource(id, input) {
        const data = readData();
        ensureUnique(data, input, id);
        const source = findSource(data, id);
        Object.assign(source, input);
        data.products
            .filter((product) => product.sourceId === id)
            .forEach((product) => {
                product.sourceName = input.name;
            });
        saveData(data);
        return source;
    },
    async deleteSource(id) {
        const data = readData();
        findSource(data, id);
        data.sources = data.sources.filter((source) => source.id !== id);
        data.products = data.products.filter((product) => product.sourceId !== id);
        saveData(data);
    },
    async startRun(id) {
        const data = readData();
        const source = findSource(data, id);
        if (source.status === 'disabled' || source.status === 'running') {
            throw new Error('Запуск для этого источника сейчас недоступен.');
        }
        const now = new Date().toISOString();
        const run: Run = {
            id: crypto.randomUUID(),
            sourceId: id,
            sourceName: source.name,
            startedAt: now,
            status: 'success',
            durationSeconds: 0,
            productCount: source.productCount,
            errorCount: 0,
            message: 'Демонстрация завершена. Внешний сайт не запрашивался; новые товары не создавались.',
            details: null,
        };
        source.status = 'success';
        source.updatedAt = now;
        data.runs.unshift(run);
        saveData(data);
        return run;
    },
};
