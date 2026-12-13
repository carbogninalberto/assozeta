// Helpers for moving a calendar event (drag, resize or edit dialog): a readable
// "from -> to" summary for the confirmation, plus validation of edited dates.

function toDate(value) {
    if (!value) return null;
    const date = value instanceof Date ? value : new Date(value);
    return Number.isNaN(date.getTime()) ? null : date;
}

function formatter(options, timeZone) {
    return new Intl.DateTimeFormat('it-IT', timeZone ? {...options, timeZone} : options);
}

// "mar 1 dic 2026, 18:00–19:00", or "mar 1 dic 2026" for all-day events.
export function formatEventSlot(start, end, {allDay = false, timeZone} = {}) {
    const startDate = toDate(start);
    if (!startDate) return '';
    const day = formatter({weekday: 'short', day: 'numeric', month: 'short', year: 'numeric'}, timeZone).format(
        startDate
    );
    if (allDay) return day;
    const time = formatter({hour: '2-digit', minute: '2-digit', hour12: false}, timeZone);
    const endDate = toDate(end);
    return endDate ? `${day}, ${time.format(startDate)}–${time.format(endDate)}` : `${day}, ${time.format(startDate)}`;
}

export function describeEventMove({title, oldStart, oldEnd, newStart, newEnd, allDay = false}, {timeZone} = {}) {
    const name = title ? `«${title}»` : "l'evento";
    const from = formatEventSlot(oldStart, oldEnd, {allDay, timeZone});
    const to = formatEventSlot(newStart, newEnd, {allDay, timeZone});
    return `Spostare ${name} da ${from} a ${to}?`;
}

export function sameEventSlot(a, b) {
    const time = value => toDate(value)?.getTime() ?? null;
    return time(a.start) === time(b.start) && time(a.end) === time(b.end);
}

// Returns an Italian error message for edited start/end values, or null when valid.
export function validateEventSlot(start, end, {allDay = false} = {}) {
    const startDate = toDate(start);
    if (!startDate) return "Inserisci una data d'inizio valida.";
    if (allDay || !end) return null;
    const endDate = toDate(end);
    if (!endDate) return 'Inserisci una data di fine valida.';
    if (endDate <= startDate) return "La fine deve essere successiva all'inizio.";
    return null;
}
