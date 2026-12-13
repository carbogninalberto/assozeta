/**
 * Cart checkout helpers: which payments a cart holds, what they are called and what they cost.
 *
 * The cart is a list of payment ids. It comes from the `payments_ids` query of the cart link,
 * or from the "Paga tutto" button through sessionStorage; on a bare link (or a refresh after the
 * storage was cleared) it is derived from the athlete's unpaid payments.
 */

export const CART_STORAGE_KEY = 'cartPayments';
export const CHECKOUT_SUMMARY_KEY = 'lastCheckout';

const SUBJECT_LABELS = {0: 'Altro pagamento', 1: 'Iscrizione', 2: 'Corso'};

/** Amount of a payment as a number ("59.00", "59,00" or 59); 0 when missing or not a number. */
export function paymentAmount(payment) {
    const raw = payment?.amount;
    const value = typeof raw === 'number' ? raw : parseFloat(String(raw ?? '').replace(',', '.'));
    return Number.isFinite(value) ? value : 0;
}

/** Sum of the unpaid payments, rounded to cents. */
export function cartTotal(payments) {
    const cents = (payments || [])
        .filter(payment => payment && payment.paid !== true)
        .reduce((sum, payment) => sum + Math.round(paymentAmount(payment) * 100), 0);
    return cents / 100;
}

/** Kind of payment: Iscrizione, Corso or Altro pagamento. */
export function paymentSubjectLabel(payment) {
    return SUBJECT_LABELS[payment?.subject] || 'Pagamento';
}

/**
 * What a payment is for, e.g. "Iscrizione al corso Yoga" or a payment request's description.
 * Falls back to the kind of payment when nothing else names it.
 */
export function paymentTitle(payment) {
    const meta = payment?.meta || {};
    const name = meta.name || meta.description || payment?.description || meta.notes || payment?.notes || '';
    const title = name ? `${meta.type || ''}${meta.conjunction || ' '}${name}` : '';
    return title.replace(/\s+/g, ' ').trim() || paymentSubjectLabel(payment);
}

function uniqueIds(values) {
    return [...new Set(values.map(value => String(value ?? '').trim()).filter(Boolean))];
}

/** Payment ids named by the `payments_ids` query of a hash location (`#/stripe/cart-pay/?payments_ids=a,b`). */
export function cartIdsFromHash(hash) {
    const text = String(hash || '');
    const query = text.includes('?') ? text.slice(text.indexOf('?') + 1) : '';
    return uniqueIds((new URLSearchParams(query).get('payments_ids') || '').split(','));
}

/** Payment ids kept in sessionStorage: a JSON list of ids or of payments. */
export function storedCartIds(raw) {
    let stored;
    try {
        stored = JSON.parse(raw);
    } catch {
        return [];
    }
    if (!Array.isArray(stored)) return [];
    return uniqueIds(stored.map(item => (item && typeof item === 'object' ? item.payment_id : item)));
}

/**
 * Unpaid payments that can be paid online, grouped by association in first-seen order:
 * [{key, name, payments, total}].
 */
export function payableGroups(list) {
    const groups = new Map();
    for (const payment of list || []) {
        if (!payment || payment.paid || !payment.online_pay_available) continue;
        const name = payment.sport_association_denomination || '';
        const key = payment.sport_association || name;
        if (!groups.has(key)) groups.set(key, {key, name, payments: []});
        groups.get(key).payments.push(payment);
    }
    return [...groups.values()].map(group => ({...group, total: cartTotal(group.payments)}));
}

/**
 * Payments the cart holds, taken from the athlete's payment list: the unpaid ones among `ids`,
 * or, without ids, the first association's payable ones (what "Paga tutto" would pick).
 */
export function selectCartPayments(list, ids) {
    if (ids?.length) {
        const wanted = new Set(ids.map(String));
        return (list || []).filter(payment => payment && !payment.paid && wanted.has(String(payment.payment_id)));
    }
    return payableGroups(list)[0]?.payments || [];
}

/** Stripe PaymentIntent id of a client secret (`pi_123_secret_abc` -> `pi_123`). */
export function intentIdFromSecret(secret) {
    const text = String(secret || '');
    const index = text.indexOf('_secret_');
    return index > 0 ? text.slice(0, index) : '';
}

/** What is being paid, kept for the confirmation page: {intent, items: [{title, amount}], total}. */
export function checkoutSummary(payments, clientSecret) {
    const unpaid = (payments || []).filter(payment => payment && payment.paid !== true);
    return {
        intent: intentIdFromSecret(clientSecret),
        items: unpaid.map(payment => ({title: paymentTitle(payment), amount: paymentAmount(payment)})),
        total: cartTotal(unpaid),
    };
}

/** The stored summary when it belongs to the PaymentIntent Stripe returned with, else null. */
export function summaryForIntent(raw, intentId) {
    let summary;
    try {
        summary = JSON.parse(raw);
    } catch {
        return null;
    }
    if (!summary || !Array.isArray(summary.items) || !summary.items.length) return null;
    if (intentId && summary.intent && summary.intent !== intentId) return null;
    return summary;
}
