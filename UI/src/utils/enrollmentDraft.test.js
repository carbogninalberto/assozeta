import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import {applyEnrollmentDraft, clearEnrollmentDraft, enrollmentDraftKey, ENROLLMENT_DRAFT_TTL_MS,
    loadEnrollmentDraft, saveEnrollmentDraft} from './enrollmentDraft.js';

function storage() {
    const values = new Map();
    return {getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, String(value)),
        removeItem: key => values.delete(key), clear: () => values.clear(), size: () => values.size};
}

function login(store, userId = 'user-1') {
    store.setItem('sessionToken', JSON.stringify('access-token'));
    store.setItem('userData', JSON.stringify({user_id: userId}));
}

function freshForm() {
    return {
        plan_id: null,
        membership_plan_id: null,
        custom_data: {type: 2, type_of_request: 'affiliazione'},
        associate_data: {type: null, first_name: '', born_date: '', email: ''},
        signature: {there_is_signature: false, data: ''},
        additional_fields: [
            {type: 'text', props: {id: 'shirt', value: ''}},
            {type: 'text', props: {id: 'added-later', value: ''}},
        ],
    };
}

function filledForm() {
    const form = freshForm();
    form.plan_id = 'plan-1';
    form.associate_data = {...form.associate_data, type: 2, first_name: 'Name', born_date: '02/03/2001'};
    form.signature = {there_is_signature: true, data: 'data:image/png;base64,AAAA'};
    form.additional_fields = [{type: 'text', props: {id: 'shirt', value: 'M'}}, {type: 'text', props: {id: 'gone', value: 'x'}}];
    return form;
}

const scope = {association: 'club', preregistration: false};

test('a logged-in member gets back the step and answers they left', () => {
    const store = storage();
    login(store);
    assert.equal(saveEnrollmentDraft({...scope, step: 4, formData: filledForm(), storage: store, now: 1000}), true);
    const draft = loadEnrollmentDraft({...scope, storage: store, now: 2000});
    assert.equal(draft.step, 4);
    const form = applyEnrollmentDraft(freshForm(), draft);
    assert.equal(form.plan_id, 'plan-1');
    assert.equal(form.associate_data.first_name, 'Name');
    assert.equal(form.associate_data.email, '');
    assert.equal(form.signature.data, 'data:image/png;base64,AAAA');
    // Current field definitions stay; only values of fields that still exist come back.
    assert.deepEqual(form.additional_fields.map(field => [field.props.id, field.props.value]),
        [['shirt', 'M'], ['added-later', '']]);
});

test('nothing is kept for anonymous visitors or before leaving the first step', () => {
    const store = storage();
    assert.equal(saveEnrollmentDraft({...scope, step: 2, formData: filledForm(), storage: store}), false);
    login(store);
    assert.equal(saveEnrollmentDraft({...scope, step: 0, formData: filledForm(), storage: store}), false);
    assert.equal(loadEnrollmentDraft({...scope, storage: store}), null);
});

test('drafts belong to one account, association and form', () => {
    const store = storage();
    login(store, 'user-1');
    saveEnrollmentDraft({...scope, step: 2, formData: filledForm(), storage: store, now: 1000});
    assert.equal(loadEnrollmentDraft({association: 'other', storage: store, now: 1000}), null);
    assert.equal(loadEnrollmentDraft({...scope, preregistration: true, storage: store, now: 1000}), null);
    login(store, 'user-2');
    assert.equal(loadEnrollmentDraft({...scope, storage: store, now: 1000}), null);
    login(store, 'user-1');
    assert.equal(loadEnrollmentDraft({...scope, storage: store, now: 1000}).step, 2);
});

test('sent, expired or broken drafts are gone', () => {
    const store = storage();
    login(store);
    saveEnrollmentDraft({...scope, step: 2, formData: filledForm(), storage: store, now: 1000});
    clearEnrollmentDraft({...scope, storage: store});
    assert.equal(loadEnrollmentDraft({...scope, storage: store, now: 1000}), null);

    saveEnrollmentDraft({...scope, step: 2, formData: filledForm(), storage: store, now: 1000});
    assert.equal(loadEnrollmentDraft({...scope, storage: store, now: 1001 + ENROLLMENT_DRAFT_TTL_MS}), null);
    assert.equal(store.getItem(enrollmentDraftKey({...scope, storage: store})), null);

    store.setItem(enrollmentDraftKey({...scope, storage: store}), '{broken');
    assert.equal(loadEnrollmentDraft({...scope, storage: store}), null);
    assert.equal(store.getItem(enrollmentDraftKey({...scope, storage: store})), null);
});

test('a full or blocked storage does not break the wizard', () => {
    const store = storage();
    login(store);
    store.setItem = key => {
        if (String(key).startsWith('enrollmentDraft:')) throw new Error('QuotaExceededError');
    };
    assert.equal(saveEnrollmentDraft({...scope, step: 2, formData: filledForm(), storage: store}), false);
});

test('the registration page restores the draft and drops it once sent', () => {
    const page = fs.readFileSync(new URL('../routes/subscribe/Subscribe.svelte', import.meta.url), 'utf8');
    assert.match(page, /restoreDraft\(\);/);
    assert.match(page, /submitted = true;\s*clearTimeout\(draftTimer\);\s*clearEnrollmentDraft\(draftScope\(\)\);/);
    assert.doesNotMatch(page, /born_date: '01\/01\/2000'/);
});
