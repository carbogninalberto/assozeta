// Run only with message_test_services.py, a disposable installation and synthetic accounts.
import assert from 'node:assert/strict';
import {createHmac} from 'node:crypto';
import path from 'node:path';
import {expect as playwrightExpect} from '@playwright/test';

const expect = playwrightExpect.configure({timeout: 15000});
const button = (page, name) => page.getByRole('button', {name, exact: true});
const fixture = async () => (await fetch('http://127.0.0.1:19810/fixture')).json();
const screenshot = async (target, output, file) => {
    if (output) await target.screenshot({path: path.join(output, file + '.png'), animations: 'disabled'});
};
const integration = '/instance/admin/integrations/whatsapp';
const api = '/instance/admin/whatsapp';

async function clickAndWait(page, label, endpoint, method = 'POST') {
    const response = page.waitForResponse(r => r.url().endsWith(endpoint) && r.request().method() === method);
    await button(page, label).click();
    const result = await response;
    assert.equal(result.status(), 200, label + ' returned HTTP ' + result.status());
    return result.json();
}

export async function verifyAccountEmail({django, go}, {username, password, output}) {
    const address = 'new-owner@example.test';
    const endpoint = '/profile/email';
    const goLogin = email => go.page.request.post(go.origin + '/api/oauth2/login', {data: {username: email, password}});
    assert.ok(username.endsWith('@example.test') && username !== address);
    assert.ok(Array.isArray((await fixture()).mail));
    const page = django.page;
    await page.locator('a[href="/#/profile"].menu-link').click();
    await page.getByRole('link', {name: 'Informazioni Account'}).click();
    await expect(button(page, 'Cambia email')).toBeEnabled();
    await button(page, 'Cambia email').press('Enter');
    await page.getByLabel('Nuovo indirizzo email').fill(address.toUpperCase());
    await page.getByLabel('Password attuale', {exact: true}).fill(password);
    await clickAndWait(page, 'Invia codice', endpoint);
    const mail = (await fixture()).mail.findLast(item => item.to === address);
    assert.ok(mail?.code?.length === 8);
    assert.equal((await goLogin(username)).status(), 200);
    await go.page.setViewportSize({width: 390, height: 844});
    await go.page.goto(go.origin + '/#/profile?page=info');
    await go.page.reload();
    await button(go.page, 'Cambia email').click();
    const code = go.page.getByLabel('Codice di verifica', {exact: true});
    await expect(code).toBeVisible();
    await screenshot(go.page, output, 'email-verification-mobile');
    await code.fill(mail.code);
    assert.ok(await code.evaluate(input => input.checkValidity()));
    const result = await clickAndWait(go.page, 'Conferma email', endpoint);
    assert.ok(result.notice_sent);
    await expect(go.page.locator('#bkn_account_email')).toHaveText(address);
    assert.equal((await django.request('POST', endpoint, {action: 'confirm', code: mail.code})).status(), 400);
    assert.equal((await (await django.request('GET', endpoint)).json()).email, address);
    assert.equal((await fixture()).mail.at(-1).to, username);
    assert.equal((await goLogin(address)).status(), 200);
    assert.ok((await goLogin(username)).status() >= 400);
    await go.page.setViewportSize({width: 1280, height: 950});
    await page.reload();
    await expect(page.locator('#bkn_account_email')).toHaveText(address);
    console.log('Email request on Django, confirmation on Go, old-address alert, sign-in and replay passed');
}

async function integrations({page, origin}) {
    await page.goto(origin + '/#/profile?page=self-instance&tab=integrations');
    await expect(page.getByLabel('ID numero di telefono')).toBeVisible();
}

async function setEnabled(session, enabled) {
    await integrations(session);
    const toggle = session.page.getByRole('switch', {name: 'Abilita WhatsApp Business'});
    if (await toggle.isChecked() !== enabled) {
        await toggle.press('Space');
        await clickAndWait(session.page, 'Salva WhatsApp Business', integration, 'PUT');
    }
    await expect(toggle).toBeChecked({checked: enabled});
}

async function configure({django, go}, output) {
    const {page} = django;
    await page.getByRole('link', {name: 'Istanza', exact: true}).click();
    await page.getByRole('tab', {name: 'Impostazioni', exact: true}).click();
    await page.getByRole('tab', {name: 'Integrazioni'}).click();
    await page.getByLabel('ID numero di telefono').fill('12345');
    await page.getByLabel('ID account WhatsApp Business').fill('67890');
    await page.getByLabel('Token di accesso', {exact: true}).fill('fixture-access');
    await page.getByLabel('Segreto app Meta', {exact: true}).fill('fixture-secret');
    await page.getByLabel('Token di verifica webhook', {exact: true}).fill('fixture-verify');
    await clickAndWait(page, 'Salva WhatsApp Business', integration, 'PUT');
    await page.reload();
    await expect(page.getByLabel('Token di accesso', {exact: true})).toHaveValue('');
    await expect(page.getByRole('switch', {name: 'Abilita WhatsApp Business'})).not.toBeChecked();
    const probe = await clickAndWait(page, 'Verifica WhatsApp Business', integration + '/test');
    assert.equal(probe.status, 'passed');
    await clickAndWait(page, 'Aggiorna modelli Meta', api);
    const payments = page.getByLabel('Pagamenti', {exact: true});
    await expect(payments).toHaveValue('');
    await payments.selectOption('ricevuta/it/message');
    await page.getByLabel('Abbonamenti', {exact: true}).selectOption('conferma/it');
    await page.getByRole('switch', {name: 'Abilita WhatsApp Business'}).press('Space');
    await clickAndWait(page, 'Salva WhatsApp Business', integration, 'PUT');
    await integrations(go);
    await expect(go.page.getByLabel('Pagamenti', {exact: true})).toHaveValue('ricevuta/it/message');
    await clickAndWait(go.page, 'Aggiorna modelli Meta', api);
    if (output) {
        const original = go.page.viewportSize();
        await go.page.setViewportSize({width: 1560, height: 2450});
        await go.page.evaluate(() => window.scrollTo(0, 0));
        await screenshot(go.page.locator('section[aria-labelledby="integration-whatsapp-title"]'), output, 'whatsapp-settings');
        await go.page.setViewportSize(original);
    }
    await button(go.page, 'Proponi un modello a Meta').click();
    await go.page.getByLabel('Nome modello Meta').fill('saluto');
    await go.page.getByLabel('Lingua Meta').fill('it');
    await go.page.getByLabel('Testo del modello').fill('Iscrizione completata.');
    await button(go.page, 'Controlla proposta').click();
    assert.equal((await clickAndWait(go.page, 'Invia a Meta', api)).status, 'PENDING');
    await go.page.getByLabel('Numero di prova').fill('+393330000001');
    await go.page.getByLabel('Modello di prova').selectOption('ricevuta/it');
    await go.page.getByLabel('Valore per {{1}}').fill('prova');
    await button(go.page, 'Prepara prova').click();
    assert.equal((await fixture()).sends.length, 0);
    const test = await clickAndWait(go.page, 'Invia prova', api);
    assert.equal(test.status, 'queued');
    return test.id;
}

async function receipt(session, send, status, valid = true) {
    const body = JSON.stringify({object: 'whatsapp_business_account', entry: [{id: '67890', changes: [{
        field: 'messages', value: {metadata: {phone_number_id: '12345'}, statuses: [{
            id: send.id, status, timestamp: String(Math.floor(Date.now() / 1000)),
            biz_opaque_callback_data: send.payload.biz_opaque_callback_data,
        }]},
    }]}]});
    const signature = createHmac('sha256', valid ? 'fixture-secret' : 'invalid').update(body).digest('hex');
    const result = await session.page.request.post(session.origin + '/api/communications/whatsapp/webhook', {
        headers: {'Content-Type': 'application/json', 'X-Hub-Signature-256': 'sha256=' + signature}, data: body,
    });
    if (valid) assert.equal(result.status(), 200);
    else assert.ok([401, 403].includes(result.status()));
}

async function chooseRecipient(page, recipientId) {
    await button(page, 'Usa Allenamento WhatsApp').click();
    await page.getByLabel('Destinatario', {exact: true}).selectOption(recipientId);
    await button(page, 'Continua').click();
    const composer = page.getByRole('dialog', {name: 'Nuovo messaggio da modello'});
    await composer.getByLabel('Data', {exact: true}).fill('2026-12-15');
    await composer.getByLabel('Ora', {exact: true}).fill('18:15');
    return composer;
}

export async function verifyWhatsApp(sessions, {recipientId, output, settings}) {
    const {django, go} = sessions;
    const testId = await configure(sessions, output);
    const {page} = django;
    await page.getByText('Comunicazioni', {exact: true}).first().click();
    await page.locator('a[href="/#/communication/messages"]').first().click();
    await page.getByRole('link', {name: 'Modelli di messaggio'}).click();
    await expect(page.getByRole('link', {name: 'Configura WhatsApp Business'})).toBeVisible();
    await page.goBack();
    await expect(page.getByRole('link', {name: 'Modelli di messaggio'})).toBeVisible();
    await settings(page);
    await button(page, 'Nuovo modello').click();
    await page.getByLabel('Nome modello').fill('Allenamento');
    await page.getByLabel('Canale', {exact: true}).selectOption('whatsapp');
    await page.getByLabel('Traduzione approvata da Meta').selectOption('promemoria/it');
    await page.getByLabel('Variabile 1').selectOption('customer_name');
    await page.getByLabel('Variabile 2').selectOption('date');
    await page.getByLabel('Variabile 3').selectOption('time');
    await button(page, 'Mostra esempio').click();
    await expect(page.getByText(/Ciao Giulia Rossi, ti aspettiamo il/)).toBeVisible();
    await button(page, 'Salva modello').click();
    const composer = await chooseRecipient(page, recipientId);
    await expect(composer.getByLabel('Modalità di invio')).toHaveValue('direct');
    await button(composer, 'Mostra anteprima').click();
    const preview = page.getByRole('dialog', {name: 'Anteprima del messaggio'});
    await expect(preview).toContainText('393331234567');
    await preview.getByLabel('Parametro 3').fill('19:30');
    const finalText = 'Ciao Giulia Rossi, ti aspettiamo il 2026-12-15 alle 19:30.';
    await expect(preview).toContainText(finalText);
    await screenshot(page, output, 'whatsapp-confirmation');
    await button(preview, 'Invia ora').click();
    await expect(preview.getByRole('status')).toContainText('in coda');
    // Only the worker that owns the outbox may drain the two HTTP-created records.
    await expect.poll(async () => (await fixture()).sends.length, {timeout: 65000}).toBe(2);
    const sends = (await fixture()).sends;
    const test = sends.find(r => r.payload.biz_opaque_callback_data === testId);
    assert.equal(test.payload.to, '393330000001');
    assert.equal(test.payload.template.name, 'ricevuta');
    assert.equal(test.payload.template.components[0].parameters[0].text, 'prova');
    const direct = sends.find(r => r.payload.to === '393331234567');
    assert.equal(direct.payload.template.name, 'promemoria');
    assert.equal(direct.payload.template.language.code, 'it');
    assert.deepEqual(direct.payload.template.components[0].parameters.map(p => p.text), ['Giulia Rossi', '2026-12-15', '19:30']);
    await receipt(go, direct, 'read', false);
    await receipt(go, direct, 'delivered');
    await receipt(django, direct, 'delivered');
    await receipt(go, direct, 'sent');
    await button(preview, 'Verifica esito').click();
    await expect(preview.getByRole('status')).toHaveText('Messaggio consegnato.');
    await button(preview, 'Fine').click();
    const subscription = await go.request('POST', '/subscription/add?m=only_associate', {associate: recipientId});
    assert.equal(subscription.status(), 200);
    const {payment_id} = await subscription.json();
    const payment = await go.request('POST', '/payment/' + payment_id + '/approve', {send_receipt_email: false});
    assert.equal(payment.status(), 200);
    await expect.poll(async () => (await fixture()).sends.length, {timeout: 45000}).toBe(4);
    const automatic = (await fixture()).sends.slice(2).map(s => s.payload);
    assert.deepEqual(automatic.map(p => p.template.name).sort(), ['conferma', 'ricevuta']);
    assert.ok(automatic.every(p => p.to === '393330000001' && p.template.language.code === 'it'));
    const receiptBody = automatic.find(p => p.template.name === 'ricevuta').template.components[0].parameters[0].text;
    assert.equal(receiptBody, "Pagamento di € 100,00 per l'iscrizione all'associazione sportiva. Pagamento dell'associato Giulia Rossi.");
    await setEnabled(go, false);
    const manual = await chooseRecipient(page, recipientId);
    await expect(manual).toContainText(/manual/);
    await button(manual, 'Mostra anteprima').click();
    await preview.getByLabel('Testo del messaggio').fill(finalText);
    await button(preview, 'Prepara WhatsApp').click();
    await expect(preview.getByRole('link', {name: 'Apri in WhatsApp'})).toHaveAttribute(
        'href', 'https://wa.me/393331234567?text=' + encodeURIComponent(finalText)
    );
    await button(preview, 'Fine').click();
    assert.equal((await fixture()).sends.length, 4);
    await setEnabled(go, true);
    await expect(go.page.getByLabel('Abbonamenti', {exact: true})).toHaveValue('conferma/it');
    await button(go.page, 'Altre azioni WhatsApp Business').click();
    await go.page.getByText('Ripristina valori del server', {exact: true}).click();
    await clickAndWait(go.page, 'Ripristina WhatsApp Business', integration, 'DELETE');
    await page.reload();
    await integrations(django);
    await expect(page.getByLabel('ID numero di telefono')).toHaveValue('');
    console.log('WhatsApp disabled setup, registration, test, mapped direct send, receipts, fallback and reset passed');
}
