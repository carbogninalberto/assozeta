import assert from 'node:assert/strict';
import {test} from 'node:test';
import {selectAria} from './selectAria.js';

test('selection is announced in Italian and never as "undefined"', () => {
    assert.equal(selectAria.ariaValues('Palestra comunale'), 'Selezionato: Palestra comunale.');
    assert.equal(selectAria.ariaValues(undefined), '');
    assert.equal(selectAria.ariaValues(''), '');
});

test('open list announces the focused option and the result count', () => {
    assert.equal(selectAria.ariaListOpen('Palestra', 3), 'Opzione Palestra. 3 risultati disponibili.');
    assert.equal(selectAria.ariaListOpen('Palestra', 1), 'Opzione Palestra. 1 risultato disponibile.');
    assert.equal(selectAria.ariaListOpen(undefined, 2), '2 risultati disponibili.');
});

test('focus hint is Italian', () => {
    assert.doesNotMatch(selectAria.ariaFocused(), /Select is focused/);
    assert.match(selectAria.ariaFocused(), /filtrare/);
});
