import test from 'node:test';
import assert from 'node:assert/strict';
import {certificateDaysLeft, certificateStatus, certificateStatusText} from './medicalCertificateStatus.js';

const today = new Date(2026, 10, 29, 23, 30);

test('counts calendar days, not elapsed hours', () => {
    assert.equal(certificateDaysLeft('2026-12-09', today), 10);
    assert.equal(certificateDaysLeft('2026-11-29', today), 0);
    assert.equal(certificateDaysLeft('2026-11-28', today), -1);
    assert.equal(certificateDaysLeft('2026-12-09T00:00:00+01:00', today), 10);
    assert.equal(certificateDaysLeft(null, today), null);
    assert.equal(certificateDaysLeft('2026-02-31', today), null);
});

test('a certificate is valid through its expiration day', () => {
    assert.equal(certificateStatus('2026-11-29', today), 'expiring');
    assert.equal(certificateStatus('2026-11-28', today), 'expired');
    assert.equal(certificateStatus('2026-12-29', today), 'expiring');
    assert.equal(certificateStatus('2026-12-30', today), 'valid');
    assert.equal(certificateStatus(undefined, today), 'missing');
});

test('describes the state', () => {
    assert.equal(certificateStatusText('2026-11-29', today), 'Scade oggi');
    assert.equal(certificateStatusText('2026-11-30', today), 'Scade tra 1 giorno');
    assert.equal(certificateStatusText('2026-11-26', today), 'Scaduto da 3 giorni');
    assert.equal(certificateStatusText('', today), 'Certificato mancante');
});
