import { demoApi } from './demo';
import { httpApi } from './http';

export const isDemo = import.meta.env.VITE_DATA_MODE !== 'api';
export const api = isDemo ? demoApi : httpApi;
