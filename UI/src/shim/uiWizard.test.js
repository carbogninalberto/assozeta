import test from 'node:test';
import assert from 'node:assert/strict';
import {UiWizard} from './ui.js';

function wizardElement(steps) {
    const nodes = Array.from({length: steps}, () => ({attributes: {}, setAttribute(name, value) { this.attributes[name] = value; },
        addEventListener() {}}));
    return {
        setAttribute() {},
        querySelectorAll(selector) {
            if (selector === '.wizard-step' || selector.includes('step-content') || selector === '[data-wizard-type="step"]') return nodes;
            return [];
        },
    };
}

// The wizard pages' 'change' handler: validate asynchronously, then goTo(getNewStep()) when valid.
function validatingWizard(results) {
    const wizard = new UiWizard(wizardElement(3), {startStep: 1, clickableSteps: false});
    const pending = [];
    wizard.on('change', w => {
        if (w.getStep() > w.getNewStep()) return undefined;
        const valid = results.shift();
        pending.push(Promise.resolve().then(() => { if (valid) w.goTo(w.getNewStep()); }));
        return false;
    });
    return {wizard, settle: () => Promise.all(pending.splice(0))};
}

test('a second Continua after a refused step validates again instead of advancing', async () => {
    const {wizard, settle} = validatingWizard([false, false, true]);
    wizard.next();
    await settle();
    assert.equal(wizard.getStep(), 1);
    wizard.next();
    await settle();
    assert.equal(wizard.getStep(), 1);
    wizard.next();
    await settle();
    assert.equal(wizard.getStep(), 2);
});

test('a double click while validating does not skip the validation', async () => {
    const {wizard, settle} = validatingWizard([false, false]);
    wizard.next();
    wizard.next();
    await settle();
    assert.equal(wizard.getStep(), 1);
});

test('going back needs no validation', async () => {
    const {wizard, settle} = validatingWizard([true]);
    wizard.next();
    await settle();
    assert.equal(wizard.getStep(), 2);
    wizard.previous();
    assert.equal(wizard.getStep(), 1);
});
