// The family member drawer edits a copy of the member: "Salva" hands the copy
// back to the list, closing the drawer drops it. Members are plain data; the
// form builder adds component references to additional fields, which are not
// part of the data and are rebuilt when the form renders.
export function cloneMember(member) {
    return JSON.parse(JSON.stringify(member ?? {}));
}

export function memberSnapshot(member) {
    return JSON.stringify(member ?? {});
}

export function isMemberDirty(snapshot, member) {
    return snapshot !== memberSnapshot(member);
}
