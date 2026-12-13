import test from 'node:test';
import assert from 'node:assert/strict';

import {apiErrorFields, apiFieldErrorLines} from './apiFieldErrors.js';

test('names the failing field with its label', () => {
    const body = {stipulated_contract_in: ['La data è in un formato errato.']};
    assert.deepEqual(apiFieldErrorLines(body, {stipulated_contract_in: 'Data stipula contratto'}), [
        'Data stipula contratto: La data è in un formato errato.',
    ]);
    assert.deepEqual(apiErrorFields(body), ['stipulated_contract_in']);
});

test('falls back to the field name and keeps generic messages as they are', () => {
    assert.deepEqual(apiFieldErrorLines({email: ['Obbligatorio.'], msg: 'Errore'}), ['email: Obbligatorio.', 'Errore']);
    assert.deepEqual(apiErrorFields({email: ['x'], msg: 'Errore'}), ['email']);
});

test('ignores bodies that are not validation objects', () => {
    assert.deepEqual(apiFieldErrorLines(null), []);
    assert.deepEqual(apiFieldErrorLines('error'), []);
    assert.deepEqual(apiFieldErrorLines(['a']), []);
    assert.deepEqual(apiFieldErrorLines({field: [{nested: true}]}), []);
    assert.deepEqual(apiErrorFields(undefined), []);
});
