import test from 'node:test';
import assert from 'node:assert/strict';

import {describeEventMove, formatEventSlot, sameEventSlot, validateEventSlot} from './calendarEventMove.js';

const timeZone = 'Europe/Rome';

test('formats timed and all-day slots in Italian', () => {
    const slot = formatEventSlot('2026-12-01T17:00:00Z', '2026-12-01T18:00:00Z', {timeZone});
    assert.match(slot, /1 dic 2026/);
    assert.match(slot, /18:00–19:00$/);
    assert.doesNotMatch(formatEventSlot('2026-12-01T17:00:00Z', null, {allDay: true, timeZone}), /:/);
    assert.equal(formatEventSlot(null), '');
});

test('describes a move from the old slot to the new one', () => {
    const text = describeEventMove(
        {
            title: 'Lezione',
            oldStart: '2026-12-01T17:00:00Z',
            oldEnd: '2026-12-01T18:00:00Z',
            newStart: '2026-12-02T17:00:00Z',
            newEnd: '2026-12-02T18:00:00Z',
        },
        {timeZone}
    );
    assert.match(text, /^Spostare «Lezione» da .*1 dic 2026, 18:00–19:00 a .*2 dic 2026, 18:00–19:00\?$/);
});

test('detects unchanged slots', () => {
    const a = {start: new Date('2026-12-01T17:00:00Z'), end: new Date('2026-12-01T18:00:00Z')};
    assert.equal(sameEventSlot(a, {start: '2026-12-01T17:00:00Z', end: '2026-12-01T18:00:00Z'}), true);
    assert.equal(sameEventSlot(a, {start: '2026-12-02T17:00:00Z', end: '2026-12-02T18:00:00Z'}), false);
});

test('validates edited start and end', () => {
    assert.equal(validateEventSlot('2026-12-01T18:00', '2026-12-01T19:00'), null);
    assert.match(validateEventSlot('', '2026-12-01T19:00'), /inizio/);
    assert.match(validateEventSlot('2026-12-01T18:00', '2026-12-01T17:00'), /successiva/);
    assert.equal(validateEventSlot('2026-12-01', null, {allDay: true}), null);
});
