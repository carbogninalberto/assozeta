import assert from 'node:assert/strict';
import test from 'node:test';
import {
    nextStorageRequest,
    operationForRequest,
    storageFailure,
    storageName,
    storageStatus,
    storageSwitchBody,
} from './storageSwitch.js';

test('storage status distinguishes old runners and an unconfigured backend', () => {
    assert.equal(storageName('minio'), 'MinIO');
    assert.equal(storageName('garage'), 'Garage');
    assert.equal(storageStatus(true, undefined).kind, 'unsupported');
    assert.deepEqual(storageStatus(true, {backend: null, can_switch: true, reason: null}), {
        kind: 'ready', backend: null, canSwitch: true, reason: '',
    });
    assert.deepEqual(storageStatus(true, {backend: 'garage', can_switch: false, reason: 'Spazio insufficiente.'}), {
        kind: 'ready', backend: 'garage', canSwitch: false, reason: 'Spazio insufficiente.',
    });
    assert.equal(storageStatus(false, {backend: 'minio', can_switch: true}).kind, 'unavailable');
});

test('storage requests keep one id while an outcome is ambiguous', () => {
    let next = 0;
    const createId = () => `request-${++next}`;
    const first = nextStorageRequest(null, 'garage', createId);
    const ambiguous = first ? {...first, ambiguous: true} : null;
    assert.equal(nextStorageRequest(ambiguous, 'garage', createId).id, 'request-1');
    assert.equal(nextStorageRequest(ambiguous, 'minio', createId).id, 'request-2');
    assert.deepEqual(storageSwitchBody(first.id, 'garage', 'owner-password'), {
        request_id: 'request-1', target: 'garage', password: 'owner-password',
    });
});

test('network and server failures are ambiguous; rejected requests are definitive', () => {
    assert.equal(storageFailure(new Error('offline')).ambiguous, true);
    assert.equal(storageFailure(Object.assign(new Error('gateway'), {status: 503})).ambiguous, true);
    assert.deepEqual(storageFailure(Object.assign(new Error('Password non corretta.'), {status: 400})), {
        ambiguous: false, message: 'Password non corretta.',
    });
});

test('a lost accepted response is reconciled by the request id in runner history', () => {
    const operation = {kind: 'storage_switch', request_id: 'same-request', stage: 'running'};
    assert.equal(operationForRequest({active: operation, history: []}, 'same-request'), operation);
    assert.equal(operationForRequest({active: null, history: [operation]}, 'same-request'), operation);
    assert.equal(operationForRequest({active: {...operation, kind: 'restart'}}, 'same-request'), null);
    assert.equal(operationForRequest({active: operation}, 'other-request'), null);
});
