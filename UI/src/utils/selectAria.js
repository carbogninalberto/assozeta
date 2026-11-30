// Italian screen-reader announcements for svelte-select, whose defaults are English
// ("Option undefined, selected."). Spread into <Select {...selectAria} />.

const present = value => value !== undefined && value !== null && String(value).trim() !== '';

export const selectAria = {
    ariaValues: values => (present(values) ? `Selezionato: ${values}.` : ''),
    ariaListOpen: (label, count) => {
        const results = count === 1 ? '1 risultato disponibile' : `${count} risultati disponibili`;
        return present(label) ? `Opzione ${label}. ${results}.` : `${results}.`;
    },
    ariaFocused: () => "Digita per filtrare l'elenco, premi freccia giù per aprirlo.",
};
