import { api } from '../../api';
import { useData } from '../../hooks/useData';
import { ErrorMessage, Loading, PageHeader } from '../../components/ui/Common';
import { ProductAnalysis } from '../../components/charts/ProductAnalysis';
import { useSearchParams } from 'react-router-dom';

export function Analytics() {
    const state = useData(api.getProducts);
    const [params] = useSearchParams();
    const initialId = params.get('offer') ?? '';
    return (
        <>
            <PageHeader
                title="Аналитика"
                description="Изучайте динамику цены выбранного товарного предложения."
            />
            {state.isLoading && <Loading />}
            {state.error && <ErrorMessage message={state.error} retry={state.reload} />}
            {state.data && (
                <ProductAnalysis key={initialId} products={state.data} initialId={initialId} showStatistics />
            )}
        </>
    );
}
