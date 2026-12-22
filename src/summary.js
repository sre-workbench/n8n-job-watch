const cfg = $('Settings').first().json;
const read = $('Read one source').all().map((i) => i.json);
const src = read.filter((r) => r.type === 'source');
const rows = $('Decide').isExecuted ? $('Decide').all().map((i) => i.json) : [];
const count = (d) => rows.filter((r) => r.decision === d).length;
const failedSends = [];
if ($('Note failed send').isExecuted) {
  for (let run = 0; run < rows.length; run++) {
    try { failedSends.push(...$('Note failed send').all(0, run)); } catch (e) { break; }
  }
}
const sum = (k) => src.reduce((n, r) => n + r[k], 0);
const names = new Set(src.map((r) => r.source));
const problems = [...new Set(src.filter((r) => !r.ok).map((r) => `${r.source}: ${r.error}`))];
if (count('score_failed')) problems.push(`${count('score_failed')} job(s) not scored (${rows.find((r) => r.decision === 'score_failed').reason})`);
if (failedSends.length) problems.push(`${failedSends.length} alert(s) not sent`);
const sent = count('send') - failedSends.length;
let body = `Checked ${sum('checked')} jobs across ${names.size} sources; ${sum('kept')} fit the filter, ${rows.length - count('score_failed')} new and scored, `
  + (cfg.live ? `${sent} sent` : `${count('shadow')} would be sent (test mode)`) + ` (score >= ${cfg.threshold}).`;
if (count('deferred')) body += ` ${count('deferred')} more wait for tomorrow (cap ${cfg.max_alerts_per_run} a day).`;
if (problems.length) body += ` Problems: ${problems.slice(0, 5).join('; ')}`;
return [{ json: { live: cfg.live, title: `Job watch (n8n): daily summary${problems.length ? ' (with problems)' : ''}`, body,
  priority: problems.length ? 4 : 2, tags: [problems.length ? 'warning' : 'clipboard'] } }];
