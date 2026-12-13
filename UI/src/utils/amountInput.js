// Parses an amount typed in a form: "4", "4,5", "4,50" and "4.50" are all
// accepted (up to two decimals, comma or dot). Anything else is NaN.
const AMOUNT = /^\s*(\d{1,9})(?:[.,](\d{1,2}))?\s*$/;

export function parseAmountInput(value) {
    const match = AMOUNT.exec(String(value ?? ''));
    if (!match) return NaN;
    return parseFloat(`${match[1]}.${match[2] || '0'}`);
}

export function isPositiveAmountInput(value) {
    return parseAmountInput(value) > 0;
}

export const AMOUNT_INPUT_MESSAGE = 'Inserisci un importo maggiore di 0, ad esempio 4 o 4,50.';
