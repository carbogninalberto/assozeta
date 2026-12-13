// State and request helpers for the owner-only MinIO/Garage switch.

const BACKENDS = new Set(['minio', 'garage']);

export function storageName(backend) {
    if (backend === 'minio') return 'MinIO';
    if (backend === 'garage') return 'Garage';
    return 'Non rilevato';
}

// `storage` is absent on runners that predate the endpoint. Keep that
// distinct from an available runner whose backend has not been configured.
export function storageStatus(available, storage) {
    if (!available) return {kind: 'unavailable', backend: null, canSwitch: false, reason: ''};
    if (!storage || typeof storage !== 'object') return {kind: 'unsupported', backend: null, canSwitch: false, reason: ''};
    return {
        kind: 'ready',
        backend: BACKENDS.has(storage.backend) ? storage.backend : null,
        canSwitch: storage.can_switch === true,
        reason: typeof storage.reason === 'string' ? storage.reason : '',
    };
}

export function storageSwitchBody(requestId, target, password) {
    return {request_id: requestId, target, password};
}

// A lost response may follow acceptance. Reuse the same id for the same
// target; a new target is only sent after the earlier request was resolved.
export function nextStorageRequest(pending, target, createId) {
    if (pending?.target === target) return pending;
    return {id: createId(), target, ambiguous: false};
}

export function storageFailure(error) {
    const status = Number(error?.status);
    if (!status || status >= 500) {
        return {
            ambiguous: true,
            message: 'Esito non confermato: l’app può essere in manutenzione. Riprova con la stessa richiesta o attendi lo stato del servizio.',
        };
    }
    return {ambiguous: false, message: error?.message || 'Cambio archivio non avviato. Riprova.'};
}

export function operationForRequest(runner, requestId) {
    if (!requestId) return null;
    return [runner?.active, ...(runner?.history || [])]
        .find(operation => operation?.request_id === requestId && operation.kind === 'storage_switch') || null;
}
