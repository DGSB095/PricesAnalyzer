export function money(value: string | number | null | undefined, currency: string | null = null) {
    if (value == null) return '—';
    const text =
        typeof value === 'number' && Number.isFinite(value)
            ? value.toLocaleString('en-US', { useGrouping: false, maximumFractionDigits: 8 })
            : String(value);
    if (!/^-?\d+(?:\.\d+)?$/.test(text)) return '—';
    const [integer, fraction] = text.split('.');
    const amount = integer.replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0') + (fraction ? `,${fraction}` : '');
    return currency ? `${amount} ${currency}` : amount;
}

export function dateTime(value: string | null) {
    if (!value || !Number.isFinite(Date.parse(value))) {
        return 'Ещё не обновлялся';
    }
    return new Intl.DateTimeFormat('ru-RU', {
        day: '2-digit',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
    }).format(new Date(value));
}

export function availability(value: string | null) {
    if (value === 'in_stock') return 'В наличии';
    if (value === 'out_of_stock') return 'Нет в наличии';
    return 'Не указано';
}

export function compareAmounts(a: string, b: string) {
    const [wholeA = '', fractionA = ''] = a.split('.');
    const [wholeB = '', fractionB = ''] = b.split('.');
    const integerA = wholeA.replace(/^0+/, '');
    const integerB = wholeB.replace(/^0+/, '');
    const scale = Math.max(fractionA.length, fractionB.length);
    return (
        integerA.length - integerB.length ||
        integerA.localeCompare(integerB) ||
        fractionA.padEnd(scale, '0').localeCompare(fractionB.padEnd(scale, '0'))
    );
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
