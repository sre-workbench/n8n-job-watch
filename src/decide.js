__LIB__
// The model gives a score. Fixed rules correct it where a small model is unreliable.
const cfg = $('Settings').first().json;
const f = cfg.filter;
const jobs = $('Pick new jobs').all();
const rows = $input.all().map((item, i) => {
  const { prompt, text, type, ...j } = jobs[i].json;
  let model = null, reason = '';
  const fail = item.json.error;
  try {
    if (item.json.error || typeof item.json.response !== 'string') throw new Error('no answer');
    const d = JSON.parse(item.json.response);
    const n = Math.trunc(Number(d.score ?? 0));
    if (!Number.isFinite(n)) throw new Error('score is not a number');
    model = Math.max(0, Math.min(100, n));
    reason = String(d.reason ?? '').slice(0, 200);
  } catch (e) {
    return { ...j, score: 0, model_score: 0, floored: false, reason: String((fail && (fail.message || fail)) || e.message).slice(0, 80), decision: 'score_failed' };
  }
  const remote = j.remote || REMOTE.test(j.loc);
  const strong = rx(cfg.strong_title_regex).test(j.title) && !rx(cfg.strong_title_exclude_regex).test(j.title);
  const place = rx(f.nl_regex).test(j.loc) || remoteEu(j.loc, j.title, remote, f);
  const floored = strong && place && model < cfg.floor_score;
  return { ...j, model_score: model, score: floored ? cfg.floor_score : model, floored, reason };
});
// Best matches first. Above the daily cap a job is not recorded, so it returns tomorrow.
const hits = rows.filter((r) => !r.decision && r.score >= cfg.threshold).sort((a, b) => b.score - a.score);
const allowed = new Set(cfg.max_alerts_per_run > 0 ? hits.slice(0, cfg.max_alerts_per_run) : hits);
for (const r of rows) {
  if (r.decision) continue;
  if (r.score < cfg.threshold) r.decision = 'low';
  else if (!allowed.has(r)) r.decision = 'deferred';
  else r.decision = cfg.live ? 'send' : 'shadow';
}
return rows.sort((a, b) => b.score - a.score).map((json) => ({ json }));
