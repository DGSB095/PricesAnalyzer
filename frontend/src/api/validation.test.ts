import { describe, expect, it } from 'vitest';
import { isProduct, isSource, validateList } from './validation';

describe('API contract validation', () => {
    it('rejects incompatible envelopes and incomplete records before rendering', () => {
        expect(() => validateList({ results: [] }, isSource)).toThrow('список записей');
        expect(() => validateList([{ id: '1' }], isSource)).toThrow('не соответствует контракту');
        expect(isProduct({ id: '1', currency: 'invalid' })).toBe(false);
    });
});
