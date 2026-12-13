import assert from 'node:assert/strict';
import test from 'node:test';

import {resolvePublicUrl} from './publicUrl.js';

function publicUrlGlobals(t, {domain = '', origin = 'https://club.example.test'} = {}) {
    const names = ['__bakney', 'window'];
    const originals = new Map(names.map(name => [name, Object.getOwnPropertyDescriptor(globalThis, name)]));
    t.after(() => {
        for (const [name, descriptor] of originals) {
            if (descriptor) Object.defineProperty(globalThis, name, descriptor);
            else delete globalThis[name];
        }
    });
    globalThis.__bakney = {env: {DOMAIN: domain}};
    globalThis.window = {location: {origin}};
}

test('relative document links use the public page origin and keep the query signature', t => {
    publicUrlGlobals(t);

    assert.equal(
        resolvePublicUrl('/api/document/retrieve/document-42.pdf?download=true&token=a%2Fb%2Bc%3D'),
        'https://club.example.test/api/document/retrieve/document-42.pdf?download=true&token=a%2Fb%2Bc%3D'
    );
});

test('the configured custom domain wins over the page origin', t => {
    publicUrlGlobals(t, {domain: 'https://custom.example.test'});

    assert.equal(
        resolvePublicUrl('/api/document/retrieve/document-42.pdf?download=false&token=fixture+signature'),
        'https://custom.example.test/api/document/retrieve/document-42.pdf?download=false&token=fixture+signature'
    );
});

test('absolute links preserve signed bytes and protocol-relative links include a scheme', t => {
    publicUrlGlobals(t, {domain: 'https://custom.example.test'});
    const absolute = 'https://documents.example.test/api/document/retrieve/document-42.pdf?token=a%2Bb&token=second';
    const protocolRelative = '//documents.example.test/api/document/retrieve/document-42.pdf?token=fixture';

    assert.equal(resolvePublicUrl(absolute), absolute);
    assert.equal(resolvePublicUrl(protocolRelative), 'https:' + protocolRelative);
});
