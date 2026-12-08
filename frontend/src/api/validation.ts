import type { Observation, Product, Run, Source } from '../types';
import { ApiError } from './client';

type RecordValue = Record<string, unknown>;

function isRecord(value: unknown): value is RecordValue {
    return typeof value === 'object' && value !== null;
}

function isDate(value: unknown) {
    return typeof value === 'string' && Number.isFinite(Date.parse(value));
}

function isCount(value: unknown) {
    return typeof value === 'number' && Number.isFinite(value) && value >= 0;
}

function isStatus(value: unknown) {
    return (
        typeof value === 'string' &&
        ['pending', 'running', 'success', 'error', 'disabled', 'partial', 'cancelled'].includes(value)
    );
}

function isNullableText(value: unknown) {
    return value === null || typeof value === 'string';
}

export function isSource(value: unknown): value is Source {
    return (
        isRecord(value) &&
        typeof value.id === 'string' &&
        typeof value.name === 'string' &&
        typeof value.url === 'string' &&
        isStatus(value.status) &&
        isCount(value.productCount) &&
        (value.updatedAt === null || isDate(value.updatedAt))
    );
}

function isObservation(value: unknown): value is Observation {
    return (
        isRecord(value) &&
        isDate(value.observedAt) &&
        (value.price === null || isDecimal(value.price)) &&
        (value.quantity === null || isCount(value.quantity) || isDecimal(value.quantity)) &&
        (value.availability === null ||
            value.availability === 'in_stock' ||
            value.availability === 'out_of_stock')
    );
}

function isDecimal(value: unknown): value is string {
    return typeof value === 'string' && /^\d+(?:\.\d+)?$/.test(value);
}

export function isProduct(value: unknown): value is Product {
    return (
        isRecord(value) &&
        typeof value.id === 'string' &&
        typeof value.name === 'string' &&
        typeof value.sourceId === 'string' &&
        typeof value.sourceName === 'string' &&
        isNullableText(value.url) &&
        isNullableText(value.unit) &&
        (value.currency === null ||
            (typeof value.currency === 'string' && /^[A-Z]{3}$/.test(value.currency))) &&
        isObservation(value.current) &&
        Array.isArray(value.history) &&
        value.history.every(isObservation)
    );
}

export function isRun(value: unknown): value is Run {
    return (
        isRecord(value) &&
        typeof value.id === 'string' &&
        typeof value.sourceId === 'string' &&
        typeof value.sourceName === 'string' &&
        isDate(value.startedAt) &&
        isStatus(value.status) &&
        (value.durationSeconds === null || isCount(value.durationSeconds)) &&
        isCount(value.productCount) &&
        isCount(value.errorCount) &&
        isNullableText(value.message) &&
        isNullableText(value.details)
    );
}

export function validate<T>(value: unknown, guard: (value: unknown) => value is T): T {
    if (!guard(value)) {
        throw new ApiError(
            'Формат данных API не соответствует контракту. Обратитесь к разработчику сервера.',
        );
    }
    return value;
}

export function validateList<T>(value: unknown, guard: (value: unknown) => value is T): T[] {
    if (!Array.isArray(value)) {
        throw new ApiError('API должен вернуть список записей. Проверьте согласованный контракт.');
    }
    return value.map((item) => validate(item, guard));
}
