# Reference version in plain Python. tests/parity.py proves that the n8n workflow gives the same results.
# Daily check of company job boards (Greenhouse, Lever, Ashby) and free remote APIs
# (Himalayas, Remotive, Arbeitnow, Remote OK), filtered to engineering and support roles that are
# remote in Europe or hybrid in the Netherlands, scored by a local model (Ollama) against a
# candidate profile, and sent to ntfy. It never applies anywhere and stores only job ids
# it has already handled.
import html, json, os, re, sys, time, urllib.parse, urllib.request

CFG = json.load(open(os.environ.get("JW_CONFIG", "/app/settings.json")))
CFG.update(CFG["filter"])
STATE = os.environ.get("JW_STATE", "/state/seen.json")
TOKEN_FILE = os.environ.get("JW_TOKEN", "/secrets/ntfy.token")
DRY = "--dry-run" in sys.argv or "--rescore" in sys.argv
RESCORE = "--rescore" in sys.argv
LIMIT = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--limit=")), CFG.get("max_scored_per_run", 60))

role = re.compile(CFG["role_regex"], re.I)
skip = re.compile(CFG["skip_regex"], re.I)
title_skip = re.compile(CFG.get("title_skip_regex") or "^$", re.I)
strong_title = re.compile(CFG.get("strong_title_regex") or "^$", re.I)
strong_title_exclude = re.compile(CFG.get("strong_title_exclude_regex") or "^$", re.I)
FLOOR = int(CFG.get("floor_score", 0))
CAP = int(CFG.get("max_alerts_per_run", 0))
MIN_COUNTRIES = int(CFG.get("remote_min_countries", 3))
ALIAS = {"holland": "netherlands", "united kingdom": "uk", "britain": "uk", "england": "uk", "scotland": "uk", "wales": "uk"}
nl = re.compile(CFG["nl_regex"], re.I)
eu = re.compile(CFG["eu_regex"], re.I)
eu_country = re.compile(CFG["eu_country_regex"], re.I)
remote_re = re.compile(r"remote|home.?based|distributed|anywhere|worldwide", re.I)
onsite_re = re.compile(r"in-office|office based|on-?site", re.I)
hybrid_re = re.compile(r"hybrid", re.I)

def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)

def http_json(url, data=None, headers=None, timeout=40):
    h = {"User-Agent": "job-watch"}
    h.update(headers or {})
    body = json.dumps(data).encode() if data is not None else None
    if body is not None:
        h["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=timeout) as r:
        return json.load(r)

def plain(s, n=1500):
    s = html.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", html.unescape(s))
    return re.sub(r"\s+", " ", s).strip()[:n]

def fetch_board(system, board):
    base = CFG["api"][system]
    out = []
    if system == "greenhouse":
        d = http_json(base % board) or {}
        for j in d.get("jobs", []):
            locs = [(j.get("location") or {}).get("name", "")] + [(o.get("location") or o.get("name") or "") for o in (j.get("offices") or [])]
            out.append({"id": "gh:%s:%s" % (board, j.get("id")), "title": j.get("title", ""), "loc": "; ".join(x for x in locs if x),
                        "remote": False, "url": j.get("absolute_url", ""), "text": plain(j.get("content"))})
    elif system == "lever":
        d = http_json(base % board) or []
        for j in d:
            out.append({"id": "lv:%s:%s" % (board, j.get("id")), "title": j.get("text", ""), "loc": (j.get("categories") or {}).get("location", ""),
                        "remote": j.get("workplaceType") == "remote", "hybrid": j.get("workplaceType") == "hybrid",
                        "url": j.get("hostedUrl", ""), "text": plain(j.get("descriptionPlain") or j.get("description"))})
    else:
        d = http_json(base % board) or {}
        for j in d.get("jobs", []):
            wt = (j.get("workplaceType") or "").lower()
            out.append({"id": "ab:%s:%s" % (board, j.get("id")), "title": j.get("title", ""), "loc": j.get("location") or "",
                        "remote": bool(j.get("isRemote")) or wt == "remote", "hybrid": wt == "hybrid",
                        "url": j.get("jobUrl", ""), "text": plain(j.get("descriptionPlain") or j.get("descriptionHtml"))})
    for j in out:
        j["company"] = board
    return out

def fetch_himalayas():
    out = []
    for q in CFG["remote_queries"]:
        d = http_json(CFG["api"]["himalayas"] % urllib.parse.quote(q)) or {}
        for j in d.get("jobs", []):
            locs = j.get("locationRestrictions") or []
            loc = ", ".join(locs[:20])
            out.append({"id": "hi:%s" % j.get("guid", j.get("title", "") + "|" + j.get("companyName", "")),
                        "title": j.get("title", ""), "company": j.get("companyName", ""), "loc": loc,
                        "remote": True, "url": "https://himalayas.app/companies/%s/jobs/%s" % (j.get("companySlug", ""), j.get("slug", "")),
                        "text": plain(j.get("excerpt") or j.get("description"))})
    return out

def fetch_remotive():
    out = []
    for q in CFG["remote_queries"]:
        d = http_json(CFG["api"]["remotive"] % urllib.parse.quote(q)) or {}
        for j in d.get("jobs", []):
            out.append({"id": "rv:%s" % j.get("id"), "title": j.get("title", ""), "company": j.get("company_name", ""),
                        "loc": j.get("candidate_required_location", ""), "remote": True,
                        "url": j.get("url", ""), "text": plain(j.get("description"))})
    return out

def fetch_arbeitnow():
    d = http_json(CFG["api"]["arbeitnow"]) or {}
    out = []
    for j in d.get("data", []):
        out.append({"id": "ar:%s" % j.get("slug"), "title": j.get("title", ""), "company": j.get("company_name", ""),
                    "loc": j.get("location") or "", "remote": bool(j.get("remote")),
                    "url": j.get("url", ""), "text": plain(j.get("description"))})
    return out

def fetch_remoteok():
    d = http_json(CFG["api"]["remoteok"]) or []
    out = []
    for j in d:
        if not isinstance(j, dict) or "id" not in j:
            continue
        out.append({"id": "rk:%s" % j.get("id"), "title": j.get("position", ""), "company": j.get("company", ""),
                    "loc": j.get("location") or "Remote", "remote": True,
                    "url": j.get("url") or j.get("apply_url") or "", "text": plain(j.get("description"))})
    return out

def countries(loc):
    return {ALIAS.get(m.lower(), m.lower()) for m in eu_country.findall(loc)}

def remote_eu(loc, title, remote):
    # remote counts for a Netherlands-based person only when the ad says Europe/EMEA/EU/worldwide
    # (in the location or the title) or lists several countries; one named country is likely a residency lock
    if not remote:
        return False
    return bool(eu.search(loc) or eu.search(title) or len(countries(loc)) >= MIN_COUNTRIES)

def loc_ok(loc, remote, hybrid, title=""):
    if onsite_re.search(loc) and not (remote or hybrid):
        return False
    if nl.search(loc):
        return True
    return remote_eu(loc, title, remote)

def keep(j):
    t, loc = j["title"], j["loc"]
    if not role.search(t) or skip.search(t) or title_skip.search(t):
        return False
    remote = j.get("remote") or bool(remote_re.search(loc))
    hybrid = j.get("hybrid") or bool(hybrid_re.search(loc))
    return loc_ok(loc, remote, hybrid, t)

def score(j):
    prompt = (CFG["profile"] + "\n\nJob ad:\nTitle: %s\nCompany: %s\nLocation: %s\n%s\n\n" % (j["title"], j["company"], j["loc"], j["text"]) + CFG["scoring_rules"])
    r = http_json(CFG["ollama_url"], {"model": CFG["model"], "prompt": prompt, "stream": False, "format": "json",
                                      "options": {"temperature": 0, "num_ctx": 4096}}, timeout=300)
    d = json.loads(r.get("response") or "{}")
    return max(0, min(100, int(d.get("score", 0)))), str(d.get("reason", ""))[:200]

def apply_floor(j, model_score):
    t, loc = j["title"], j["loc"]
    if strong_title_exclude.search(t):
        return model_score, False
    if not strong_title.search(t):
        return model_score, False
    remote = j.get("remote") or bool(remote_re.search(loc))
    if nl.search(loc) or remote_eu(loc, t, remote):
        if model_score < FLOOR:
            return FLOOR, True
    return model_score, False

def ntfy(title, body, click=None, prio="default", tags="briefcase"):
    if DRY:
        print("WOULD SEND: %s | %s" % (title, body.replace("\n", " / ")))
        return
    h = {"Authorization": "Bearer " + open(TOKEN_FILE).read().strip(), "Title": title.encode("ascii", "replace").decode(),
         "Priority": prio, "Tags": tags}
    if click:
        h["Click"] = click
    req = urllib.request.Request(CFG["ntfy_server"] + "/" + CFG["ntfy_topic"], data=body.encode(), headers=h)
    urllib.request.urlopen(req, timeout=20).read()

def main():
    seen = {}
    if os.path.exists(STATE):
        seen = json.load(open(STATE))
    now = int(time.time())
    seen = {k: v for k, v in seen.items() if now - v < 90 * 86400}
    checked = kept = scored = sent = 0
    errors = []
    sources = 0
    candidates = []
    picked = set()
    for system, boards in CFG["boards"].items():
        for b in boards:
            sources += 1
            try:
                jobs = fetch_board(system, b)
            except Exception as e:
                errors.append("%s: %s" % (b, type(e).__name__))
                continue
            checked += len(jobs)
            for j in jobs:
                if keep(j):
                    kept += 1
                    if (RESCORE or j["id"] not in seen) and j["id"] not in picked:
                        candidates.append(j); picked.add(j["id"])
    for name, fetch in [("himalayas", fetch_himalayas), ("remotive", fetch_remotive), ("arbeitnow", fetch_arbeitnow), ("remoteok", fetch_remoteok)]:
        if name not in CFG.get("remote_sources", []):
            continue
        sources += 1
        try:
            jobs = fetch()
        except Exception as e:
            errors.append("%s: %s" % (name, type(e).__name__))
            continue
        checked += len(jobs)
        for j in jobs:
            if keep(j):
                kept += 1
                if (RESCORE or j["id"] not in seen) and j["id"] not in picked:
                    candidates.append(j); picked.add(j["id"])
    new = len(candidates)
    results = []
    for j in candidates[:LIMIT]:
        try:
            s, reason = score(j)
        except Exception as e:
            errors.append("score %s: %s" % (j["id"], type(e).__name__))
            continue
        s, floored = apply_floor(j, s)
        scored += 1
        log("%3d%s %s | %s | %s" % (s, "*" if floored else " ", j["company"], j["title"], j["loc"][:40]))
        results.append((s, j, reason))
    hits = sorted([r for r in results if r[0] >= CFG["threshold"]], key=lambda r: -r[0])
    allowed = {id(r[1]) for r in (hits[:CAP] if CAP > 0 else hits)}
    deferred = 0
    for s, j, reason in results:
        if s >= CFG["threshold"] and not RESCORE:
            if id(j) not in allowed:
                deferred += 1
                continue
            try:
                ntfy("%d: %s @ %s" % (s, j["title"], j["company"]), "%s\n%s\n%s" % (j["loc"], reason, j["url"]), click=j["url"])
                sent += 1
            except Exception as e:
                errors.append("ntfy: %s" % type(e).__name__)
                continue
        seen[j["id"]] = now
    if not DRY and not RESCORE:
        tmp = STATE + ".tmp"
        json.dump(seen, open(tmp, "w"))
        os.replace(tmp, STATE)
    left = max(0, new - LIMIT)
    summary = "Checked %d jobs across %d sources; %d fit the filter, %d new, %d scored, %d sent (score >= %d)." % (
        checked, sources, kept, new, scored, sent, CFG["threshold"])
    if left:
        summary += " %d new jobs wait for the next run." % left
    if deferred and not RESCORE:
        summary += " %d more good matches (score >= %d) wait for tomorrow (cap %d a day)." % (deferred, CFG["threshold"], CAP)
    if errors:
        summary += " Problems: " + "; ".join(errors[:5])
    log(summary)
    ntfy("Job watch: daily summary" + (" (with problems)" if errors else ""), summary, prio="high" if errors else "low",
         tags="warning" if errors else "clipboard")
    return 1 if errors and not scored and not checked else 0

if __name__ == "__main__":
    sys.exit(main())
