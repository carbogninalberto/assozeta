import test from 'node:test';
import assert from 'node:assert/strict';

import {normalizeDateForApi, optionalDisplayDateForApi, recurringDates} from './dateValues.js';

test('optional dates are sent as null when empty or missing, never as "Invalid date"', () => {
    assert.equal(optionalDisplayDateForApi(''), null);
    assert.equal(optionalDisplayDateForApi(undefined), null);
    assert.equal(optionalDisplayDateForApi(null), null);
    assert.equal(optionalDisplayDateForApi('Invalid date'), null);
    assert.equal(optionalDisplayDateForApi('2026-09-30'), '30/09/2026');
    assert.equal(optionalDisplayDateForApi('30/09/2026'), '30/09/2026');
});

test('normalizes both native and Italian display dates without browser parsing', () => {
    assert.equal(normalizeDateForApi('2026-08-24'), '2026-08-24');
    assert.equal(normalizeDateForApi('24/08/2026'), '2026-08-24');
    assert.equal(normalizeDateForApi('31/02/2026'), null);
    assert.equal(normalizeDateForApi('Invalid date'), null);
});

test('builds recurring dates by weekday and excludes the selected end date', () => {
    assert.deepEqual(recurringDates('2026-08-24', '31/08/2026', ['monday', 'wednesday']), [
        '2026-08-24',
        '2026-08-26',
    ]);
});

test('returns no recurring dates for missing or invalid choices', () => {
    assert.deepEqual(recurringDates('2026-08-24', '', ['monday']), []);
    assert.deepEqual(recurringDates('2026-08-24', '31/08/2026', []), []);
});
