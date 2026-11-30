const DISPLAY_DATE = /^(\d{2})\/(\d{2})\/(\d{4})$/;
const API_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

function isRealDate(year, month, day) {
    const date = new Date(Date.UTC(year, month - 1, day));
    return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

export function normalizeDateForApi(value) {
    if (!value) return null;

    const text = String(value).trim();
    let match = text.match(API_DATE);
    if (match) {
        const [, year, month, day] = match;
        return isRealDate(Number(year), Number(month), Number(day)) ? `${year}-${month}-${day}` : null;
    }

    match = text.match(DISPLAY_DATE);
    if (!match) return null;

    const [, day, month, year] = match;
    return isRealDate(Number(year), Number(month), Number(day)) ? `${year}-${month}-${day}` : null;
}

/**
 * A birth date as the member forms store it (DD/MM/YYYY, '' when empty or not a real date)
 * and whether that date makes the person a minor today.
 */
export function bornDateState(value, today = new Date()) {
    const date = normalizeDateForApi(value);
    if (!date) return {born_date: '', is_minor: false};
    const [year, month, day] = date.split('-');
    let age = today.getFullYear() - Number(year);
    const monthNow = today.getMonth() + 1;
    if (monthNow < Number(month) || (monthNow === Number(month) && today.getDate() < Number(day))) age -= 1;
    return {born_date: `${day}/${month}/${year}`, is_minor: age >= 0 && age < 18};
}

// Optional date inputs: empty or unparseable values become null (never "Invalid date"),
// valid ones use the DD/MM/YYYY format the instructor endpoints expect.
export function optionalDisplayDateForApi(value) {
    const isoDate = normalizeDateForApi(value);
    if (!isoDate) return null;
    const [year, month, day] = isoDate.split('-');
    return `${day}/${month}/${year}`;
}

export function recurringDates(startValue, endValue, weekdayNames) {
    const start = normalizeDateForApi(startValue);
    const end = normalizeDateForApi(endValue);
    if (!start || !end || !weekdayNames?.length) return [];

    const weekdays = {
        sunday: 0,
        monday: 1,
        tuesday: 2,
        wednesday: 3,
        thursday: 4,
        friday: 5,
        saturday: 6,
    };
    const selectedWeekdays = new Set(weekdayNames.map(name => weekdays[name]).filter(day => day !== undefined));
    const cursor = new Date(`${start}T12:00:00Z`);
    const lastDate = new Date(`${end}T12:00:00Z`);
    const dates = [];

    // The UI explicitly describes the end date as excluded.
    while (cursor < lastDate) {
        if (selectedWeekdays.has(cursor.getUTCDay())) dates.push(cursor.toISOString().slice(0, 10));
        cursor.setUTCDate(cursor.getUTCDate() + 1);
    }

    return dates;
}
