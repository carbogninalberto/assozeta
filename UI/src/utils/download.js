export function downloadFile(filename, base64, filetype = 'text/csv') {
    const a = document.createElement("a");
    a.href = `data:${filetype};base64,${base64}`;
    a.download = filename;
    a.click();
    a.remove();
}

export function downloadCSV(filename, base64) {
    downloadFile(filename, base64, 'text/csv');
}

export function downloadPdf(url) {
    const token = localStorage.getItem('sessionToken').replaceAll('"', '');
    window.open(url +'?download=true&token=' + token, '_blank');
}

// Opens a stored document inline (a PDF in the browser viewer) in a new tab.
export function viewDocument(url) {
    const token = (localStorage.getItem('sessionToken') || '').replaceAll('"', '');
    window.open(url + '?download=false&token=' + token, '_blank');
}

// The file name in a Content-Disposition header (RFC 5987 filename* first).
export function filenameFromDisposition(header) {
    if (!header) return null;
    const extended = /filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)/.exec(header);
    if (extended) {
        try {
            return decodeURIComponent(extended[1].trim().replace(/^"|"$/g, ''));
        } catch {
            // fall back to the plain parameter
        }
    }
    const plain = /filename\s*=\s*("([^"]*)"|[^;]+)/.exec(header);
    if (!plain) return null;
    const name = (plain[2] ?? plain[1]).trim();
    return name || null;
}

const MIME_EXTENSIONS = {'application/pdf': '.pdf', 'image/png': '.png', 'image/jpeg': '.jpg', 'image/webp': '.webp'};

function isNativeApp() {
    return Boolean(globalThis.window?.Capacitor?.isNativePlatform?.());
}

// The saved file's name: `name` plus the stored file's extension, so a
// certificate is "certificato-medico.pdf" whatever the uploaded file was called.
export function documentFileName(serverName, name) {
    const extension = /\.[A-Za-z0-9]{1,8}$/.exec(serverName || '')?.[0]?.toLowerCase() || '';
    if (name) return name + extension;
    return serverName || 'documento';
}

// Saves a stored document without leaving a blank tab behind: the file is
// fetched with the session and handed to the browser as a download. The
// native app keeps opening it in the system viewer. Resolves to the saved
// file name; rejects when the server does not return the file.
export async function saveDocument(url, {name = null} = {}) {
    if (isNativeApp()) {
        downloadPdf(url);
        return null;
    }
    const res = await window.fetch(url + '?download=true', {headers: {Accept: '*/*'}});
    if (!res.ok) throw new Error(`download failed: ${res.status}`);
    const blob = await res.blob();
    const served = filenameFromDisposition(res.headers.get('Content-Disposition'))
        || `documento${MIME_EXTENSIONS[(blob.type || '').split(';')[0]] || ''}`;
    const filename = documentFileName(served, name);
    const href = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = href;
    a.download = filename;
    a.rel = 'noopener';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(href), 60_000);
    return filename;
}

export function downloadZip(filename, base64) {
    downloadFile(filename, base64, 'application/zip');
}

export function tryDownloadFile(res, filetype = 'text/csv') {
    if (res?.response?.data) {
        downloadFile(res.response.data.filename, res.response.data.file, filetype);
    } else {
        window.Swal?.fire({
            icon: 'error',
            title: 'Errore',
            text: 'Impossibile esportare i dati',
        });
    }
}

export function tryDownloadCSV(res) {
    tryDownloadFile(res, 'text/csv');
}
