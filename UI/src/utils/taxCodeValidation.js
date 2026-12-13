// Italian tax code (codice fiscale) checks shared by the enrollment forms.
// The backend stores tax_code as an optional field, so a person without an
// Italian tax code (e.g. a foreign resident) enrolls with an empty one.

export const NO_TAX_CODE_LABEL = 'Non ho un codice fiscale italiano (es. residente all’estero)';
export const NO_TAX_CODE_HINT =
    'Puoi completare l’iscrizione senza codice fiscale. Se in futuro ne otterrai uno, comunicalo all’associazione.';

// Format with omocodia (digits replaced by letters) and valid month/day codes.
const TAX_CODE_FORMAT =
    /^(?:[A-Z][AEIOU][AEIOUX]|[AEIOU]X{2}|[B-DF-HJ-NP-TV-Z]{2}[A-Z]){2}(?:[\dLMNP-V]{2}(?:[A-EHLMPR-T](?:[04LQ][1-9MNP-V]|[15MR][\dLMNP-V]|[26NS][0-8LMNP-U])|[DHPS][37PT][0L]|[ACELMRT][37PT][01LM]|[AC-EHLMPR-T][26NS][9V])|(?:[02468LNQSU][048LQU]|[13579MPRTV][26NS])B[26NS][9V])(?:[A-MZ][1-9MNP-V][\dLMNP-V]{2}|[A-M][0L](?:[1-9MNP-V][\dLMNP-V]|[0L][1-9MNP-V]))[A-Z]$/;

const ODD_VALUES = [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23];

function charIndex(char) {
    return /\d/.test(char) ? Number(char) : char.charCodeAt(0) - 65;
}

export function normalizeTaxCode(value) {
    return String(value ?? '').trim().toUpperCase();
}

export function taxCodeCheckChar(code) {
    let sum = 0;
    for (let i = 0; i < 15; i++) {
        const index = charIndex(code[i]);
        sum += i % 2 === 0 ? ODD_VALUES[index] : index;
    }
    return String.fromCharCode(65 + (sum % 26));
}

export function isItalianTaxCodeFormat(value) {
    return TAX_CODE_FORMAT.test(normalizeTaxCode(value));
}

export function isValidItalianTaxCode(value) {
    const code = normalizeTaxCode(value);
    return TAX_CODE_FORMAT.test(code) && taxCodeCheckChar(code) === code[15];
}

// Returns null when the value is acceptable, otherwise a specific Italian message.
const REQUIRED_MESSAGE =
    'Il codice fiscale è obbligatorio. Se non hai un codice fiscale italiano, seleziona l’opzione sotto il campo.';

export function taxCodeError(value, {withoutTaxCode = false, required = true, requiredMessage = REQUIRED_MESSAGE} = {}) {
    const code = normalizeTaxCode(value);
    if (code === '') {
        if (withoutTaxCode || !required) return null;
        return requiredMessage;
    }
    if (code.length !== 16) {
        return `Il codice fiscale deve avere 16 caratteri: ne hai inseriti ${code.length}.`;
    }
    if (!TAX_CODE_FORMAT.test(code)) {
        return 'Il codice fiscale non è in un formato valido: controlla lettere e numeri.';
    }
    if (taxCodeCheckChar(code) !== code[15]) {
        return 'Il codice fiscale non è corretto: l’ultimo carattere non corrisponde agli altri. Controlla di averlo scritto bene.';
    }
    return null;
}

// The backend accepts an empty CAP or exactly five digits.
export function capError(value, {required = true} = {}) {
    const cap = String(value ?? '').trim();
    if (cap === '') return required ? 'Il CAP di residenza è obbligatorio.' : null;
    if (!/^\d{5}$/.test(cap)) {
        return required
            ? 'Il CAP deve essere di 5 cifre.'
            : 'Il CAP deve essere di 5 cifre. Se il tuo codice postale estero ha un formato diverso, lascia vuoto il campo.';
    }
    return null;
}

function callbackValidator(check) {
    return {
        callback: {
            message: 'Campo non valido.',
            callback: input => {
                const message = check(input.value);
                return message ? {valid: false, message} : {valid: true};
            },
        },
    };
}

// FormValidation validators for a tax code input; withoutTaxCode is read on
// every validation so the checkbox can change after the form is set up.
export function taxCodeValidators(withoutTaxCode = () => false, options = {}) {
    return callbackValidator(value => taxCodeError(value, {...options, withoutTaxCode: withoutTaxCode()}));
}

// Back office records keep the country of residence (default "Italia"); a
// person living abroad may have no Italian tax code or CAP.
export function isForeignResidence(country) {
    const value = String(country ?? '').trim().toLowerCase();
    return value !== '' && !['italia', 'italy', 'it'].includes(value);
}

export function capValidators(optional = () => false) {
    return callbackValidator(value => capError(value, {required: !optional()}));
}

// The fields the backend needs to calculate a tax code, as labels for a message.
export function taxCodeInputsMissing(data = {}) {
    return [
        ['first_name', 'nome'],
        ['last_name', 'cognome'],
        ['sex', 'sesso'],
        ['born_date', 'data di nascita'],
        ['born_city', 'luogo di nascita'],
    ]
        .filter(([key]) => !String(data?.[key] ?? '').trim() || (key === 'sex' && !['M', 'F'].includes(String(data.sex).toUpperCase())))
        .map(([, label]) => label);
}

// Reasons a family/multiple enrollment entry is not ready, in form order.
export function memberDataIssues(associate = {}, {withoutTaxCode = false} = {}) {
    const issues = [];
    const missing = [
        ['first_name', 'nome'],
        ['last_name', 'cognome'],
        ['born_date', 'data di nascita'],
        ['born_city', 'luogo di nascita'],
        ['address', 'indirizzo di residenza'],
        ['address_city', 'città di residenza'],
    ]
        .filter(([key]) => !String(associate[key] ?? '').trim())
        .map(([, label]) => label);
    if (missing.length) issues.push(`Mancano: ${missing.join(', ')}.`);

    const taxCode = taxCodeError(associate.tax_code, {withoutTaxCode});
    if (taxCode) issues.push(taxCode);

    const cap = capError(associate.address_cap, {required: !withoutTaxCode});
    if (cap) issues.push(cap);

    if (associate.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(associate.email)) {
        issues.push("L'indirizzo email non è valido.");
    }
    if (associate.phone && !/^[0-9]{10}$/.test(associate.phone)) {
        issues.push('Il numero di cellulare deve avere 10 cifre.');
    }
    if (associate.born_date && !/^[0-9]{2}\/[0-9]{2}\/[0-9]{4}$/.test(associate.born_date)) {
        issues.push('La data di nascita deve essere nel formato GG/MM/AAAA.');
    }
    return issues;
}
