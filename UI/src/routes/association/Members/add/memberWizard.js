const ACCOUNT_FIELDS = ['first_name', 'last_name', 'email', 'phone'];

/** Step 2 starts from the new account's name, e-mail and phone; fields already filled are kept. */
export function prefillFromAccount(associate, account) {
    if (!account?.new_member || !account.new_member_info) return associate;
    const next = {...associate};
    for (const field of ACCOUNT_FIELDS) {
        const value = account.new_member_info[field];
        if (!String(next[field] ?? '').trim() && String(value ?? '').trim()) next[field] = value;
    }
    return next;
}

const FIELD_LABELS = {
    born_date: 'Data di nascita',
    associate_tutor_data: 'Tutore',
    first_name: 'Nome',
    last_name: 'Cognome',
    sex: 'Sesso',
    tax_code: 'Codice fiscale',
    email: 'Email',
    phone: 'Telefono',
    address_cap: 'CAP',
    data: 'Firma',
};

function messages(value) {
    if (Array.isArray(value)) return value.flatMap(messages);
    if (value && typeof value === 'object') return Object.values(value).flatMap(messages);
    return value === undefined || value === null || value === '' ? [] : [String(value)];
}

/** The text shown when saving a new member fails: the server's message or its field errors. */
export function saveErrorMessage(status, body) {
    if (status === 409 || body?.code === '409') return body?.msg || 'Questa iscrizione è già presente.';
    if (status === 400) {
        if (typeof body?.msg === 'string' && body.msg) return body.msg;
        if (Array.isArray(body)) {
            const text = messages(body).join(' ');
            if (text) return text;
        } else if (body && typeof body === 'object') {
            const text = Object.entries(body)
                .map(([field, value]) => {
                    const text = messages(value).join(' ');
                    return text ? `${FIELD_LABELS[field] || field}: ${text}` : '';
                })
                .filter(Boolean)
                .join(' ');
            if (text) return text;
        }
        return 'Alcuni dati inseriti non sono validi, ricontrollali.';
    }
    return "Non è stato possibile salvare l'iscrizione. Riprova tra qualche minuto.";
}

/** The response body as JSON, or null when it is not JSON (an HTML error page). */
export async function readJson(response) {
    try {
        return await response.json();
    } catch {
        return null;
    }
}
