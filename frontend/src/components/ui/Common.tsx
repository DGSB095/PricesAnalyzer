import type { ReactNode } from 'react';
import { AlertCircle, Inbox, Plus, RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { SourceStatus } from '../../types';
import './Common.css';

export function PageHeader({
    title,
    description,
    children,
}: {
    title: string;
    description: string;
    children?: ReactNode;
}) {
    return (
        <div className="page-heading">
            <div>
                <h1>{title}</h1>
                <p>{description}</p>
            </div>
            {children && <div className="heading-actions">{children}</div>}
        </div>
    );
}

export function AddSourceButton() {
    return (
        <Link className="button primary" to="/sources/new">
            <Plus size={16} />
            Добавить источник
        </Link>
    );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
    return (
        <div className="empty-state">
            <Inbox size={28} aria-hidden="true" />
            <h3>{title}</h3>
            {children && <div>{children}</div>}
        </div>
    );
}

export function ErrorMessage({ message, retry }: { message: string; retry?: () => void }) {
    return (
        <div className="error-message" role="alert">
            <AlertCircle size={18} aria-hidden="true" />
            <span>{message}</span>
            {retry && (
                <button onClick={retry}>
                    <RefreshCw size={15} />
                    Повторить
                </button>
            )}
        </div>
    );
}

export function Loading() {
    return (
        <div className="loading" role="status">
            <RefreshCw size={18} />
            Загрузка данных…
        </div>
    );
}

export const statusLabels: Record<SourceStatus, string> = {
    pending: 'Ожидает запуска',
    running: 'Выполняется',
    partial: 'Частично завершён',
    cancelled: 'Отменён',
    success: 'Успешно',
    error: 'Ошибка',
    disabled: 'Отключён',
};

export function Status({ value }: { value: SourceStatus }) {
    return (
        <span className={`status status-${value}`}>
            <span />
            {statusLabels[value]}
        </span>
    );
}

export function Stat({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
    return (
        <div className="stat">
            <div className="stat-label">{label}</div>
            <div className="stat-value">{value}</div>
            {note && <div className="muted small">{note}</div>}
        </div>
    );
}
