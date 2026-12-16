import test from 'node:test';
import assert from 'node:assert/strict';

import {isPositiveAmountInput, parseAmountInput} from './amountInput.js';

test('accepts whole numbers and one or two decimals with comma or dot', () => {
    assert.equal(parseAmountInput('4'), 4);
    assert.equal(parseAmountInput('4,5'), 4.5);
    assert.equal(parseAmountInput('4,50'), 4.5);
    assert.equal(parseAmountInput('4.50'), 4.5);
    assert.equal(parseAmountInput(' 12,05 '), 12.05);
});

test('rejects malformed amounts', () => {
    for (const value of ['', 'abc', '4,505', '4,', ',50', '-4', '1.234,56', null, undefined]) {
        assert.ok(Number.isNaN(parseAmountInput(value)), String(value));
    }
});

test('requires an amount greater than zero', () => {
    assert.equal(isPositiveAmountInput('4'), true);
    assert.equal(isPositiveAmountInput('0,01'), true);
    assert.equal(isPositiveAmountInput('0'), false);
    assert.equal(isPositiveAmountInput('0,00'), false);
    assert.equal(isPositiveAmountInput('x'), false);
});
