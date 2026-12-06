import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../../api';
import { useData } from '../../hooks/useData';
import { EmptyState, ErrorMessage, Loading, PageHeader } from '../../components/ui/Common';
import { safeUrl } from '../../utils/format';
import type { Source } from '../../types';
import './AddSource.css';

function SourceForm({ source }: { source?: Source }) {
    const navigate = useNavigate();
    const [name, setName] = useState(source?.name || '');
    const [url, setUrl] = useState(source?.url || '');
    const [error, setError] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);
    let submitLabel = source ? 'Сохранить изменения' : 'Добавить источник';
    if (busy) {
        submitLabel = 'Сохранение…';
    }

    async function handleSourceSubmit(event: FormEvent) {
        event.preventDefault();
        if (busy) {
            return;
        }
        const validUrl = safeUrl(url.trim());
        if (!name.trim() || !validUrl) {
            setError('Введите название и корректный URL с http:// или https://, без логина и пароля.');
            return;
        }
        setBusy(true);
        setError(null);
        try {
            const input = { name: name.trim(), url: validUrl };
            if (source) {
                await api.updateSource(source.id, input);
            } else {
                await api.createSource(input);
            }
            navigate('/sources');
        } catch (reason) {
            setError(reason instanceof Error ? reason.message : 'Не удалось сохранить источник.');
            setBusy(false);
        }
    }

    return (
        <form className="panel source-form" onSubmit={handleSourceSubmit}>
            <div className="panel-heading">
                <h2>Основная информация</h2>
            </div>
            <div className="panel-body">
                {error && <ErrorMessage message={error} />}
                <label className="field">
                    <span>Название источника</span>
                    <input
                        value={name}
                        onChange={(event) => setName(event.target.value)}
                        required
                        maxLength={120}
                        placeholder="Например, каталог поставщика"
                        disabled={busy}
                    />
                    <span className="field-hint">Понятное название для списков и отчётов.</span>
                </label>
                <label className="field">
                    <span>URL страницы каталога товаров</span>
                    <input
                        value={url}
                        onChange={(event) => setUrl(event.target.value)}
                        required
                        type="url"
                        maxLength={2048}
                        placeholder="https://example.com/catalog"
                        disabled={busy}
                    />
                    <span className="field-hint">Ссылка на страницу со списком товаров.</span>
                </label>
            </div>
            <div className="form-footer">
                <button type="button" disabled={busy} onClick={() => navigate('/sources')}>
                    Отмена
                </button>
                <button className="primary" disabled={busy} type="submit">
                    {submitLabel}
                </button>
            </div>
        </form>
    );
}

function EditSource({ id }: { id: string }) {
    const state = useData(api.getSources);
    if (state.isLoading) {
        return <Loading />;
    }
    if (state.error) {
        return <ErrorMessage message={state.error} retry={state.reload} />;
    }
    const source = state.data?.find((item) => item.id === id);
    if (!source) {
        return (
            <EmptyState title="Источник не найден">
                <Link to="/sources">Все источники</Link>
            </EmptyState>
        );
    }
    if (source.status === 'running') {
        return <div className="notice">Дождитесь завершения запуска перед редактированием.</div>;
    }
    return <SourceForm key={source.id} source={source} />;
}

export function AddSource() {
    const { id } = useParams();
    return (
        <>
            <PageHeader
                title={id ? 'Редактировать источник' : 'Добавить источник'}
                description="Укажите название и ссылку на каталог товаров."
            />
            {id ? <EditSource key={id} id={id} /> : <SourceForm />}
        </>
    );
}
