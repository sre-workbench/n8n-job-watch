// ---- shared rules (same as the Python version) ----
const rx = (s) => new RegExp(s || '^$', 'i');
const REMOTE = /remote|home.?based|distributed|anywhere|worldwide/i;
const ALIAS = { holland: 'netherlands', 'united kingdom': 'uk', britain: 'uk', england: 'uk', scotland: 'uk', wales: 'uk' };
function countries(loc, cfg) {
  const found = [...loc.matchAll(new RegExp(cfg.eu_country_regex, 'gi'))].map((m) => m[1].toLowerCase());
  return new Set(found.map((c) => ALIAS[c] || c));
}
// Remote counts only when the ad says Europe/EMEA/EU/worldwide or names several countries.
// One named country is likely a residency requirement.
function remoteEu(loc, title, remote, cfg) {
  if (!remote) return false;
  return rx(cfg.eu_regex).test(loc) || rx(cfg.eu_regex).test(title) || countries(loc, cfg).size >= cfg.remote_min_countries;
}
