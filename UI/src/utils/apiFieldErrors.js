// Turns a DRF-style validation body ({field: ["message", ...]}) into readable lines
// such as "Data stipula contratto: La data è in un formato errato.", so a failed
// save tells the user which field to fix instead of a generic error.
export function apiFieldErrorLines(body, labels = {}) {
    if (!body || typeof body !== 'object' || Array.isArray(body)) return [];
    const lines = [];
    for (const [field, value] of Object.entries(body)) {
        const messages = (Array.isArray(value) ? value : [value]).filter(
            message => typeof message === 'string' && message.trim()
        );
        if (!messages.length) continue;
        const label = labels[field];
        if (field === 'msg' || field === 'detail' || field === 'non_field_errors') {
            lines.push(...messages);
        } else {
            lines.push(`${label || field}: ${messages.join(' ')}`);
        }
    }
    return lines;
}

// Field names with a server error, for highlighting the matching inputs.
export function apiErrorFields(body) {
    if (!body || typeof body !== 'object' || Array.isArray(body)) return [];
    return Object.keys(body).filter(field => !['msg', 'detail', 'non_field_errors'].includes(field));
}
