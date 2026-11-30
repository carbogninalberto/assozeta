import test from 'node:test';
import assert from 'node:assert/strict';

import {
    cartIdsFromHash,
    cartTotal,
    checkoutSummary,
    intentIdFromSecret,
    payableGroups,
    paymentAmount,
    paymentTitle,
    selectCartPayments,
    storedCartIds,
    summaryForIntent,
} from './cartPayments.js';

const course = {
    payment_id: 'p-course',
    subject: 2,
    amount: '60.00',
    paid: false,
    online_pay_available: true,
    sport_association: 'a-1',
    sport_association_denomination: 'Club',
    meta: {type: 'Iscrizione ', conjunction: ' al corso ', name: 'Yoga'},
};
const membership = {
    payment_id: 'p-membership',
    subject: 1,
    amount: '25.00',
    paid: true,
    online_pay_available: true,
    sport_association: 'a-1',
    meta: {type: 'Iscrizione', conjunction: " all'associazione ", name: 'Club'},
};
const request = {
    payment_id: 'p-request',
    subject: 0,
    amount: '2.50',
    paid: false,
    online_pay_available: true,
    sport_association: 'a-1',
    description: 'Quota trasferta',
    meta: {type: '', conjunction: '', name: null, description: 'Quota trasferta'},
};
const elsewhere = {...course, payment_id: 'p-other', amount: '10.00', sport_association: 'a-2'};

test('the cart ids come from the link query, without blanks or repeats', () => {
    assert.deepEqual(cartIdsFromHash('#/stripe/cart-pay/?payments_ids=p-1,p-2,,p-1'), ['p-1', 'p-2']);
    assert.deepEqual(cartIdsFromHash('#/stripe/cart-pay'), []);
    assert.deepEqual(cartIdsFromHash(undefined), []);
});

test('stored carts hold ids or payments; anything else is an empty cart', () => {
    assert.deepEqual(storedCartIds('["p-1","p-2"]'), ['p-1', 'p-2']);
    assert.deepEqual(storedCartIds(JSON.stringify([course, request])), ['p-course', 'p-request']);
    for (const raw of [null, 'null', '', 'not json', '{}', '[null]']) {
        assert.deepEqual(storedCartIds(raw), [], String(raw));
    }
});

test('amounts and totals are read from strings or numbers and skip paid payments', () => {
    assert.equal(paymentAmount({amount: '59.00'}), 59);
    assert.equal(paymentAmount({amount: '59,50'}), 59.5);
    assert.equal(paymentAmount({amount: 12}), 12);
    assert.equal(paymentAmount({}), 0);
    assert.equal(cartTotal([course, membership, request]), 62.5);
    assert.equal(cartTotal([{amount: '0.10'}, {amount: '0.20'}]), 0.3);
    assert.equal(cartTotal(null), 0);
});

test('a payment is named by what it pays for', () => {
    assert.equal(paymentTitle(course), 'Iscrizione al corso Yoga');
    assert.equal(paymentTitle(membership), "Iscrizione all'associazione Club");
    assert.equal(paymentTitle(request), 'Quota trasferta');
    // multiple-pay answers rows without meta
    assert.equal(paymentTitle({subject: 0, description: 'Rimborso'}), 'Rimborso');
    assert.equal(paymentTitle({subject: 0}), 'Altro pagamento');
    assert.equal(paymentTitle({subject: 1}), 'Iscrizione');
});

test('payable groups hold the unpaid online payments per association with their total', () => {
    const groups = payableGroups([course, membership, request, elsewhere, {...course, payment_id: 'x', online_pay_available: false}]);
    assert.deepEqual(groups.map(group => [group.key, group.payments.map(p => p.payment_id), group.total]), [
        ['a-1', ['p-course', 'p-request'], 62.5],
        ['a-2', ['p-other'], 10],
    ]);
});

test('the cart takes the unpaid listed ids, or derives the first association group', () => {
    const list = [course, membership, request, elsewhere];
    assert.deepEqual(selectCartPayments(list, ['p-request', 'p-membership']).map(p => p.payment_id), ['p-request']);
    assert.deepEqual(selectCartPayments(list, []).map(p => p.payment_id), ['p-course', 'p-request']);
    assert.deepEqual(selectCartPayments([membership], []), []);
    assert.deepEqual(selectCartPayments(null, ['p-1']), []);
});

test('the confirmation summary belongs to its PaymentIntent', () => {
    assert.equal(intentIdFromSecret('pi_123_secret_abc'), 'pi_123');
    assert.equal(intentIdFromSecret(''), '');
    const summary = checkoutSummary([course, membership, request], 'pi_123_secret_abc');
    assert.deepEqual(summary, {
        intent: 'pi_123',
        items: [
            {title: 'Iscrizione al corso Yoga', amount: 60},
            {title: 'Quota trasferta', amount: 2.5},
        ],
        total: 62.5,
    });
    const raw = JSON.stringify(summary);
    assert.deepEqual(summaryForIntent(raw, 'pi_123'), summary);
    assert.deepEqual(summaryForIntent(raw, undefined), summary);
    assert.equal(summaryForIntent(raw, 'pi_other'), null);
    assert.equal(summaryForIntent('not json', 'pi_123'), null);
    assert.equal(summaryForIntent(JSON.stringify({intent: 'pi_123', items: []}), 'pi_123'), null);
});
