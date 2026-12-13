// What the course enrollment dialog can offer the signed-in user, from the
// profile/associates/course response (fetched when the dialog opens).
//   loading       - not fetched yet
//   error         - the request failed
//   ready         - at least one of the user's members can be enrolled
//   all-enrolled  - every member of the user is already on the course
//   no-membership - the user has no membership with the association yet
export function courseEnrollmentState({loading = false, failed = false, subscribed, unsubscribed} = {}) {
    if (loading) return 'loading';
    if (failed) return 'error';
    if (!Array.isArray(unsubscribed)) return 'loading';
    if (unsubscribed.length > 0) return 'ready';
    if (Array.isArray(subscribed) && subscribed.length > 0) return 'all-enrolled';
    return 'no-membership';
}

// Titles of the association's courses (pinned first, no duplicates) from the
// public profile payload, so the public membership form can say where to
// pick a course.
export function publicCourseTitles(profile) {
    const titles = [];
    for (const course of [...(profile?.courses_pinned || []), ...(profile?.courses || [])]) {
        const title = String(course?.title || '').trim();
        if (title && !titles.includes(title)) titles.push(title);
    }
    return titles;
}
