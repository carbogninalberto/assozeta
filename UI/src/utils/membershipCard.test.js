import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import {membershipCardType} from './membershipCard.js';

test('the card type set on the membership wins', () => {
    assert.equal(membershipCardType({subscription_type: 'Annuale', meta: {plan_name: 'Quota'}, type: 2}), 'Annuale');
});

test('without a card type the card shows the fee chosen at registration', () => {
    assert.equal(membershipCardType({subscription_type: null, meta: {membership_plan_name: 'Tessera', plan_name: 'Quota'}}),
        'Tessera');
    assert.equal(membershipCardType({subscription_type: '', meta: JSON.stringify({plan_name: 'Quota'}), type: 2}), 'Quota');
});

test('without fees the card shows the kind of membership, then n/d', () => {
    assert.equal(membershipCardType({subscription_type: null, meta: {plan_name: null}, type: 2}), 'Socio e Tesserato');
    assert.equal(membershipCardType({subscription_type: null, meta: 'not json', type: 3}), 'Tesserato');
    assert.equal(membershipCardType({}), 'n/d');
    assert.equal(membershipCardType(null), 'n/d');
});

test('both card templates use it', () => {
    const tessera = fs.readFileSync(
        new URL('../routes/association/Members/detail/sections/subcomponents/Tessera.svelte', import.meta.url), 'utf8');
    assert.equal((tessera.match(/\{membershipCardType\(member\)\}/g) || []).length, 2);
    assert.doesNotMatch(tessera, /member\.subscription_type \|\| 'n\/d'/);
});
