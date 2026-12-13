// Pure helpers for the athlete side of the app (profile, course calendar, course cards).

const PERSONAL_FIELDS = [
    ['first_name', 'Nome'],
    ['last_name', 'Cognome'],
    ['tax_code', 'Codice fiscale'],
    ['born_date', 'Data di nascita'],
    ['born_city', 'Luogo di nascita'],
    ['phone', 'Telefono'],
    ['email', 'Email'],
    ['address', 'Indirizzo'],
    ['address_cap', 'CAP'],
    ['address_city', 'Città'],
];

function formatDay(value) {
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value || '');
    return match ? `${match[3]}/${match[2]}/${match[1]}` : value;
}

// The athlete's people (themselves and family members) as read-only records,
// one per associate, taken from their own subscription list.
export function personalDataFromSubscriptions(subscriptions) {
    const people = new Map();
    for (const subscription of subscriptions || []) {
        const associate = subscription?.associate;
        if (!associate) continue;
        const key = associate.associate_id || `${associate.tax_code || ''}|${associate.first_name || ''}|${associate.last_name || ''}`;
        if (people.has(key)) continue;
        const fields = PERSONAL_FIELDS.map(([name, label]) => {
            const raw = associate[name];
            const value = name === 'born_date' ? formatDay(raw) : raw;
            return {name, label, value: value == null || String(value).trim() === '' ? null : String(value)};
        });
        people.set(key, {
            id: key,
            name: [associate.first_name, associate.last_name].filter(Boolean).join(' ') || 'Tesserato',
            association: subscription?.sport_association?.denomination || null,
            fields,
        });
    }
    return [...people.values()];
}

// On a phone the month grid cannot fit a lesson's name: start on the list view,
// at the month of the next lesson so the list is not empty.
export function initialCalendarView(events, {narrow = false, today = new Date()} = {}) {
    if (!narrow) return {view: 'dayGridMonth', date: today};
    const start = new Date(today);
    start.setHours(0, 0, 0, 0);
    const next = (events || [])
        .map(event => new Date(event?.start))
        .filter(date => !Number.isNaN(date.getTime()) && date >= start)
        .sort((a, b) => a - b)[0];
    return {view: 'listMonth', date: next || today};
}

function lessonTitle(title, course) {
    const text = String(title ?? '');
    const suffix = course ? ` (${course})` : '';
    return suffix && text.endsWith(suffix) ? text.slice(0, -suffix.length) : text;
}

// What the lesson dialog shows for one calendar event.
export function lessonDetails(event) {
    const props = event?.extendedProps || {};
    const course = props.course || null;
    const start = event?.start ? new Date(event.start) : null;
    const end = event?.end ? new Date(event.end) : null;
    const valid = date => date && !Number.isNaN(date.getTime());
    const day = valid(start)
        ? start.toLocaleDateString('it-IT', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'})
        : '';
    const time = (date) => date.toLocaleTimeString('it-IT', {hour: '2-digit', minute: '2-digit'});
    let hours = '';
    if (event?.allDay) hours = 'Tutto il giorno';
    else if (valid(start)) hours = valid(end) && end > start ? `${time(start)} – ${time(end)}` : time(start);
    const locations = (Array.isArray(props.locations) ? props.locations : [])
        .map(location => [location?.title, location?.address].filter(Boolean).join(' – '))
        .filter(Boolean);
    return {
        title: lessonTitle(event?.title, course) || 'Lezione',
        course,
        day,
        hours,
        instructors: (Array.isArray(props.instructors) ? props.instructors : []).filter(Boolean),
        locations,
        description: props.description || null,
    };
}

// Ids of the courses every member of the athlete's account is already on,
// per association, from the athlete's own subscription list: the course card
// then shows "Iscritto" instead of an "Iscriviti" with nothing to offer.
export function enrolledCourseIds(subscriptions) {
    const associations = new Map();
    for (const subscription of subscriptions || []) {
        if (!subscription?.associate || subscription.archived || subscription.is_current === false) continue;
        const association = subscription.sport_association?.sport_association_id || '';
        const entry = associations.get(association) || {members: new Set(), courses: new Map()};
        const member = subscription.associate.associate_id || subscription.subscription_id;
        entry.members.add(member);
        for (const course of subscription.courses || []) {
            const id = course?.course__course_id;
            if (!id) continue;
            if (!entry.courses.has(id)) entry.courses.set(id, new Set());
            entry.courses.get(id).add(member);
        }
        associations.set(association, entry);
    }
    const enrolled = new Set();
    for (const {members, courses} of associations.values())
        for (const [id, on] of courses) if ([...members].every(member => on.has(member))) enrolled.add(id);
    return enrolled;
}
