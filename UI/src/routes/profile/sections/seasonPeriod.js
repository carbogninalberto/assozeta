// Summary of a yearly period (fiscal year or sports season) shown in
// Impostazioni generali. Month names are lowercase because they appear
// mid-sentence ("inizierà il 1 gennaio e terminerà il 31 dicembre").

export const MONTHS = [
    {label: 'Gennaio', name: 1, days: 31},
    {label: 'Febbraio', name: 2, days: 28},
    {label: 'Marzo', name: 3, days: 31},
    {label: 'Aprile', name: 4, days: 30},
    {label: 'Maggio', name: 5, days: 31},
    {label: 'Giugno', name: 6, days: 30},
    {label: 'Luglio', name: 7, days: 31},
    {label: 'Agosto', name: 8, days: 31},
    {label: 'Settembre', name: 9, days: 30},
    {label: 'Ottobre', name: 10, days: 31},
    {label: 'Novembre', name: 11, days: 30},
    {label: 'Dicembre', name: 12, days: 31},
];

const monthAt = month => MONTHS.find(m => m.name === Number(month));

export function formatDayMonth(day, month) {
    const m = monthAt(month);
    if (!m || !day) return '';
    return `${Number(day)} ${m.label.toLowerCase()}`;
}

// Day before the start date, one year later (or the custom end date when given).
export function periodEnd(startDay, startMonth, custom = null) {
    if (custom) return {day: Number(custom.day), month: Number(custom.month)};
    const day = Number(startDay);
    const month = Number(startMonth);
    if (day > 1) return {day: day - 1, month};
    const previous = month > 1 ? monthAt(month - 1) : MONTHS[11];
    return {day: previous.days, month: previous.name};
}

// The period ends in the following calendar year unless it fits inside the
// start year (e.g. 1 January - 31 December).
export function endsNextYear(startDay, startMonth, end) {
    const start = Number(startMonth) * 100 + Number(startDay);
    const finish = Number(end.month) * 100 + Number(end.day);
    return finish < start;
}

export function periodSummary(startDay, startMonth, custom = null) {
    const end = periodEnd(startDay, startMonth, custom);
    return {
        start: formatDayMonth(startDay, startMonth),
        end: formatDayMonth(end.day, end.month),
        nextYear: endsNextYear(startDay, startMonth, end),
    };
}
