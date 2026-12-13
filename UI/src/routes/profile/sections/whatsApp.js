export const events = [
    {key: 'payment', label: 'Pagamenti',
        help: 'Se il pagamento è segnato come pagato a mano, riceve l’account che lo conferma, anche quando il testo cita un associato. Per Stripe riceve l’utente del pagamento.',
        sample: "Pagamento di € 40,00. Pagamento dell'associato Giulia Rossi."},
    {key: 'subscription', label: 'Abbonamenti',
        help: 'Riceve l’utente della notifica di iscrizione, che può essere diverso dall’associato. Per il rinnovo rapido riceve chi lo registra. Per il trasferimento riceve il nuovo titolare.',
        sample: 'Nuova Iscrizione aggiunta per Giulia Rossi.'},
];

export const credentials = [
    {key: 'access_token', label: 'Token di accesso',
        help: 'In Meta usa un token con permessi di messaggistica e gestione WhatsApp. Il token di prova scade.'},
    {key: 'app_secret', label: 'Segreto app Meta',
        help: 'In Impostazioni app → Di base. Serve a verificare la firma delle ricevute.'},
    {key: 'webhook_verify_token', label: 'Token di verifica webhook',
        help: 'Scegli un valore privato e copialo anche in Meta quando registri il webhook.'},
];

export function whatsAppDraft(config) {
    let source;
    try {
        source = JSON.parse(config.notification_routes === undefined ? '{}' : config.notification_routes);
    } catch {
        source = null;
    }
    const invalid = !source || typeof source !== 'object' || Array.isArray(source);
    const entries = invalid ? [] : Object.entries(source);
    const valid = entries.filter(([key, route]) => key && typeof route === 'string'
        && (route === 'text' || /^[a-z0-9_]+\/[a-zA-Z0-9_]+(?:\/message)?$/.test(route)));
    const otherRoutes = Object.fromEntries(valid);
    const routes = {};
    for (const {key} of events) {
        routes[key] = otherRoutes[key] || '';
        delete otherRoutes[key];
    }
    return {
        enabled: config.enabled, phone_number_id: config.phone_number_id, business_account_id: config.business_account_id,
        routes, otherRoutes, invalidRoutes: invalid || entries.length !== valid.length, replaceInvalid: false,
        secrets: Object.fromEntries(credentials.map(({key}) => [key, ''])),
        clear: Object.fromEntries(credentials.map(({key}) => [key, false])),
    };
}

export function templateRoute(t) {
    return t.name + '/' + t.language + (t.parameter_count ? '/message' : '');
}

export function whatsAppPayload(draft) {
    if (draft.invalidRoutes && !draft.replaceInvalid) throw new Error('Conferma la sostituzione delle regole non leggibili.');
    const routes = {...draft.otherRoutes, ...Object.fromEntries(Object.entries(draft.routes).filter(([, value]) => value))};
    return {
        enabled: draft.enabled, phone_number_id: draft.phone_number_id, business_account_id: draft.business_account_id,
        notification_routes: JSON.stringify(routes), clear_secrets: credentials.filter(({key}) => draft.clear[key]).map(({key}) => key),
        ...Object.fromEntries(Object.entries(draft.secrets).filter(([, value]) => value)),
    };
}

export function renderTemplate(body, parameters) {
    return body.replace(/\{\{([0-9]+)\}\}/g, (key, number) => parameters[Number(number) - 1] || key);
}

export const reviewStatus = {
    APPROVED: 'Approvato', PENDING: 'In revisione', REJECTED: 'Rifiutato', PAUSED: 'In pausa', DISABLED: 'Disattivato',
};

export const deliveryStatus = {
    queued: 'In coda', sent: 'Accettato da Meta', delivered: 'Consegnato', read: 'Letto',
    failed: 'Non riuscito', unknown: 'Esito incerto, verifica prima di riprovare',
};

export function deliveryHelp(code) {
    if (!code) return '';
    const messages = {
        sender_changed: 'Mittente cambiato. Prepara una nuova anteprima.',
        invalid_recipient: 'Controlla il numero e il prefisso internazionale.',
        configuration: 'Verifica il mittente e le regole.',
        invalid_parameters: 'Verifica i parametri del modello.',
        190: 'Rinnova il token di accesso.', 131005: 'Verifica i permessi del token.',
        131026: 'Controlla il recapito del destinatario.', 131047: 'Usa un modello approvato fuori dalla finestra di assistenza.',
        132000: 'Verifica il numero di parametri.', 132001: 'Controlla modello e lingua in Meta.',
    };
    return messages[code] || 'Controlla i dettagli in WhatsApp Manager.';
}
