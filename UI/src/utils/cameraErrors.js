// User-facing (Italian) explanation for a camera that could not be started by the
// browser QR scanner. `error` is whatever getUserMedia / html5-qrcode rejected with:
// a DOMException-like object with a `name`, or a plain string.
export function cameraErrorMessage(error, {secureContext = true, hasMediaDevices = true} = {}) {
    if (!secureContext) {
        return 'La fotocamera è disponibile solo su una connessione sicura (https). Usa il check-in manuale qui sotto.';
    }
    if (!hasMediaDevices) {
        return 'Questo browser non permette di usare la fotocamera. Usa il check-in manuale qui sotto o prova con un altro browser.';
    }
    const name = typeof error === 'object' && error ? error.name : '';
    const text = typeof error === 'string' ? error : error?.message || '';
    if (name === 'NotAllowedError' || name === 'SecurityError' || /permission|denied/i.test(text)) {
        return "Accesso alla fotocamera negato. Consenti l'uso della fotocamera nelle impostazioni del browser e premi «Riprova», oppure usa il check-in manuale qui sotto.";
    }
    if (name === 'NotFoundError' || name === 'OverconstrainedError' || name === 'NO_CAMERA') {
        return 'Nessuna fotocamera trovata su questo dispositivo. Usa il check-in manuale qui sotto.';
    }
    if (name === 'NotReadableError' || name === 'AbortError') {
        return "La fotocamera è già in uso da un'altra applicazione. Chiudila e premi «Riprova», oppure usa il check-in manuale qui sotto.";
    }
    return 'Impossibile avviare la fotocamera. Premi «Riprova» oppure usa il check-in manuale qui sotto.';
}
