import test from 'node:test';
import assert from 'node:assert/strict';
import {
    capError,
    capValidators,
    isForeignResidence,
    isValidItalianTaxCode,
    memberDataIssues,
    taxCodeError,
    taxCodeInputsMissing,
    taxCodeValidators,
} from './taxCodeValidation.js';

const VALID = 'RSSMRA80A01H501U';

test('valid tax codes pass regardless of case and surrounding spaces', () => {
    assert.equal(taxCodeError(VALID), null);
    assert.equal(taxCodeError(` ${VALID.toLowerCase()} `), null);
    assert.equal(isValidItalianTaxCode(VALID), true);
});

test('invalid tax codes get a message that says what is wrong', () => {
    assert.match(taxCodeError(VALID.slice(0, 15)), /16 caratteri: ne hai inseriti 15/);
    assert.match(taxCodeError('RSSMRA80Z01H501U'), /formato valido/);
    assert.match(taxCodeError(`${VALID.slice(0, 15)}X`), /ultimo carattere/);
    assert.equal(isValidItalianTaxCode(`${VALID.slice(0, 15)}X`), false);
});

test('an empty tax code is required unless the person has no Italian one', () => {
    assert.match(taxCodeError(''), /obbligatorio.*codice fiscale italiano/);
    assert.equal(taxCodeError('', {withoutTaxCode: true}), null);
    assert.equal(taxCodeError(null, {required: false}), null);
    assert.equal(taxCodeError('', {requiredMessage: 'custom'}), 'custom');
});

test('form validators read the no-tax-code choice at validation time', () => {
    let withoutTaxCode = false;
    const {callback} = taxCodeValidators(() => withoutTaxCode).callback;
    assert.equal(callback({value: ''}).valid, false);
    withoutTaxCode = true;
    assert.deepEqual(callback({value: ''}), {valid: true});
    assert.equal(callback({value: 'ABC'}).valid, false);
});

test('CAP follows the backend rule: empty or five digits, optional abroad', () => {
    assert.equal(capError('37100'), null);
    assert.match(capError(''), /obbligatorio/);
    assert.match(capError('3710'), /5 cifre/);
    assert.equal(capError('', {required: false}), null);
    assert.match(capError('SW1A 1AA', {required: false}), /lascia vuoto/);
    const {callback} = capValidators(() => true).callback;
    assert.deepEqual(callback({value: ''}), {valid: true});
});

test('family members without an Italian tax code are complete', () => {
    const member = {
        first_name: 'Anna',
        last_name: 'Test',
        born_date: '01/02/2003',
        born_city: 'Berlino',
        address: 'Via Prova 1',
        address_city: 'Berlino',
        address_cap: '',
        tax_code: '',
    };
    assert.deepEqual(memberDataIssues(member, {withoutTaxCode: true}), []);
    const issues = memberDataIssues(member);
    assert.equal(issues.length, 2);
    assert.match(issues[0], /codice fiscale/);
    assert.match(issues[1], /CAP/);
    assert.deepEqual(memberDataIssues({...member, first_name: '', tax_code: VALID, address_cap: '10100'}), [
        'Mancano: nome.',
    ]);
});

test('tax code generation names the missing inputs', () => {
    const data = {first_name: 'Anna', last_name: 'Test', sex: 'F', born_date: '', born_city: 'Roma'};
    assert.deepEqual(taxCodeInputsMissing(data), ['data di nascita']);
    assert.deepEqual(taxCodeInputsMissing({...data, born_date: '01/02/2003', sex: 'A'}), ['sesso']);
    assert.deepEqual(taxCodeInputsMissing({...data, born_date: '01/02/2003'}), []);
});

test('foreign residence is anything other than Italy', () => {
    assert.equal(isForeignResidence('Italia'), false);
    assert.equal(isForeignResidence(' italy '), false);
    assert.equal(isForeignResidence(''), false);
    assert.equal(isForeignResidence(null), false);
    assert.equal(isForeignResidence('Germania'), true);
});
