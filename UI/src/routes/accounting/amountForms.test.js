import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// The supplier invoice and account transfer forms accept "4", "4,5", "4,50" and "4.50".
for (const form of ['suppliersInvoice/SuppliersInvoiceList.svelte', 'accountsTransfer/AccountsTransfer.svelte']) {
    test(`${form} validates and parses the amount with the shared parser`, () => {
        const source = readFileSync(new URL(`./${form}`, import.meta.url), 'utf8');
        assert.match(source, /from\s*'utils\/amountInput\.js'/);
        assert.match(source, /isPositiveAmountInput\(input\.value\)/);
        assert.match(source, /data\.amount = parseAmountInput\(data\.amount\)/);
        assert.doesNotMatch(source, /\^\[0-9\]\{1,9\},\[0-9\]\{2\}\$/);
    });
}
