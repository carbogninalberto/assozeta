import assert from 'node:assert/strict';
import {test} from 'node:test';
import {periodSummary} from './seasonPeriod.js';

test('a January-December period ends in the same year', () => {
    assert.deepEqual(periodSummary(1, 1), {start: '1 gennaio', end: '31 dicembre', nextYear: false});
    assert.deepEqual(periodSummary('1', '1'), {start: '1 gennaio', end: '31 dicembre', nextYear: false});
});

test('a period starting mid-year ends the day before, one year later', () => {
    assert.deepEqual(periodSummary(1, 9), {start: '1 settembre', end: '31 agosto', nextYear: true});
    assert.deepEqual(periodSummary(15, 10), {start: '15 ottobre', end: '14 ottobre', nextYear: true});
    assert.deepEqual(periodSummary(1, 3), {start: '1 marzo', end: '28 febbraio', nextYear: true});
});

test('a custom end date is used as given', () => {
    assert.deepEqual(periodSummary(1, 9, {day: 30, month: 6}), {
        start: '1 settembre',
        end: '30 giugno',
        nextYear: true,
    });
    assert.deepEqual(periodSummary(1, 2, {day: 30, month: 6}), {
        start: '1 febbraio',
        end: '30 giugno',
        nextYear: false,
    });
});
