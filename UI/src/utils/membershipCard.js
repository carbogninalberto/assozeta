import {MembersListTypeLabel} from './enumUtils.js';

// "TIPOLOGIA" on the membership card: the card type set on the membership
// (the association's default card type when it has one), otherwise the fee the
// member chose when registering, otherwise the kind of membership.
export function membershipCardType(member) {
    if (member?.subscription_type) return member.subscription_type;
    let meta = member?.meta;
    if (typeof meta === 'string') {
        try {
            meta = JSON.parse(meta);
        } catch {
            meta = null;
        }
    }
    return meta?.membership_plan_name || meta?.plan_name || MembersListTypeLabel[member?.type] || 'n/d';
}
