/**
 * What the course pages may offer, given a permission check (canPerformAction).
 * The roster API leaves out member details without the members permission and
 * payment fields without the payments permission, so the UI hides what it
 * cannot load instead of failing with a 403.
 */
export const MISSING_PERMISSION_MESSAGE = 'Permesso mancante: chiedi al titolare di abilitarlo.';
export const INSTRUCTOR_PERMISSION_MESSAGE = 'Permesso mancante: per scegliere l’istruttore serve l’accesso agli Istruttori.';

export function courseRosterAccess(can) {
    const memberDetails = can('association.members.read');
    return {
        memberDetails,
        payments: can('bookeeping.payments.read'),
        // Enrolling picks an athlete from the members list.
        addAthlete: can('association.courses.create') && memberDetails,
        // The roster export lists contact details.
        exportRoster: memberDetails,
        pickInstructors: can('association.instructor.read'),
    };
}
