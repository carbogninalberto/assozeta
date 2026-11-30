import test from 'node:test';
import assert from 'node:assert/strict';
import {certificateDaysLeft, certificateStatus, certificateStatusText, certificateWarnings, labelIsExpiring} from './medicalCertificateStatus.js';

test('reads the expiring window from the backend label', () => {
    const label = days => `<span class="text-success font-weight-boldest"><i class="ph-bold ph-first-aid-kit"></i>${days} rimanenti</span>`;
    assert.equal(labelIsExpiring(label('0 giorni')), true);
    assert.equal(labelIsExpiring(label('1 giorno')), true);
    assert.equal(labelIsExpiring(label('30 giorni')), true);
    assert.equal(labelIsExpiring(label('31 giorni')), false);
    assert.equal(labelIsExpiring('<span class="text-danger">Scaduto da 3 giorni</span>'), false);
    assert.equal(labelIsExpiring(null), false);
});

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

test('lists the warnings of current subscriptions only, soonest first', () => {
    const sub = (id, expiration, extra = {}) => ({subscription_id: id, is_current: true, medical: 'm', medical_expiration_date: expiration,
        associate: {first_name: 'Nome', last_name: id}, ...extra});
    const warnings = certificateWarnings([
        sub('valid', '2027-06-01'),
        sub('soon', '2026-12-09'),
        sub('expired', '2026-11-20'),
        sub('past', '2026-11-01', {is_current: false}),
        sub('none', null, {medical: null}),
    ], today);
    assert.deepEqual(warnings.map(w => [w.subscription_id, w.status, w.days]),
        [['none', 'missing', null], ['expired', 'expired', -9], ['soon', 'expiring', 10]]);
    assert.equal(warnings[2].expiration, '2026-12-09');
    assert.equal(warnings[2].name, 'Nome soon');
    assert.deepEqual(certificateWarnings(undefined, today), []);
});
