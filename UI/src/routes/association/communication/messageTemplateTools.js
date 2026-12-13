export const variables = {
    customer_name: ['Nome e cognome', 'Giulia Rossi'],
    association_name: ['Associazione', 'ASD Aurora'],
    date: ['Data', '2026-12-15'],
    time: ['Ora', '18:30'],
    link: ['Link', 'https://example.org/info'],
};

export const fieldNames = {
    name: 'Nome modello', channel: 'Canale', locale: 'Lingua', body: 'Testo', subject: 'Oggetto',
    whatsapp_template: 'Modello Meta', recipient: 'Destinatario', date: 'Data', time: 'Ora', link: 'Link',
};

export function resolveTemplate(templates, locale, id) {
    if (id) return templates.find(row => row.id === id);
    for (const language of [locale, locale.split('-')[0], 'it']) {
        const match = templates.find(row => row.is_default && row.locale === language);
        if (match) return match;
    }
}

export function variableNames(text) {
    return [...text.matchAll(/\{\{[ \t]*([a-z_]+)[ \t]*\}\}/g)].map(match => match[1]);
}

export const translationKey = item => item.name + '/' + item.language;

export function translatedBody(body, parameters) {
    return body.replace(/\{\{(\d+)\}\}/g, (_, position) => parameters[Number(position) - 1] ?? '');
}

export function mapVariables(body, names) {
    return translatedBody(body, names.map(name => '{{' + name + '}}'));
}

export function parameterError(body, parameters) {
    if (parameters.some(value => !value.trim() || /[\x00-\x1f]| {5}/.test(value)))
        return 'Usa testo su una riga per ogni parametro, senza tabulazioni o più di quattro spazi consecutivi.';
    return [...body].length > 1024 ? 'Il testo completo del modello Meta supera i 1024 caratteri.' : '';
}
