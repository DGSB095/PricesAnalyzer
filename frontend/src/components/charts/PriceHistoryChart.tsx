import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { Observation } from '../../types';
import { money } from '../../utils/format';
import { EmptyState } from '../ui/Common';
import './PriceHistoryChart.css';

function chartDate(value: number) {
    return new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'short' }).format(new Date(value));
}

export function PriceHistoryChart({ history, currency }: { history: Observation[]; currency: string }) {
    if (history.length < 2) {
        return (
            <EmptyState title="Недостаточно наблюдений">
                <p>Для графика нужны как минимум две цены за выбранный период.</p>
            </EmptyState>
        );
    }
    const points = history.map((item) => ({
        time: new Date(item.observedAt).getTime(),
        price: Number(item.price),
    }));
    return (
        <div
            className="price-chart"
            role="img"
            aria-label={`История цены, ${history.length} наблюдений, ${currency}`}
        >
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <LineChart
                    data={points}
                    margin={{ top: 16, right: 24, bottom: 8, left: 16 }}
                    accessibilityLayer
                >
                    <CartesianGrid stroke="var(--border)" vertical={false} strokeDasharray="3 4" />
                    <XAxis
                        dataKey="time"
                        type="number"
                        domain={['dataMin', 'dataMax']}
                        tickFormatter={chartDate}
                        tickLine={false}
                        axisLine={false}
                        minTickGap={45}
                        tick={{ fill: 'var(--text-secondary)', fontSize: 12 }}
                    />
                    <YAxis
                        width={100}
                        domain={['auto', 'auto']}
                        tickFormatter={(value: number) => money(value, currency)}
                        tickLine={false}
                        axisLine={false}
                        tick={{ fill: 'var(--text-secondary)', fontSize: 12 }}
                    />
                    <Tooltip
                        content={({ active, payload, label }) => {
                            if (!active || !payload?.length) {
                                return null;
                            }
                            return (
                                <div className="chart-tooltip">
                                    <div className="muted small">{chartDate(Number(label))}</div>
                                    <strong>{money(Number(payload[0].value), currency)}</strong>
                                </div>
                            );
                        }}
                    />
                    <Line
                        type="linear"
                        dataKey="price"
                        stroke="var(--accent)"
                        strokeWidth={2}
                        dot={false}
                        activeDot={{ r: 4 }}
                        isAnimationActive={false}
                    />
                </LineChart>
            </ResponsiveContainer>
        </div>
    );
}

export function PeriodSelect({ value, onChange }: { value: number; onChange: (days: number) => void }) {
    return (
        <div className="period-select" role="group" aria-label="Период наблюдений">
            {[7, 30, 90].map((days) => (
                <button key={days} aria-pressed={value === days} onClick={() => onChange(days)}>
                    {days} дней
                </button>
            ))}
        </div>
    );
}
