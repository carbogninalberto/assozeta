import {readFileSync} from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';

const dashboard = readFileSync(new URL('./Dashboard.svelte', import.meta.url), 'utf8');
const warnings = readFileSync(new URL('./MedicalCertificateWarnings.svelte', import.meta.url), 'utf8');
const card = readFileSync(new URL('../activities/subscription/partials/subscription-element.svelte', import.meta.url), 'utf8');

test('the athlete dashboard shows certificate warnings with the expiry date', () => {
    assert.match(dashboard, /<MedicalCertificateWarnings \/>/);
    assert.match(warnings, /certificateWarnings\(/);
    assert.match(warnings, /formatDate\(warning\.expiration\)/);
});

test('the athlete subscription card uses the shared certificate rule', () => {
    assert.match(card, /certificateStatus\(row\.medical_expiration_date\)/);
    assert.doesNotMatch(card, /Math\.floor\(\(expirationDate - currentDate\)/);
});
