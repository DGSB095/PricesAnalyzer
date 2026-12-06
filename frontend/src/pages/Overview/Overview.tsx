import { Link } from 'react-router-dom';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import { AddSourceButton, ErrorMessage, Loading, PageHeader, Stat, Status } from '../../components/ui/Common';
import { ProductAnalysis } from '../../components/charts/ProductAnalysis';
import { ProductTable } from '../../components/tables/ProductTable';
import { dateTime } from '../../utils/format';
import './Overview.css';

export function Overview() {
    const state = useData(async () => {
        const [sources, products, runs] = await Promise.all([
            api.getSources(),
            api.getProducts(),
            api.getRuns(),
        ]);
        return { sources, products, runs };
    });
    const recent = [...(state.data?.products || [])].sort((left, right) =>
        right.current.observedAt.localeCompare(left.current.observedAt),
    );
    const updatedAt = state.data?.sources
        .map((source) => source.updatedAt)
        .filter((value): value is string => !!value)
        .sort()
        .at(-1);

    return (
        <>
            <PageHeader
                title="Обзор"
                description="Источники, предложения и изменения цен — всё под контролем."
            >
                <AddSourceButton />
            </PageHeader>
            {state.isLoading && <Loading />}
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {state.data && !state.isLoading && (
                <>
                    <div className="stats">
                        <Stat
                            label="Подключено источников"
                            value={state.data.sources.length}
                            note="Каталоги поставщиков"
                        />
                        <Stat
                            label="Собрано предложений"
                            value={state.data.products.length}
                            note="Актуальные наблюдения"
                        />
                        <Stat
                            label="Успешные запуски"
                            value={state.data.runs.filter((run) => run.status === 'success').length}
                            note="За всю историю"
                        />
                        <Stat
                            label="Последнее обновление"
                            value={
                                <time dateTime={updatedAt}>
                                    {updatedAt ? dateTime(updatedAt) : 'Ещё не было'}
                                </time>
                            }
                            note="По данным источников"
                        />
                    </div>
                    <ProductAnalysis products={state.data.products} />
                    <section className="panel">
                        <div className="panel-heading">
                            <h2>Последние предложения</h2>
                            <Link to="/products">Весь каталог</Link>
                        </div>
                        <ProductTable products={recent.slice(0, 5)} />
                    </section>
                    {state.data.sources.length > 0 && (
                        <section className="source-summary">
                            <div className="summary-heading">
                                <h2>Источники</h2>
                                <Link to="/sources">Управление источниками</Link>
                            </div>
                            <div className="source-list">
                                {state.data.sources.slice(0, 4).map((source) => (
                                    <Link
                                        to={`/sources/${encodeURIComponent(source.id)}`}
                                        className="source-item"
                                        key={source.id}
                                    >
                                        <span>{source.name}</span>
                                        <Status value={source.status} />
                                    </Link>
                                ))}
                            </div>
                        </section>
                    )}
                </>
            )}
        </>
    );
}
