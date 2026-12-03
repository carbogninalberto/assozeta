const ADDRESS = '[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}';

// A comma-separated list of addresses; spaces around the commas are allowed.
export const EMAIL_LIST_PATTERN = new RegExp(`^\\s*${ADDRESS}(\\s*,\\s*${ADDRESS})*\\s*$`);

// The list as the API expects it: addresses joined by bare commas.
export function normalizeEmailList(value) {
    return String(value ?? '')
        .split(',')
        .map(address => address.trim())
        .join(',');
}

// The form data with its email list normalized, when it has one.
export function withNormalizedEmailList(data) {
    if (!data || typeof data.email !== 'string') return data;
    return {...data, email: normalizeEmailList(data.email)};
}
