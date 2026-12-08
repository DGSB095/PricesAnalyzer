import { useState } from 'react';
import {
    CartesianGrid,
    Legend,
    Line,
    LineChart,
    ReferenceLine,
    ResponsiveContainer,
    Tooltip,
    XAxis,
    YAxis,
} from 'recharts';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import type { Forecast, Product } from '../../types';
import { money } from '../../utils/format';
import { ErrorMessage, Loading } from '../ui/Common';

const methods: Record<string, [string, string]> = {
    naive: ['Наивный прогноз', 'Последняя цена переносится на будущие даты.'],
    moving_average: ['Скользящее среднее', 'Прогноз равен среднему последних наблюдений.'],
    weighted_moving_average: ['Взвешенное среднее', 'Недавние наблюдения получают больший вес.'],
    linear_regression: ['Линейная регрессия', 'Тренд аппроксимируется прямой по календарным дням.'],
    exponential_smoothing: [
        'Экспоненциальное сглаживание',
        'Цены последовательно обновляют сглаженный уровень.',
    ],
    holt: ['Метод Холта', 'Учитываются сглаженный уровень и дневной тренд.'],
};
const colors = ['#0891b2', '#db2777', '#65a30d', '#d97706', '#2563eb', '#dc2626'];
const day = 86400000;
const curveName = (id: string) => methods[id]?.[0] ?? 'Исторические цены';
const formatDate = (time: number) =>
    new Date(time).toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', timeZone: 'UTC' });

function ForecastGraph({ result }: { result: Forecast }) {
    const [hidden, setHidden] = useState<string[]>([]);
    const rows = new Map<number, Record<string, number | null>>();
    function append(date: string, key: string, price: string) {
        const time = Date.parse(date);
        if (!Number.isFinite(time) || !Number.isFinite(Number(price))) return;
        const row = rows.get(time) ?? { time, history: null };
        row[key] = Number(price);
        rows.set(time, row);
    }
    let previous: number | undefined;
    result.history.forEach((point) => {
        const time = Date.parse(point.date);
        if (previous !== undefined && time - previous > day) {
            rows.set(previous + day, { time: previous + day, history: null });
        }
        append(point.date, 'history', point.price);
        previous = time;
    });
    result.forecasts.forEach((entry) =>
        entry.forecast.forEach((point) => append(point.date, entry.method, point.price)),
    );
    if (!result.forecasts.length) return null;
    return (
        <>
            <div className="actions panel-body" aria-label="Линии прогноза">
                {result.forecasts.map((entry) => (
                    <label key={entry.method}>
                        <input
                            type="checkbox"
                            checked={!hidden.includes(entry.method)}
                            onChange={() =>
                                setHidden((items) =>
                                    items.includes(entry.method)
                                        ? items.filter((id) => id !== entry.method)
                                        : [...items, entry.method],
                                )
                            }
                        />
                        {curveName(entry.method)}
                    </label>
                ))}
            </div>
            <div className="price-chart" role="img" aria-label="История и прогноз цены">
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                    <LineChart
                        data={[...rows.values()].sort((a, b) => Number(a.time) - Number(b.time))}
                        margin={{ top: 16, right: 24, left: 12, bottom: 8 }}
                    >
                        <CartesianGrid stroke="var(--border)" vertical={false} />
                        <XAxis
                            dataKey="time"
                            type="number"
                            domain={['dataMin', 'dataMax']}
                            tickFormatter={formatDate}
                            minTickGap={45}
                        />
                        <YAxis
                            width={110}
                            domain={['auto', 'auto']}
                            tickFormatter={(value: number) => money(value, result.currency)}
                        />
                        <Tooltip
                            labelFormatter={(label) => formatDate(Number(label))}
                            formatter={(value) => money(Number(value), result.currency)}
                        />
                        <Legend />
                        {previous !== undefined && (
                            <ReferenceLine
                                x={previous}
                                stroke="var(--text-secondary)"
                                strokeDasharray="2 3"
                            />
                        )}
                        <Line
                            dataKey="history"
                            name="Исторические цены"
                            stroke="var(--accent)"
                            dot={{ r: 2 }}
                            connectNulls={false}
                            isAnimationActive={false}
                        />
                        {result.forecasts.map((entry, index) => (
                            <Line
                                key={entry.method}
                                dataKey={entry.method}
                                name={curveName(entry.method)}
                                stroke={colors[index % colors.length]}
                                hide={hidden.includes(entry.method)}
                                strokeWidth={2}
                                strokeDasharray="6 4"
                                dot={false}
                                connectNulls={false}
                                isAnimationActive={false}
                            />
                        ))}
                    </LineChart>
                </ResponsiveContainer>
            </div>
        </>
    );
}

export function ForecastPanel({ product }: { product: Product }) {
    const [method, setMethod] = useState('auto');
    const [horizon, setHorizon] = useState('7');
    const [window, setWindow] = useState('7');
    const [query, setQuery] = useState<URLSearchParams | null>(null);
    const state = useData(() => (query ? api.forecast(product.id, query) : Promise.resolve(null)), 0, query);
    const result = state.data;
    return (
        <section className="panel">
            <div className="panel-heading">
                <h2>Прогноз цены</h2>
            </div>
            <form
                className="panel-body actions"
                onSubmit={(event) => {
                    event.preventDefault();
                    const params = new URLSearchParams({ method, horizon, window });
                    if (product.currency) params.set('currency', product.currency);
                    if (product.unit) params.set('unit', product.unit);
                    setQuery(params);
                }}
            >
                <label className="field">
                    <span>Метод</span>
                    <select value={method} onChange={(event) => setMethod(event.target.value)}>
                        <option value="auto">Автоматический выбор</option>
                        <option value="all">Сравнить методы</option>
                        {Object.entries(methods).map(([id, [label]]) => (
                            <option value={id} key={id}>
                                {label}
                            </option>
                        ))}
                    </select>
                </label>
                <label className="field">
                    <span>Горизонт</span>
                    <select value={horizon} onChange={(event) => setHorizon(event.target.value)}>
                        {[7, 14, 30].map((days) => (
                            <option key={days} value={days}>
                                {days} дней
                            </option>
                        ))}
                    </select>
                </label>
                <label className="field">
                    <span>Размер окна</span>
                    <input
                        type="number"
                        min="1"
                        max="30"
                        required
                        value={window}
                        onChange={(event) => setWindow(event.target.value)}
                    />
                </label>
                <button type="submit" className="primary" disabled={!!query && state.isLoading}>
                    Рассчитать прогноз
                </button>
            </form>
            {methods[method] && <p className="panel-body muted">{methods[method][1]}</p>}
            {query && state.isLoading && <Loading />}
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {result && !state.isLoading && (
                <>
                    <div className="panel-body">
                        {result.message && (
                            <p className="notice">
                                {result.message.includes('stale')
                                    ? 'Последнее наблюдение устарело. Обновите цены.'
                                    : 'Для выбранного метода или горизонта недостаточно сопоставимой истории.'}
                            </p>
                        )}
                        {result.method && (
                            <p>
                                Выбранная линия — <strong>{curveName(result.method)}</strong>.{' '}
                                {result.selection_reason?.includes('1%')
                                    ? 'Сравнение по MAE на одинаковых хронологических срезах. Если разница не превышает 1%, выбирается более простой метод.'
                                    : result.selection_reason
                                      ? 'Недостаточно проверочных срезов. Использован базовый метод.'
                                      : ''}
                            </p>
                        )}
                        {result.warnings.length > 0 && (
                            <p className="muted">
                                В ряду есть пропуски или недостаточно данных для оценки ошибки.
                            </p>
                        )}
                        {Object.keys(result.unavailable_methods).length > 0 && (
                            <p className="muted">
                                Недоступны:{' '}
                                {Object.keys(result.unavailable_methods).map(curveName).join(', ')}.
                            </p>
                        )}
                    </div>
                    <ForecastGraph key={query?.toString()} result={result} />
                    {result.forecasts.length > 0 && (
                        <div className="table-scroll">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Метод</th>
                                        <th>Горизонт и параметры</th>
                                        <th>MAE</th>
                                        <th>MSE</th>
                                        <th>RMSE</th>
                                        <th>MAPE, %</th>
                                        <th>SMAPE, %</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {result.forecasts.map((entry) => (
                                        <tr key={entry.method}>
                                            <td>
                                                {curveName(entry.method)}
                                                <div className="muted small">
                                                    {methods[entry.method]?.[1]}
                                                </div>
                                                {entry.limitations.length > 0 && (
                                                    <div className="muted small">
                                                        Отрицательный прогноз ограничен нулём.
                                                    </div>
                                                )}
                                            </td>
                                            <td>
                                                {entry.horizon} дней
                                                <div className="muted small">
                                                    {Object.entries(entry.parameters)
                                                        .filter(
                                                            ([name]) =>
                                                                !['origin', 'clamped', 'weights'].includes(
                                                                    name,
                                                                ),
                                                        )
                                                        .map(
                                                            ([name, value]) =>
                                                                `${({ window: 'окно', slope_per_day: 'тренд в день', intercept: 'начальный уровень' } as Record<string, string>)[name] ?? name} = ${typeof value === 'number' ? Number(value.toPrecision(5)) : value}`,
                                                        )
                                                        .join(', ') || 'Без параметров'}
                                                </div>
                                            </td>
                                            {(['mae', 'mse', 'rmse', 'mape', 'smape'] as const).map(
                                                (metric) => (
                                                    <td key={metric}>
                                                        {entry.metrics?.[metric]?.toFixed(3) ?? '—'}
                                                    </td>
                                                ),
                                            )}
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </>
            )}
        </section>
    );
}
