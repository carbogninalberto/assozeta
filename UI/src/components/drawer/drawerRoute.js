// The hash route a drawer belongs to, without its query string: a drawer opened
// on one page closes when the user navigates to another one.
export function routeOf(hash) {
    return String(hash || '').replace(/^#/, '').split('?')[0] || '/';
}

export function closeOnRouteChange(onChange, target = window) {
    let current = routeOf(target.location.hash);
    const listener = () => {
        const next = routeOf(target.location.hash);
        if (next === current) return;
        current = next;
        onChange();
    };
    target.addEventListener('hashchange', listener);
    return () => target.removeEventListener('hashchange', listener);
}
