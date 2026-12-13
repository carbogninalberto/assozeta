import test from 'node:test';
import assert from 'node:assert/strict';
import {mapVariables, parameterError, resolveTemplate, translatedBody, variableNames} from './messageTemplateTools.js';

test('defaults follow the locale, language and Italian fallback, with explicit choices taking precedence', () => {
    const rows = ['it', 'en', 'en-gb'].map(locale => ({locale, id: locale, is_default: true}));
    assert.equal(resolveTemplate(rows, 'en-gb').id, 'en-gb');
    assert.equal(resolveTemplate(rows, 'en-us').id, 'en');
    assert.equal(resolveTemplate(rows, 'fr').id, 'it');
    assert.equal(resolveTemplate(rows, 'en-gb', 'it').id, 'it');
    assert.equal(resolveTemplate(rows, 'it', 'missing'), undefined);
});

test('each approved position maps to an editable parameter without interpreting the replacement', () => {
    const body = 'Ciao {{1}}, alle {{2}}. {{3}}';
    const names = ['customer_name', 'time', 'link'];
    assert.deepEqual(variableNames(mapVariables(body, names)), names);
    const result = translatedBody(body, ['Giulia $& {{2}}', '18:30', 'https://example.org']);
    assert.equal(result, 'Ciao Giulia $& {{2}}, alle 18:30. https://example.org');
    assert.equal(translatedBody('Solo testo.', []), 'Solo testo.');
    assert.equal(parameterError(result, ['a', 'b', 'c']), '');
    for (const bad of ['', ' ', '\n', 'x\tx', 'a     b']) assert.ok(parameterError('ok', [bad]));
    assert.ok(parameterError('😀'.repeat(1025), ['a']));
    assert.equal(parameterError('😀'.repeat(1024), ['a']), '');
});
