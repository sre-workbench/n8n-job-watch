// Runs the code of the n8n Code nodes outside n8n, straight from the built workflow files.
// Input: a JSON file with one HTTP answer per URL. The "model" is a fixed function, so results can be compared.
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';

const [mainFile, subFile, fixtureFile] = process.argv.slice(2);
const load = (f) => JSON.parse(readFileSync(f, 'utf8'));
const main = load(mainFile), sub = load(subFile), fixtures = load(fixtureFile);
const codeOf = (wf, name) => wf.nodes.find((n) => n.name === name).parameters.jsCode;
const wrap = (items) => ({ all: () => items, first: () => items[0], isExecuted: true });
const run = (code, input, nodes) => new Function('$', '$input', code)((n) => nodes[n] ?? { isExecuted: false }, wrap(input));

const nodes = {};
nodes.Settings = wrap(run(codeOf(main, 'Settings'), [], {}));
nodes['Jobs handled before'] = wrap([{ json: {} }]);
const sources = run(codeOf(main, 'List sources'), [], nodes);
const read = sources.flatMap((s) => {
  const f = fixtures[s.json.url];
  const answer = f === undefined ? { json: { error: { httpCode: '500' } } } : { json: { statusCode: 200, body: f } };
  return run(codeOf(sub, 'Normalise and filter'), [answer], { 'One source': wrap([s]) });
});
nodes['Read one source'] = wrap(read);
const fresh = run(codeOf(main, 'Pick new jobs'), read, nodes);
nodes['Pick new jobs'] = wrap(fresh);
const model = (prompt) => {
  const n = createHash('sha256').update(prompt, 'utf8').digest()[0];
  return n < 8 ? 'not json' : JSON.stringify({ score: [0, 40, 75, 85, 90][n % 5], reason: 'test' });
};
const answers = fresh.map((i) => ({ json: { response: model(i.json.prompt) } }));
const rows = run(codeOf(main, 'Decide'), answers, nodes);
nodes.Decide = wrap(rows);
const summary = run(codeOf(main, 'Daily summary'), [], nodes)[0].json;
console.log(JSON.stringify({ rows: rows.map((r) => r.json), summary }));
