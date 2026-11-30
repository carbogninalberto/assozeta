import test from 'node:test';
import assert from 'node:assert/strict';
import {courseEnrollmentState, publicCourseTitles} from './courseEnrollment.js';

const member = {id: 'a1', full_name: 'Member One', subscription_id: 's1'};

test('the dialog waits for the fetch before deciding anything', () => {
    assert.equal(courseEnrollmentState({}), 'loading');
    assert.equal(courseEnrollmentState({loading: true, unsubscribed: [member]}), 'loading');
});

test('a failed fetch is reported, not shown as an empty list', () => {
    assert.equal(courseEnrollmentState({failed: true}), 'error');
});

test('members with a membership and not on the course can be enrolled', () => {
    assert.equal(courseEnrollmentState({subscribed: [], unsubscribed: [member]}), 'ready');
});

test('everyone already on the course is told so', () => {
    assert.equal(courseEnrollmentState({subscribed: [member], unsubscribed: []}), 'all-enrolled');
});

test('no membership yet sends the user to the membership form', () => {
    assert.equal(courseEnrollmentState({subscribed: [], unsubscribed: []}), 'no-membership');
    assert.equal(courseEnrollmentState({unsubscribed: []}), 'no-membership');
});

test('public course titles list pinned courses first without duplicates', () => {
    const profile = {
        courses_pinned: [{title: 'Yoga'}],
        courses: [{title: 'Pilates'}, {title: 'Yoga'}, {title: '  '}, {}],
    };
    assert.deepEqual(publicCourseTitles(profile), ['Yoga', 'Pilates']);
    assert.deepEqual(publicCourseTitles(null), []);
    assert.deepEqual(publicCourseTitles({courses: []}), []);
});
