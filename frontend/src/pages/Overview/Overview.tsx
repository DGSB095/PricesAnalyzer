import { Link } from 'react-router-dom';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import {
    AddSourceButton,
    EmptyState,
    ErrorMessage,
    Loading,
    PageHeader,
    Stat,
    Status,
} from '../../components/ui/Common';
import { ProductAnalysis } from '../../components/charts/ProductAnalysis';
import { ProductTable } from '../../components/tables/ProductTable';
import { dateTime, money } from '../../utils/format';
import './Overview.css';

export function Overview() {
    const state = useData(api.overview, 10000);
    const system = useData(api.health, 15000);
    const data = state.data;
    const health = system.data;
    return (
        <>
            <PageHeader title="Обзор" description="Источники, предложения и изменения цен.">
                <AddSourceButton />
            </PageHeader>
            {state.isLoading && !data && <Loading />}
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {health && (
                <div className="notice" role="status">
                    {health.python && health.sqlite
                        ? 'Сохранённые данные доступны.'
                        : 'Сервис данных недоступен.'}{' '}
                    {health.ollama && health.qwen
                        ? `Модель ${health.model} установлена.`
                        : 'Распознавание сейчас недоступно.'}{' '}
                    <Link to="/settings">Состояние компонентов</Link>
                </div>
            )}
            {data && (
                <>
                    <section className="stats">
                        <Stat
                            label="Источники"
                            value={data.sources}
                            note={`Активных: ${data.activeSources}`}
                        />
                        <Stat label="Логические товары" value={data.products} />
                        <Stat label="Предложения" value={data.offers} />
                        <Stat label="Активные цели мониторинга" value={data.watches} />
                        <Stat label="Последний успешный сбор" value={dateTime(data.updatedAt)} />
                    </section>
                    {!data.sources && (
                        <section className="panel">
                            <EmptyState title="Добавьте первый источник">
                                <AddSourceButton />
                            </EmptyState>
                        </section>
                    )}
                    {data.recentOffers.length > 0 && (
                        <>
                            <section className="panel">
                                <div className="panel-heading">
                                    <h2>Последние предложения</h2>
                                    <Link to="/products">Все товары</Link>
                                </div>
                                <ProductTable products={data.recentOffers} />
                            </section>
                            <ProductAnalysis products={data.recentOffers} />
                        </>
                    )}
                    <section className="panel panel-body">
                        <h2>Последние изменения цен</h2>
                        {data.priceChanges.length ? (
                            <ul>
                                {data.priceChanges.map((item) => (
                                    <li key={item.offer_id + item.observed_at}>
                                        <Link to={`/products/${item.offer_id}`}>
                                            {item.name ?? 'Без названия'}
                                        </Link>{' '}
                                        · {money(item.previous_price, item.currency)} →{' '}
                                        {money(item.price, item.currency)} · {dateTime(item.observed_at)}
                                    </li>
                                ))}
                            </ul>
                        ) : (
                            <p className="muted">Изменений цен пока нет.</p>
                        )}
                    </section>
                    <section className="panel panel-body">
                        <h2>Последние запуски</h2>
                        {data.recentRuns.length ? (
                            <ul>
                                {data.recentRuns.map((run) => (
                                    <li key={run.id}>
                                        <Link to={`/history/${run.id}`}>
                                            {run.sourceName} · {dateTime(run.startedAt)}
                                        </Link>{' '}
                                        <Status value={run.status} />
                                    </li>
                                ))}
                            </ul>
                        ) : (
                            <p className="muted">Запусков пока нет.</p>
                        )}
                    </section>
                </>
            )}
        </>
    );
}
