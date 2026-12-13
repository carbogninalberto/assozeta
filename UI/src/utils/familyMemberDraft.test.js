import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import {cloneMember, isMemberDirty, memberSnapshot} from './familyMemberDraft.js';

const read = path => fs.readFileSync(new URL(path, import.meta.url), 'utf8');

function member() {
    return {
        associate_data: {first_name: '', last_name: '', born_date: ''},
        additional_fields: [{type: 'text', props: {id: 'f1', value: ''}, component: function Field() {}}],
        signature: {there_is_signature: false, data: ''},
    };
}

test('editing the copy leaves the listed member untouched', () => {
    const listed = member();
    const draft = cloneMember(listed);
    draft.associate_data.first_name = 'Changed';
    draft.additional_fields[0].props.value = 'x';
    assert.equal(listed.associate_data.first_name, '');
    assert.equal(listed.additional_fields[0].props.value, '');
});

test('the copy is dirty only once the member data changes', () => {
    const draft = cloneMember(member());
    const snapshot = memberSnapshot(draft);
    assert.equal(isMemberDirty(snapshot, draft), false);
    // The form builder re-attaches its component: not a change of data.
    draft.additional_fields[0].component = function Other() {};
    assert.equal(isMemberDirty(snapshot, draft), false);
    draft.signature = {there_is_signature: true, data: 'data:image/png;base64,AAAA'};
    assert.equal(isMemberDirty(snapshot, draft), true);
});

for (const flow of ['subscribe-multiple', 'subscribefamily']) {
    test(`${flow}: the drawer saves with a button and closing adds nothing`, () => {
        const drawer = read(`../routes/${flow}/MemberDrawer.svelte`);
        assert.match(drawer, /dispatch\('save', draft\)/);
        assert.match(drawer, /beforeClose=\{confirmDiscard\}/);
        assert.match(drawer, />\s*Salva\s*</);
        const step = read(`../routes/${flow}/wizard/StepFamily.svelte`);
        // The list changes only on save; a closed drawer is a cancel.
        assert.doesNotMatch(step, /drawer\.\$on\('close'/);
        assert.match(step, /\$on\('save'/);
        assert.match(step, /\$on\('cancel', release\)/);
        assert.doesNotMatch(step, /born_date: '01\/01\/2000'/);
    });
}
