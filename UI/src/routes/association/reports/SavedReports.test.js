import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

test('Report salvati explains that new reports need the AI agent when it is not configured', () => {
    const source = readFileSync(new URL('./SavedReports.svelte', import.meta.url), 'utf8');
    const notice = source.match(/\{#if !\$aiEnabled\}([\s\S]*?)\{\/if\}/);
    assert.ok(notice, 'a block shown when AI is disabled');
    assert.match(notice[1], /saved-reports-ai-missing/);
    assert.match(notice[1], /Agente AI non configurato/);
});
