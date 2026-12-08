export type SourceStatus = 'pending' | 'running' | 'success' | 'partial' | 'error' | 'cancelled' | 'disabled';

export interface Source {
    id: string;
    name: string;
    url: string;
    status: SourceStatus;
    productCount: number;
    updatedAt: string | null;
    mode?: 'basic' | 'extended';
    isActive?: boolean;
}

export interface SourceInput {
    name: string;
    url: string;
    mode?: 'basic' | 'extended';
    isActive?: boolean;
}

export interface Observation {
    observedAt: string;
    price: string | null;
    quantity: string | number | null;
    availability: 'in_stock' | 'out_of_stock' | null;
    currency?: string | null;
    unit?: string | null;
}

// A row represents one supplier offer, not an automatically matched product.
export interface Product {
    id: string;
    name: string;
    sourceId: string;
    sourceName: string;
    url: string | null;
    currency: string | null;
    unit: string | null;
    productId?: string | null;
    article?: string | null;
    description?: string | null;
    manufacturer?: string | null;
    createdAt?: string;
    priceObservedAt?: string | null;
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
    finishedAt?: string | null;
    taskType?: 'parsing' | 'monitoring';
    stage?: string;
    pagesProcessed?: number;
    productsCreated?: number;
    productsUpdated?: number;
}

export interface OverviewData {
    sources: number;
    activeSources: number;
    products: number;
    offers: number;
    watches: number;
    updatedAt: string | null;
    recentOffers: Product[];
    recentRuns: Run[];
    priceChanges: {
        offer_id: string;
        observed_at: string;
        name: string | null;
        price: string;
        previous_price: string;
        currency: string | null;
    }[];
    demo: boolean;
}

export interface SystemState {
    go: boolean;
    python: boolean;
    sqlite: boolean;
    chromium: boolean;
    ollama: boolean;
    qwen: boolean;
    worker: boolean;
    scheduler: boolean;
    schedulerEnabled: boolean;
    model: string;
    demo: boolean;
    allowedHosts: string[] | null;
    maxPages: number;
    maxProducts: number;
}

export interface WatchInput {
    product_id?: string | null;
    offer_id?: string | null;
    target_price?: string | null;
    target_currency?: string | null;
    monitoring_interval: number;
    is_active: boolean;
}

export interface Watch extends Omit<WatchInput, 'is_active'> {
    id: string;
    is_active: 0 | 1;
    is_running: 0 | 1;
    next_check_at: string;
    last_checked_at: string | null;
    last_error: string | null;
    name?: string | null;
    price?: string | null;
    currency?: string | null;
    source_name?: string | null;
}

export interface WatchCheck {
    id: string;
    started_at: string;
    finished_at: string | null;
    error: string | null;
    runs: { id: string }[];
}

export interface SearchInput {
    name: string;
    article?: string;
    manufacturer?: string;
    description?: string;
    source_ids: string[];
    scan_if_empty: boolean;
}

export interface SearchResult {
    id: string;
    status: 'pending' | 'completed' | 'partial' | 'failed';
    results: {
        offer_id: string;
        offer: {
            name: string | null;
            article: string | null;
            price: string | null;
            currency: string | null;
            source_name: string;
            product_url: string | null;
        };
    }[];
    runs: { id: string }[];
    submission_errors: Record<string, string>;
}

export interface AnalyticsData {
    current_price: string | null;
    minimum: string | null;
    maximum: string | null;
    average: string | null;
    median: string | null;
    absolute_change: string | null;
    percentage_change: string | null;
    observation_count: number;
    volatility: string | null;
    history_days: number | null;
    currency: string | null;
    price_unit: string | null;
    message?: string | null;
}

export interface ForecastPoint {
    date: string;
    price: string;
}

export interface ForecastMethod {
    method: string;
    parameters: Record<string, boolean | string | number | number[]>;
    horizon: number;
    forecast: ForecastPoint[];
    metrics: {
        mae: number;
        mse: number;
        rmse: number;
        mape: number | null;
        smape: number;
        test_observations: number;
    } | null;
    limitations: string[];
}

export interface Forecast {
    currency: string | null;
    history: ForecastPoint[];
    forecast: ForecastPoint[];
    forecasts: ForecastMethod[];
    method?: string | null;
    unavailable_methods: Record<string, string>;
    selection_reason?: string | null;
    warnings: string[];
    message?: string | null;
}

export interface Recommendation {
    code: string;
    message: string;
}

export interface Comparison {
    offers: {
        id: string;
        name: string | null;
        source_name: string;
        price: string | null;
        currency: string | null;
        quantity: string | null;
    }[];
    comparable_groups: {
        currency: string;
        price_unit: string;
        lowest_unit_price_offer_id: string;
    }[];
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
