import {apiFetch} from 'utils/ApiMiddleware';
import {fieldNames} from './messageTemplateTools';

export const messageChannels = {email: 'Email', whatsapp: 'WhatsApp', sms: 'SMS'};

export async function messageTemplateRequest(url, method = 'GET', body) {
    const result = await apiFetch(url, {
        method,
        ...(body !== undefined ? {body: JSON.stringify(body)} : {}),
    });
    if (result.status === 204) return;
    if (result.error) {
        const details = result.response;
        const message = details && typeof details === 'object' && Object.values(details).flat().find(
            value => typeof value === 'string'
        );
        const field = details && Object.keys(details).find(key => Object.hasOwn(fieldNames, key));
        const prefix = field ? fieldNames[field] + ' · ' : '';
        throw Object.assign(new Error(prefix + (message || 'Operazione non riuscita. Riprova.')), {status: result.status, field});
    }
    return result.response;
}
