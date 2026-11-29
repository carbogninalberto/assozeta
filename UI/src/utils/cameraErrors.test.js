import test from 'node:test';
import assert from 'node:assert/strict';

import {cameraErrorMessage} from './cameraErrors.js';

test('explains denied camera permission and offers a retry', () => {
    const message = cameraErrorMessage({name: 'NotAllowedError', message: 'Permission denied'});
    assert.match(message, /negato/);
    assert.match(message, /Riprova/);
    assert.match(message, /check-in manuale/);
    assert.match(cameraErrorMessage('NotAllowedError: Permission denied'), /negato/);
});

test('explains a missing or busy camera', () => {
    assert.match(cameraErrorMessage({name: 'NotFoundError'}), /Nessuna fotocamera/);
    assert.match(cameraErrorMessage({name: 'NO_CAMERA'}), /Nessuna fotocamera/);
    assert.match(cameraErrorMessage({name: 'NotReadableError'}), /già in uso/);
});

test('explains insecure pages and browsers without camera support', () => {
    assert.match(cameraErrorMessage(null, {secureContext: false}), /https/);
    assert.match(cameraErrorMessage(null, {hasMediaDevices: false}), /browser/);
});

test('always gives a generic fallback with the manual alternative', () => {
    const message = cameraErrorMessage(new Error('boom'));
    assert.match(message, /Impossibile avviare la fotocamera/);
    assert.match(message, /check-in manuale/);
});
