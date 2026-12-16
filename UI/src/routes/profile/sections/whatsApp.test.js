import test from 'node:test';
import assert from 'node:assert/strict';
import {deliveryHelp, deliveryStatus, renderTemplate, templateRoute, whatsAppDraft, whatsAppPayload} from './whatsApp.js';

const config = {
    enabled: false, phone_number_id: '12345', business_account_id: '67890',
    notification_routes: '{"payment":"receipt/it/message","subscription":"text","future.key":"other/en_US"}',
};

test('WhatsApp edits leave other event keys and saved secrets intact', () => {
    const draft = whatsAppDraft(config);
    assert.deepEqual(draft.routes, {payment: 'receipt/it/message', subscription: 'text'});
    assert.deepEqual(draft.otherRoutes, {'future.key': 'other/en_US'});
    draft.routes.payment = '';
    draft.secrets.access_token = 'replacement';
    draft.clear.app_secret = true;
    const payload = whatsAppPayload(draft);
    assert.deepEqual(JSON.parse(payload.notification_routes), {subscription: 'text', 'future.key': 'other/en_US'});
    assert.equal(payload.access_token, 'replacement');
    assert.equal('webhook_verify_token' in payload, false);
    assert.equal('app_secret' in payload, false);
    assert.deepEqual(payload.clear_secrets, ['app_secret']);
});

test('legacy route damage needs acknowledgement before replacement', () => {
    for (const notification_routes of ['bad JSON', null, 'null', '[]', '{"future":42}', '{"payment":"no/it/unsupported"}']) {
        const draft = whatsAppDraft({...config, notification_routes});
        assert.equal(draft.invalidRoutes, true);
        assert.throws(() => whatsAppPayload(draft), /Conferma/);
    }
    const reviewed = whatsAppDraft({...config, notification_routes: '{"payment":null,"new":"text"}'});
    reviewed.replaceInvalid = true;
    assert.deepEqual(JSON.parse(whatsAppPayload(reviewed).notification_routes), {new: 'text'});
});

test('event routes retain exact locale and previews substitute positions once', () => {
    const base = {name: 'welcome', language: 'en_US'};
    assert.equal(templateRoute({...base, parameter_count: 0}), 'welcome/en_US');
    assert.equal(templateRoute({...base, parameter_count: 1}), 'welcome/en_US/message');
    assert.equal(renderTemplate('Ciao {{1}}, alle {{2}}.', ['Giulia', '18:30']), 'Ciao Giulia, alle 18:30.');
    assert.equal(renderTemplate('{{1}} / {{2}}', ['{{2}}']), '{{2}} / {{2}}');
});

test('delivery acceptance, confirmation and uncertainty are distinct', () => {
    assert.equal(new Set(Object.values(deliveryStatus)).size, 6);
    assert.match(deliveryHelp('190'), /token/);
    assert.match(deliveryHelp('sender_changed'), /nuova anteprima/);
});
