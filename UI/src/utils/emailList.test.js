import assert from 'node:assert/strict';
import test from 'node:test';

import {EMAIL_LIST_PATTERN, normalizeEmailList, withNormalizedEmailList} from './emailList.js';

test('email lists accept spaces around the commas', () => {
    for (const value of [
        'uno@example.com',
        'uno@example.com,due@example.com',
        'uno@example.com, due@example.com, tre@example.com',
        ' uno@example.com ,due@example.com ',
        'uno@example.com,\ndue@example.com',
    ]) {
        assert.ok(EMAIL_LIST_PATTERN.test(value), value);
    }
});

test('email lists still reject malformed entries', () => {
    for (const value of ['', 'uno', 'uno@example.com,', 'uno@example.com,,due@example.com', 'uno@example.com due@example.com']) {
        assert.ok(!EMAIL_LIST_PATTERN.test(value), value);
    }
});

test('the list is sent with bare commas', () => {
    assert.equal(normalizeEmailList(' uno@example.com , due@example.com,\ttre@example.com '),
        'uno@example.com,due@example.com,tre@example.com');
    assert.deepEqual(withNormalizedEmailList({email: 'uno@example.com, due@example.com', subject: 's'}),
        {email: 'uno@example.com,due@example.com', subject: 's'});
    assert.deepEqual(withNormalizedEmailList({subject: 's'}), {subject: 's'});
});
