export class ApiError extends Error {
    constructor(
        message: string,
        public readonly status?: number,
    ) {
        super(message);
        this.name = 'ApiError';
    }
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const baseUrl = '/api';

    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 15000);

    try {
        const response = await fetch(`${baseUrl}${path}`, {
            ...options,
            signal: controller.signal,
            headers: {
                Accept: 'application/json',
                ...(options.body ? { 'Content-Type': 'application/json' } : {}),
                ...options.headers,
            },
        });

        if (!response.ok) {
            const body = await response.json().catch(() => null);
            const messages: Record<number, string> = {
                404: 'Запись или маршрут API не найден. Обновите данные.',
                409: 'Действие конфликтует с текущим состоянием. Обновите данные.',
                422: 'Сервер отклонил данные. Проверьте поля формы.',
                429: 'Слишком много запросов. Повторите попытку позже.',
            };
            throw new ApiError(
                (typeof body?.code === 'string' && typeof body?.detail === 'string' && body.detail) ||
                    messages[response.status] ||
                    `Сервер не смог выполнить запрос (HTTP ${response.status}).`,
                response.status,
            );
        }

        if (response.status === 204) {
            return undefined as T;
        }

        if (!response.headers.get('content-type')?.includes('application/json')) {
            throw new ApiError('API вернул неожиданный ответ. Проверьте адрес сервера.');
        }

        return (await response.json()) as T;
    } catch (error) {
        if (error instanceof ApiError) {
            throw error;
        }
        if (controller.signal.aborted) {
            throw new ApiError(
                'Сервер не ответил за 15 секунд. Проверьте результат перед повторной отправкой.',
            );
        }
        throw new ApiError('Не удалось получить данные. Проверьте соединение и доступность API.');
    } finally {
        window.clearTimeout(timeout);
    }
}
