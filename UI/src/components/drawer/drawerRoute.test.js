import test from 'node:test';
import assert from 'node:assert/strict';

import {closeOnRouteChange, routeOf} from './drawerRoute.js';

test('the route ignores the query string', () => {
    assert.equal(routeOf('#/personas/list?tab=pagamenti'), '/personas/list');
    assert.equal(routeOf('#/personas/list'), '/personas/list');
    assert.equal(routeOf(''), '/');
});

function fakeWindow(hash) {
    const listeners = new Set();
    return {
        location: {hash},
        addEventListener: (_, listener) => listeners.add(listener),
        removeEventListener: (_, listener) => listeners.delete(listener),
        navigate(next) {
            this.location.hash = next;
            for (const listener of [...listeners]) listener();
        },
        listeners,
    };
}

test('a drawer closes when the user leaves its page', () => {
    const target = fakeWindow('#/personas/list');
    let closed = 0;
    const stop = closeOnRouteChange(() => closed++, target);
    target.navigate('#/personas/list?q=1');
    assert.equal(closed, 0);
    target.navigate('#/invoice/list');
    assert.equal(closed, 1);
    target.navigate('#/invoice/list?page=2');
    assert.equal(closed, 1);
    target.navigate('#/personas/list');
    assert.equal(closed, 2);
    stop();
    assert.equal(target.listeners.size, 0);
});
