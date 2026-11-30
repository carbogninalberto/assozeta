// Registration wizard drafts. A logged-in member who leaves /#/subscribe
// before sending finds the wizard as they left it on the next visit to the
// same link. A draft belongs to one association, one form (standard or
// pre-registration) and one account, expires after ENROLLMENT_DRAFT_TTL_MS,
// is removed once the registration is sent, and goes with the rest of
// localStorage at logout.
import {hasLoggedInSession} from './accountSession.js';

export const ENROLLMENT_DRAFT_PREFIX = 'enrollmentDraft:';
export const ENROLLMENT_DRAFT_TTL_MS = 7 * 24 * 60 * 60 * 1000;
export const ENROLLMENT_DRAFT_MAX_STEP = 4;

// The answers kept in a draft. Plan labels, choices and the people's data come
// back as typed; the association's settings are always reloaded.
const DRAFT_FIELDS = ['subscription_id', 'membership_plan_id', 'membership_plan_label', 'plan_id', 'plan_label',
    'custom_data', 'new_user_account', 'associate_data', 'associate_tutor_data', 'signature', 'medical_certificate'];

function currentUserId(storage) {
    if (!hasLoggedInSession(storage)) return null;
    try {
        return JSON.parse(storage.getItem('userData')).user_id;
    } catch {
        return null;
    }
}

export function enrollmentDraftKey({association, preregistration = false, storage = globalThis.localStorage}) {
    const userId = currentUserId(storage);
    if (!association || !userId) return null;
    return `${ENROLLMENT_DRAFT_PREFIX}${association}:${preregistration ? 'pre' : 'std'}:${userId}`;
}

// Saves the wizard once the member is past the first step. Storage may be full
// (signatures are images) or blocked: the wizard keeps working without a draft.
export function saveEnrollmentDraft({association, preregistration = false, step, formData,
    storage = globalThis.localStorage, now = Date.now()}) {
    const key = enrollmentDraftKey({association, preregistration, storage});
    if (!key || !Number.isInteger(step) || step < 1 || !formData) return false;
    const answers = {};
    for (const field of DRAFT_FIELDS) answers[field] = formData[field];
    answers.additional_fields = (formData.additional_fields || [])
        .filter(field => field?.props?.id != null)
        .map(field => ({id: field.props.id, value: field.props.value}));
    try {
        storage.setItem(key, JSON.stringify({at: now, step, formData: answers}));
        return true;
    } catch {
        return false;
    }
}

export function clearEnrollmentDraft({association, preregistration = false, storage = globalThis.localStorage}) {
    const key = enrollmentDraftKey({association, preregistration, storage});
    if (key) storage.removeItem(key);
}

// The saved draft of the current account, or null. Expired or unreadable
// drafts are removed.
export function loadEnrollmentDraft({association, preregistration = false, storage = globalThis.localStorage,
    now = Date.now()}) {
    const key = enrollmentDraftKey({association, preregistration, storage});
    if (!key) return null;
    let record = null;
    try {
        record = JSON.parse(storage.getItem(key));
    } catch {
        record = null;
    }
    if (!record || typeof record !== 'object' || !record.formData || typeof record.formData !== 'object'
        || !Number.isFinite(record.at) || now < record.at || now - record.at > ENROLLMENT_DRAFT_TTL_MS
        || !Number.isInteger(record.step) || record.step < 1) {
        storage.removeItem(key);
        return null;
    }
    return {step: Math.min(record.step, ENROLLMENT_DRAFT_MAX_STEP), formData: record.formData};
}

// Copies the draft answers onto a freshly loaded form. Additional fields keep
// the association's current definitions and only take back the values of the
// fields that still exist.
export function applyEnrollmentDraft(formData, draft) {
    const saved = draft?.formData;
    if (!saved || typeof saved !== 'object') return formData;
    for (const field of DRAFT_FIELDS) {
        if (!(field in saved)) continue;
        const value = saved[field];
        const current = formData[field];
        if (value && typeof value === 'object' && !Array.isArray(value) && current && typeof current === 'object') {
            formData[field] = {...current, ...value};
        } else {
            formData[field] = value;
        }
    }
    const values = new Map((saved.additional_fields || []).map(field => [field.id, field.value]));
    for (const field of formData.additional_fields || []) {
        if (field?.props && values.has(field.props.id)) field.props.value = values.get(field.props.id);
    }
    return formData;
}
