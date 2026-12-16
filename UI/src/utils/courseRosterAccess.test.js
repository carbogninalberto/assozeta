import test from 'node:test';
import assert from 'node:assert/strict';
import {courseRosterAccess} from './courseRosterAccess.js';

const holding = grants => permission => grants.includes(permission);
const COURSE_ONLY = ['association.courses.read', 'association.courses.update', 'association.courses.create',
    'association.courses.attendance.read', 'association.courses.attendance.update'];

test('a course-only collaborator sees neither payments, member details, enrolment nor the instructor picker', () => {
    assert.deepEqual(courseRosterAccess(holding(COURSE_ONLY)),
        {memberDetails: false, payments: false, addAthlete: false, exportRoster: false, pickInstructors: false});
});

test('an accounting collaborator sees payments only', () => {
    const access = courseRosterAccess(holding(['association.courses.read', 'bookeeping.payments.read']));
    assert.equal(access.payments, true);
    assert.equal(access.memberDetails, false);
    assert.equal(access.addAthlete, false);
});

test('enrolling needs both the course create and the members permission', () => {
    assert.equal(courseRosterAccess(holding([...COURSE_ONLY, 'association.members.read'])).addAthlete, true);
    assert.equal(courseRosterAccess(holding(['association.members.read'])).addAthlete, false);
});

test('owners and full collaborators hold every permission', () => {
    assert.deepEqual(courseRosterAccess(() => true),
        {memberDetails: true, payments: true, addAthlete: true, exportRoster: true, pickInstructors: true});
});
