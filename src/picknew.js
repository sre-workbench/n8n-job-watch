// Drop jobs that were handled in the last 90 days and duplicates, then build the prompt.
const cfg = $('Settings').first().json;
const limit = Date.now() - 90 * 86400 * 1000;
const seen = new Set($('Jobs handled before').all().map((i) => i.json)
  .filter((r) => r.job_id && new Date(r.updatedAt).getTime() > limit).map((r) => r.job_id));
const fresh = [];
for (const { json: j } of $input.all()) {
  if (j.type !== 'job' || seen.has(j.id)) continue;
  seen.add(j.id);
  const ad = `\n\nJob ad:\nTitle: ${j.title}\nCompany: ${j.company}\nLocation: ${j.loc}\n${j.text}\n\n`;
  fresh.push({ json: { ...j, prompt: cfg.profile + ad + cfg.scoring_rules } });
}
const rows = fresh.slice(0, cfg.max_scored_per_run);
return rows.length ? rows : [{ json: { type: 'none' } }];
