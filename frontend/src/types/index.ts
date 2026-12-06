export type SourceStatus = 'pending' | 'running' | 'success' | 'error' | 'disabled';

export interface Source {
    id: string;
    name: string;
    url: string;
    status: SourceStatus;
    productCount: number;
    updatedAt: string | null;
}

export interface SourceInput {
    name: string;
    url: string;
}

export interface Observation {
    observedAt: string;
    price: string;
    quantity: number | null;
    availability: 'in_stock' | 'out_of_stock' | null;
}

// A row represents one supplier offer, not an automatically matched product.
export interface Product {
    id: string;
    name: string;
    sourceId: string;
    sourceName: string;
    url: string | null;
    currency: string;
    unit: string;
    current: Observation;
    history: Observation[];
}

export interface Run {
    id: string;
    sourceId: string;
    sourceName: string;
    startedAt: string;
    status: SourceStatus;
    durationSeconds: number | null;
    productCount: number;
    errorCount: number;
    message: string | null;
    details: string | null;
}

export interface DataApi {
    getSources(): Promise<Source[]>;
    createSource(input: SourceInput): Promise<Source>;
    updateSource(id: string, input: SourceInput): Promise<Source>;
    deleteSource(id: string): Promise<void>;
    startRun(id: string): Promise<Run>;
    getProducts(): Promise<Product[]>;
    getRuns(): Promise<Run[]>;
}
