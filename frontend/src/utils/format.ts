export function money(value: string | number, currency = 'RUB') {
    return new Intl.NumberFormat('ru-RU', {
        style: 'currency',
        currency,
        maximumFractionDigits: 2,
    }).format(Number(value));
}

export function dateTime(value: string | null) {
    if (!value) {
        return 'Ещё не обновлялся';
    }
    return new Intl.DateTimeFormat('ru-RU', {
        day: '2-digit',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
    }).format(new Date(value));
}

export function safeUrl(value: string | null): string | undefined {
    try {
        const url = new URL(value || '');
        if (['http:', 'https:'].includes(url.protocol) && !url.username && !url.password) {
            return url.href;
        }
    } catch {
        /* Missing and invalid URLs are displayed as plain text. */
    }
    return undefined;
}
