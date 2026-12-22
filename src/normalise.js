__LIB__
const NAMED = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', ndash: '–', mdash: '—', rsquo: '’', lsquo: '‘', rdquo: '”', ldquo: '“', bull: '•', hellip: '…' };
const unescapeHtml = (s) => s.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e) => {
  if (e[0] === '#') {
    const n = /^#x/i.test(e) ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
    return n > 0 && n <= 0x10ffff ? String.fromCodePoint(n) : m;
  }
  return NAMED[e.toLowerCase()] ?? m;
});
const plain = (s) => unescapeHtml(unescapeHtml(s || '')).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 1500);

const src = $('One source').first().json;
const cfg = src.cfg;
const res = $input.first().json;
const status = { type: 'source', source: src.source, ok: true, checked: 0, kept: 0, error: '' };
const body = res.body;
if (res.error || body === undefined || body === null || typeof body !== 'object') {
  const e = res.error || {};
  status.ok = false;
  status.error = String(e.httpCode || e.status || e.code || e.name || 'no usable answer').slice(0, 60);
  return [{ json: status }];
}

const pick = {
  greenhouse: () => (body.jobs || []).map((j) => ({
    id: `gh:${src.source}:${j.id}`, title: j.title, company: src.source, url: j.absolute_url, text: j.content, remote: false,
    loc: [j.location?.name, ...(j.offices || []).map((o) => o.location || o.name)].filter(Boolean).join('; '),
  })),
  lever: () => (Array.isArray(body) ? body : []).map((j) => ({
    id: `lv:${src.source}:${j.id}`, title: j.text, company: src.source, url: j.hostedUrl, text: j.descriptionPlain || j.description,
    loc: j.categories?.location, remote: j.workplaceType === 'remote', hybrid: j.workplaceType === 'hybrid',
  })),
  ashby: () => (body.jobs || []).map((j) => {
    const wt = (j.workplaceType || '').toLowerCase();
    return { id: `ab:${src.source}:${j.id}`, title: j.title, company: src.source, url: j.jobUrl, text: j.descriptionPlain || j.descriptionHtml,
      loc: j.location, remote: !!j.isRemote || wt === 'remote', hybrid: wt === 'hybrid' };
  }),
  himalayas: () => (body.jobs || []).map((j) => ({
    id: `hi:${j.guid ?? `${j.title || ''}|${j.companyName || ''}`}`, title: j.title, company: j.companyName, remote: true,
    loc: (j.locationRestrictions || []).slice(0, 20).join(', '), text: j.excerpt || j.description,
    url: `https://himalayas.app/companies/${j.companySlug || ''}/jobs/${j.slug || ''}`,
  })),
  remotive: () => (body.jobs || []).map((j) => ({
    id: `rv:${j.id}`, title: j.title, company: j.company_name, loc: j.candidate_required_location, remote: true, url: j.url, text: j.description,
  })),
  arbeitnow: () => (body.data || []).map((j) => ({
    id: `ar:${j.slug}`, title: j.title, company: j.company_name, loc: j.location, remote: !!j.remote, url: j.url, text: j.description,
  })),
  remoteok: () => (Array.isArray(body) ? body : []).filter((j) => j && typeof j === 'object' && 'id' in j).map((j) => ({
    id: `rk:${j.id}`, title: j.position, company: j.company, loc: j.location || 'Remote', remote: true, url: j.url || j.apply_url, text: j.description,
  })),
};

function keep(j) {
  const t = j.title;
  if (!rx(cfg.role_regex).test(t) || rx(cfg.skip_regex).test(t) || rx(cfg.title_skip_regex).test(t)) return false;
  const remote = j.remote || REMOTE.test(j.loc);
  const hybrid = j.hybrid || /hybrid/i.test(j.loc);
  if (/in-office|office based|on-?site/i.test(j.loc) && !(remote || hybrid)) return false;
  return rx(cfg.nl_regex).test(j.loc) || remoteEu(j.loc, t, remote, cfg);
}

const all = pick[src.kind]().map((j) => ({ ...j, title: j.title || '', loc: j.loc || '', company: j.company || '', url: j.url || '' }));
const jobs = all.filter(keep).map((j) => ({ type: 'job', ...j, text: plain(j.text) }));
status.checked = all.length;
status.kept = jobs.length;
return [status, ...jobs].map((json) => ({ json }));
