import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => ({
    plugins: [react()],
    server: {
        proxy: {
            '/api': loadEnv(mode, process.cwd(), 'VITE_').VITE_GO_ORIGIN || 'http://127.0.0.1:8080',
        },
    },
    build: {
        rollupOptions: {
            output: {
                manualChunks: {
                    charts: ['recharts'],
                },
            },
        },
    },
}));
