// A shared link must also work outside the instance, for example in a mail client.
export function resolvePublicUrl(value) {
    if (!value || /^[a-z][a-z\d+.-]*:/i.test(value)) return value;
    const origin = __bakney.env.DOMAIN || window.location.origin;
    return new URL(value, origin).href;
}
