import test from 'node:test';
import assert from 'node:assert/strict';
import {invalidFieldsHtml} from './validationErrors.js';

test('the error dialog lists each field message once, escaped', () => {
    const html = invalidFieldsHtml([
        {field: 'taxCodeAssociate', message: 'Il codice fiscale deve avere 16 caratteri: ne hai inseriti 15.'},
        {field: 'custom', message: 'Il campo <b>Taglia</b> è obbligatorio.'},
        {field: 'custom2', message: 'Il campo <b>Taglia</b> è obbligatorio.'},
    ]);
    assert.match(html, /Correggi i campi evidenziati/);
    assert.match(html, /<li>Il codice fiscale deve avere 16 caratteri: ne hai inseriti 15.<\/li>/);
    assert.match(html, /&lt;b&gt;Taglia&lt;\/b&gt;/);
    assert.equal(html.match(/<li>/g).length, 2);
});

test('without field messages the dialog keeps the generic text', () => {
    assert.match(invalidFieldsHtml([]), /Ops, sembra ci siano degli errori/);
    assert.match(invalidFieldsHtml([{field: 'a', message: 'Campo x'}]), /Correggi il campo evidenziato/);
});
