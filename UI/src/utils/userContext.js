// Publish the routed identity only after its tenant data and permissions are ready.
// Startup hooks may request the context concurrently; they share one load.
export function createUserContextLoader({fetchProfile, userData, permissions, role, setPermissions}) {
    let pending;
    return function loadUserContext() {
        if (pending) return pending;
        pending = (async () => {
            const profile = await fetchProfile();
            if (profile.error) return profile;
            const accountRole = profile.response.info.role;
            userData.set(profile.response.user_data);
            if (accountRole === 'association') {
                setPermissions(accountRole);
            } else {
                permissions.set([]);
            }
            role.set(accountRole);
            return profile;
        })().finally(() => { pending = null; });
        return pending;
    };
}

// A stored identity can skip the profile reload only when it is complete: an
// association account without permissions (left by another login or role in
// the same browser) renders an empty menu, so it must be loaded again.
export function hasUsableUserContext({userData, role, permissions}) {
    if (!userData?.user_id || !role) return false;
    if (role !== 'association') return true;
    return Array.isArray(permissions) && permissions.length > 0;
}

export function readStoredPermissions(storage = localStorage) {
    try {
        return JSON.parse(storage.getItem('permissions') || '[]');
    } catch {
        return [];
    }
}
