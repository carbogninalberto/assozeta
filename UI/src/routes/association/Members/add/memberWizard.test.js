import test from 'node:test';
import assert from 'node:assert/strict';
import {prefillFromAccount, readJson, saveErrorMessage} from './memberWizard.js';
import {bornDateState} from '../../../../utils/dateValues.js';

const today = new Date(2026, 10, 29);

test('the date picker value is the stored birth date and decides the minor flag', () => {
    assert.deepEqual(bornDateState('2011-05-23', today), {born_date: '23/05/2011', is_minor: true});
    assert.deepEqual(bornDateState('23/05/2011', today), {born_date: '23/05/2011', is_minor: true});
    assert.deepEqual(bornDateState('2008-11-29', today), {born_date: '29/11/2008', is_minor: false});
    assert.deepEqual(bornDateState('2008-11-30', today), {born_date: '30/11/2008', is_minor: true});
    assert.deepEqual(bornDateState('', today), {born_date: '', is_minor: false});
    assert.deepEqual(bornDateState(undefined, today), {born_date: '', is_minor: false});
    assert.deepEqual(bornDateState('31/02/2010', today), {born_date: '', is_minor: false});
});

test('step 2 reuses the new account data without overwriting what was typed', () => {
    const account = {new_member: true, new_member_info: {first_name: 'Anna', last_name: 'Bianchi', email: 'a@b.it', phone: '333'}};
    assert.deepEqual(prefillFromAccount({first_name: '', last_name: 'Verdi', email: '', phone: '', sex: ''}, account),
        {first_name: 'Anna', last_name: 'Verdi', email: 'a@b.it', phone: '333', sex: ''});
    const associate = {first_name: ''};
    assert.equal(prefillFromAccount(associate, {...account, new_member: false}), associate);
});

test('save errors are readable messages', () => {
    assert.equal(saveErrorMessage(400, {born_date: ['Campo obbligatorio.']}), 'Data di nascita: Campo obbligatorio.');
    assert.equal(saveErrorMessage(400, {associate_tutor_data: ['Per un minorenne inserisci nome e cognome del tutore.']}),
        'Tutore: Per un minorenne inserisci nome e cognome del tutore.');
    assert.equal(saveErrorMessage(400, {msg: 'Membership plan not found.', code: '400'}), 'Membership plan not found.');
    assert.equal(saveErrorMessage(400, ['Errore uno.', 'Errore due.']), 'Errore uno. Errore due.');
    assert.equal(saveErrorMessage(409, {msg: 'Questa iscrizione esiste già.', code: '409'}), 'Questa iscrizione esiste già.');
    assert.equal(saveErrorMessage(400, null), 'Alcuni dati inseriti non sono validi, ricontrollali.');
    assert.match(saveErrorMessage(500, null), /Non è stato possibile salvare/);
});

test('an HTML error page is no JSON body', async () => {
    assert.equal(await readJson({json: async () => { throw new SyntaxError('The string did not match the expected pattern.'); }}), null);
    assert.deepEqual(await readJson({json: async () => ({ok: 1})}), {ok: 1});
});
