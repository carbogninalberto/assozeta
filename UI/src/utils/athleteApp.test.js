import test from 'node:test';
import assert from 'node:assert/strict';

import {enrolledCourseIds, initialCalendarView, lessonDetails, personalDataFromSubscriptions} from './athleteApp.js';
import {documentFileName, filenameFromDisposition} from './download.js';

test('personal data lists each associate once, read-only and formatted', () => {
    const associate = {associate_id: 'a1', first_name: 'Ada', last_name: 'Verdi', tax_code: 'VRDDAA80A41L219X',
        born_date: '1980-01-01', born_city: 'Torino', phone: ' ', email: null, address: 'Via Uno 1', address_cap: '10100',
        address_city: 'Torino'};
    const people = personalDataFromSubscriptions([
        {associate, sport_association: {denomination: 'ASD Esempio'}},
        {associate: {...associate}},
        {associate: {associate_id: 'a2', first_name: 'Bruno', last_name: 'Verdi'}},
        {associate: null},
    ]);
    assert.equal(people.length, 2);
    assert.equal(people[0].name, 'Ada Verdi');
    assert.equal(people[0].association, 'ASD Esempio');
    const field = name => people[0].fields.find(item => item.name === name).value;
    assert.equal(field('born_date'), '01/01/1980');
    assert.equal(field('tax_code'), 'VRDDAA80A41L219X');
    assert.equal(field('phone'), null);
    assert.equal(field('email'), null);
    assert.deepEqual(personalDataFromSubscriptions(undefined), []);
});

test('phones open the calendar as a list on the month of the next lesson', () => {
    const today = new Date(2026, 10, 29);
    const events = [{start: '2026-11-02T17:00:00+00:00'}, {start: '2026-12-03T17:00:00+00:00'}, {start: '2026-12-02T17:00:00+00:00'}];
    const narrow = initialCalendarView(events, {narrow: true, today});
    assert.equal(narrow.view, 'listMonth');
    assert.equal(narrow.date.toISOString(), '2026-12-02T17:00:00.000Z');
    assert.deepEqual(initialCalendarView([], {narrow: true, today}), {view: 'listMonth', date: today});
    assert.deepEqual(initialCalendarView(events, {narrow: false, today}), {view: 'dayGridMonth', date: today});
});

test('lesson details split the course from the title and list instructors and venues', () => {
    const details = lessonDetails({
        title: 'Lezione (Corso nuoto)',
        start: new Date(2026, 11, 2, 18, 0),
        end: new Date(2026, 11, 2, 19, 0),
        allDay: false,
        extendedProps: {course: 'Corso nuoto', description: 'Portare la cuffia', instructors: ['Ida Bianchi'],
            locations: [{title: 'Piscina', address: 'Via Due 2'}, {title: 'Palestra', address: null}, {}]},
    });
    assert.equal(details.title, 'Lezione');
    assert.equal(details.course, 'Corso nuoto');
    assert.equal(details.hours, '18:00 – 19:00');
    assert.match(details.day, /2 dicembre 2026/);
    assert.deepEqual(details.instructors, ['Ida Bianchi']);
    assert.deepEqual(details.locations, ['Piscina – Via Due 2', 'Palestra']);
    assert.equal(details.description, 'Portare la cuffia');

    const bare = lessonDetails({title: 'Recupero', start: new Date(2026, 11, 3), allDay: true});
    assert.equal(bare.title, 'Recupero');
    assert.equal(bare.hours, 'Tutto il giorno');
    assert.deepEqual(bare.instructors, []);
    assert.deepEqual(bare.locations, []);
    assert.equal(bare.description, null);
});

test('a course every member is already on shows as enrolled', () => {
    const club = {sport_association_id: 'club'};
    const subscriptions = [
        {associate: {associate_id: 'parent'}, sport_association: club, is_current: true,
            courses: [{course__course_id: 'yoga'}, {course__course_id: 'swim'}]},
        {associate: {associate_id: 'kid'}, sport_association: club, is_current: true, courses: [{course__course_id: 'swim'}]},
        {associate: {associate_id: 'kid'}, sport_association: club, is_current: false, courses: [{course__course_id: 'old'}]},
        {associate: {associate_id: 'solo'}, sport_association: {sport_association_id: 'other'}, courses: [{course__course_id: 'judo'}]},
    ];
    assert.deepEqual([...enrolledCourseIds(subscriptions)].sort(), ['judo', 'swim']);
    assert.deepEqual([...enrolledCourseIds(undefined)], []);
});

test('downloads are named after what they are, keeping the stored extension', () => {
    assert.equal(filenameFromDisposition('attachment; filename="add step.png"'), 'add step.png');
    assert.equal(filenameFromDisposition('attachment; filename=modulo.pdf'), 'modulo.pdf');
    assert.equal(filenameFromDisposition("attachment; filename*=UTF-8''certificato%20m%C3%A9dico.pdf"), 'certificato médico.pdf');
    assert.equal(filenameFromDisposition(null), null);
    assert.equal(documentFileName('add-step1.PNG', 'certificato-medico'), 'certificato-medico.png');
    assert.equal(documentFileName('scan', 'certificato-medico'), 'certificato-medico');
    assert.equal(documentFileName('modulo.pdf', null), 'modulo.pdf');
    assert.equal(documentFileName(null, null), 'documento');
});
