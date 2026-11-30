// Error dialog for a FormValidation form that names the fields to fix
// instead of a generic "something is wrong" message.

const GENERIC_MESSAGE = 'Ops, sembra ci siano degli errori, riprova per favore.';

function escapeHtml(value) {
    return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

export function invalidFieldsHtml(invalidFields = []) {
    const messages = [...new Set(invalidFields.map(item => item?.message).filter(Boolean))];
    if (!messages.length) return escapeHtml(GENERIC_MESSAGE);
    const intro = messages.length === 1 ? 'Correggi il campo evidenziato in rosso:' : 'Correggi i campi evidenziati in rosso:';
    const items = messages.map(message => `<li>${escapeHtml(message)}</li>`).join('');
    return `<p>${intro}</p><ul class="text-left pl-5 mb-0">${items}</ul>`;
}

export function showInvalidFieldsDialog(formValidator) {
    const invalidFields = formValidator?.getInvalidFields?.() || [];
    const first = invalidFields.find(item => item?.element)?.element;
    window.Swal?.fire({
        html: invalidFieldsHtml(invalidFields),
        icon: 'error',
        buttonsStyling: false,
        confirmButtonText: 'Ok, capito!',
        customClass: {
            confirmButton: 'btn font-weight-bold btn-light',
        },
    }).then(() => {
        if (!first) return;
        first.scrollIntoView?.({behavior: 'smooth', block: 'center'});
        first.focus?.({preventScroll: true});
    });
}
