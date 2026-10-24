const kinds = process.argv.slice(2);
let input = '';

process.stdin.on('data', (chunk) => (input += chunk));
process.stdin.on('end', () => {
    const report = JSON.parse(input.slice(input.indexOf('{')));
    const lines = [];

    const visit = (suite) => {
        for (const spec of suite.specs ?? []) {
            const test = spec.tests[0] ?? {};
            const person = (test.annotations ?? []).find((annotation) => annotation.type === 'person');
            const kind = person ? 'person' : (spec.tags ?? []).map((tag) => tag.replace(/^@/, '')).find((tag) => kinds.includes(tag)) ?? 'untagged';

            lines.push([spec.title.split(' ')[0], kind, person?.description ?? ''].join('\t').trimEnd());
        }

        (suite.suites ?? []).forEach(visit);
    };

    report.suites.forEach(visit);
    console.log(lines.sort().join('\n'));
});
