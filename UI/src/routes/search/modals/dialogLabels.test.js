import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';

// One dialog is rendered per course/carnet: each must be named by its own title.
for (const [file, prefix] of [['AddToCourse.svelte', 'subscription-course'], ['BuyCarnetFor.svelte', 'subscription-carnet']]) {
    test(`${file}: every dialog is labelled by its own heading`, () => {
        const source = fs.readFileSync(new URL(file, import.meta.url), 'utf8');
        const title = `${prefix}-{id}-title`;
        assert.ok(source.includes(`aria-labelledby="${title}"`));
        assert.ok(source.includes(`<h5 class="modal-title" id="${title}">`));
        assert.doesNotMatch(source, /exampleModalLabel/);
    });
}

test('course roster: the two payment columns have distinct headers and per-row dialog labels', () => {
    const source = fs.readFileSync(
        new URL('../../association/course/overview/partials/course-subscriptions-list.svelte', import.meta.url), 'utf8');
    const titles = [...source.matchAll(/^\s+title: '([^']*)',$/gm)].map(match => match[1]);
    assert.equal(titles.filter(title => title === 'Pagamenti').length, 1);
    assert.ok(titles.includes('Stato quota'));
    assert.doesNotMatch(source, /exampleModalLabel/);
});
