import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync, readdirSync, statSync} from 'node:fs';
import {join, relative} from 'node:path';
import {fileURLToPath} from 'node:url';

// svelte-content-loader copies width/height into the SVG viewBox, so any non-numeric size
// ("100%", "2rem") logs "attribute viewBox: Expected number" in the console.
const src = fileURLToPath(new URL('../../', import.meta.url));

// Calendar screens are being reworked separately; drop them from here once they use FluidContentLoader.
const PENDING = new Set([
    'routes/calendar/Calendar.svelte',
    'routes/association/course/overview/components/Calendar.svelte',
    'routes/activities/subscription/Calendar.svelte',
]);

function svelteFiles(dir) {
    return readdirSync(dir).flatMap(name => {
        const path = join(dir, name);
        if (statSync(path).isDirectory()) return svelteFiles(path);
        return name.endsWith('.svelte') ? [path] : [];
    });
}

test('content loaders only get numeric sizes', () => {
    const offenders = [];
    for (const file of svelteFiles(src)) {
        const rel = relative(src, file).split('\\').join('/');
        if (PENDING.has(rel)) continue;
        const source = readFileSync(file, 'utf8');
        for (const tag of source.match(/<(ContentLoader|FacebookLoader|ListLoader|BulletListLoader|CodeLoader|InstagramLoader|TableLoader)\b[^>]*>/g) || []) {
            if (/\b(width|height)="[^"]*[^\d."][^"]*"/.test(tag)) offenders.push(`${rel}: ${tag}`);
        }
    }
    assert.deepEqual(offenders, []);
});

test('fluid loader draws on a numeric canvas and stretches with CSS', () => {
    const source = readFileSync(new URL('./FluidContentLoader.svelte', import.meta.url), 'utf8');
    assert.match(source, /const CANVAS_WIDTH = \d+;/);
    assert.match(source, /preserveAspectRatio="none"/);
    assert.match(source, /:global\(svg\)\s*\{[^}]*width: 100%/);
});
