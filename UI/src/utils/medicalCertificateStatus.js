// One rule for a medical certificate's state, the same as the backend labels and filters:
// a certificate is valid through its expiration day and expired from the day after.
export const EXPIRING_WITHIN_DAYS = 30;

const DAY_MS = 24 * 60 * 60 * 1000;

function calendarDay(value) {
    if (value instanceof Date) {
        if (!Number.isFinite(value.getTime())) return null;
        return Date.UTC(value.getFullYear(), value.getMonth(), value.getDate());
    }
    if (typeof value !== 'string') return null;
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value.trim());
    if (!match) return null;
    const [year, month, day] = match.slice(1).map(Number);
    const time = Date.UTC(year, month - 1, day);
    const date = new Date(time);
    if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return null;
    return time;
}

/** Days from today to the expiration date (0 = expires today, negative = expired), or null without a date. */
export function certificateDaysLeft(expiration, today = new Date()) {
    const end = calendarDay(expiration);
    const start = calendarDay(today);
    if (end === null || start === null) return null;
    return Math.round((end - start) / DAY_MS);
}

/** 'missing' | 'expired' | 'expiring' | 'valid' */
export function certificateStatus(expiration, today = new Date()) {
    const days = certificateDaysLeft(expiration, today);
    if (days === null) return 'missing';
    if (days < 0) return 'expired';
    if (days <= EXPIRING_WITHIN_DAYS) return 'expiring';
    return 'valid';
}

function daysText(days) {
    return `${days} ${days === 1 ? 'giorno' : 'giorni'}`;
}

/**
 * The certificate warnings of an athlete's current subscriptions (expired or expiring, soonest first).
 * A subscription without a certificate is reported as missing.
 */
export function certificateWarnings(subscriptions, today = new Date()) {
    return (subscriptions || [])
        .filter(sub => sub && sub.is_current)
        .map(sub => {
            const status = sub.medical == null ? 'missing' : certificateStatus(sub.medical_expiration_date, today);
            return {
                subscription_id: sub.subscription_id,
                name: [sub.associate?.first_name, sub.associate?.last_name].filter(Boolean).join(' '),
                status,
                expiration: status === 'missing' ? null : String(sub.medical_expiration_date || '').slice(0, 10) || null,
                days: certificateDaysLeft(sub.medical_expiration_date, today),
            };
        })
        .filter(warning => warning.status !== 'valid')
        .sort((a, b) => (a.days ?? -Infinity) - (b.days ?? -Infinity));
}

/**
 * True when a backend certificate label ('10 giorni rimanenti', Subscription.get_medical_label) is within the
 * expiring window. Rows that only carry the label (course roster) use this to flag certificates about to expire.
 */
export function labelIsExpiring(label) {
    const text = String(label || '').replace(/<[^>]*>/g, ' ');
    const match = /(\d+)\s+giorn[oi]\s+rimanenti/.exec(text);
    return Boolean(match) && Number(match[1]) <= EXPIRING_WITHIN_DAYS;
}

/** A short Italian description of the state, e.g. 'Scade oggi', 'Scaduto da 3 giorni'. */
export function certificateStatusText(expiration, today = new Date()) {
    const days = certificateDaysLeft(expiration, today);
    if (days === null) return 'Certificato mancante';
    if (days < 0) return `Scaduto da ${daysText(-days)}`;
    if (days === 0) return 'Scade oggi';
    return `Scade tra ${daysText(days)}`;
}
