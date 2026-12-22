// One item per request. The next node reads them one at a time in a sub-workflow,
// so a large board (several MB) is dropped from memory before the next one starts.
const cfg = $('Settings').first().json;
const out = [];
const add = (kind, source, url) => out.push({ json: { kind, source, url, cfg: cfg.filter } });
for (const [kind, boards] of Object.entries(cfg.boards)) {
  for (const b of boards) add(kind, b, cfg.api[kind].replace('%s', b));
}
for (const kind of cfg.remote_sources) {
  const url = cfg.api[kind];
  if (url.includes('%s')) for (const q of cfg.remote_queries) add(kind, kind, url.replace('%s', encodeURIComponent(q)));
  else add(kind, kind, url);
}
return out;
