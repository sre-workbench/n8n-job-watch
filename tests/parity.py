#!/usr/bin/env python3
"""Feed the same made-up job boards to the n8n code and to the Python reference, and compare every result."""
import hashlib, importlib.util, json, os, pathlib, random, subprocess, sys, tempfile, urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
random.seed(7)
TITLES = ["Site Reliability Engineer", "Senior System Engineer (Storage)", "Systems Administrator", "Customer Engineer", "Customer Engineer - Lithuanian speaking",
          "Support Engineer (EMEA)", "Technical Support Engineer", "Distributed Systems Engineer", "Security Operations Engineer", "Platform Engineer, Remote Europe",
          "Backend Engineer", "Kernel Engineer Linux", "DevOps Engineer (m/f/d)", "Product Manager", "Solutions Engineer | France | Remote", "Junior DevOps Engineer",
          "Cloud Engineer \u2014 \"quotes\" & <tags>"]
PLACES = ["Amsterdam", "Hybrid; Amsterdam, Netherlands", "France (Remote)", "Remote, EMEA", "Home based - Worldwide", "Germany", "Germany, France, Spain",
          "UK (Remote); United Kingdom (Remote)", "Austria, Belgium, England, Wales", "In-office Rotterdam", "On-site; Utrecht", "Remote, United States", "", "Europe"]
HTML = "&lt;p&gt;We &amp;amp; you&lt;/p&gt; <b>run</b>&nbsp;Linux &#8211; it&#x27;s fun\n\n" * 40
T, P = lambda: random.choice(TITLES), lambda: random.choice(PLACES)

cfg = json.loads((ROOT / "settings.example.json").read_text())
api, fx = cfg["api"], {}
def boards(kind, make):
    for n, b in enumerate(cfg["boards"][kind]):
        if (kind, n) != ("greenhouse", 0): fx[api[kind].replace("%s", b)] = make(b)      # the first board stays "down"
boards("greenhouse", lambda b: {"jobs": [{"id": i, "title": T(), "location": {"name": P()}, "offices": [{"name": "Office", "location": P()}] if i % 3 == 0 else [],
       "absolute_url": f"https://example.com/{b}/{i}", "content": HTML} for i in range(40)]})
boards("ashby", lambda b: {"jobs": [{"id": f"a{i}", "title": T(), "location": P(), "isRemote": random.choice([True, False, None]),
       "workplaceType": random.choice(["Remote", "Hybrid", None]), "jobUrl": f"https://example.com/{b}/{i}", "descriptionHtml": HTML} for i in range(30)]})
boards("lever", lambda b: [{"id": f"l{i}", "text": T(), "categories": {"location": P()}, "workplaceType": random.choice(["remote", "hybrid", "onsite"]),
       "hostedUrl": f"https://example.com/{b}/{i}", "descriptionPlain": "plain text"} for i in range(30)])
for q in cfg["remote_queries"]:
    q = urllib.parse.quote(q)
    fx[api["himalayas"].replace("%s", q)] = {"jobs": [{"guid": f"g{i}", "title": T(), "companyName": "H", "companySlug": "h", "slug": f"s{i}",
       "locationRestrictions": random.sample(["Germany", "France", "Spain", "Poland", "United States"], random.randint(0, 4)), "excerpt": "x"} for i in range(10)]}
    fx[api["remotive"].replace("%s", q)] = {"jobs": [{"id": i, "title": T(), "company_name": "R", "candidate_required_location": P(), "url": f"https://example.com/r/{i}", "description": HTML} for i in range(10)]}
fx[api["arbeitnow"]] = {"data": [{"slug": f"s{i}", "title": T(), "company_name": "A", "location": P(), "remote": random.choice([True, False]), "url": f"https://example.com/ar/{i}", "description": HTML} for i in range(20)]}
fx[api["remoteok"]] = [{"legal": "notice"}] + [{"id": str(i), "position": T(), "company": "K", "location": random.choice(PLACES + [None]), "url": f"https://example.com/rk/{i}", "description": "x"} for i in range(20)]

with tempfile.TemporaryDirectory() as tmp:
    f = pathlib.Path(tmp, "fixtures.json"); f.write_text(json.dumps(fx))
    out = subprocess.run(["node", str(ROOT / "tests/run_workflow_code.mjs"), str(ROOT / "workflows/job-watch.json"), str(ROOT / "workflows/read-one-source.json"), str(f)],
                         capture_output=True, text=True)
    if out.returncode: sys.exit("workflow code failed:\n" + out.stderr)
    n8n = json.loads(out.stdout)

    os.environ.update(JW_CONFIG=str(ROOT / "settings.example.json"), JW_STATE=str(pathlib.Path(tmp, "seen.json")))
    sys.argv = ["job_watch"]
    spec = importlib.util.spec_from_file_location("job_watch", ROOT / "reference/job_watch.py")
    ref = importlib.util.module_from_spec(spec); spec.loader.exec_module(ref)
    py, alerts, floor = {}, [], ref.apply_floor
    def model(prompt):
        n = hashlib.sha256(prompt.encode()).digest()[0]
        return "not json" if n < 8 else json.dumps({"score": [0, 40, 75, 85, 90][n % 5], "reason": "test"})
    def fake_http(url, data=None, headers=None, timeout=0):
        return {"response": model(data["prompt"])} if data else json.loads(json.dumps(fx[url]))
    def record(job, score):
        r = floor(job, score); py[job["id"]] = list(r); return r
    ref.http_json, ref.apply_floor, ref.log = fake_http, record, lambda m: None
    ref.ntfy = lambda title, body, **kw: alerts.append(title)
    ref.main()

rows = n8n["rows"]
js = {r["id"]: [r["score"], r["floored"]] for r in rows if r["decision"] != "score_failed"}
js_alerts = sorted(f'{r["score"]}: {r["title"]} @ {r["company"]}' for r in rows if r["decision"] in ("send", "shadow"))
py_alerts = sorted(a for a in alerts if "daily summary" not in a)
checks = [("same jobs, scores and floor", js == py and len(py) > 20), ("same alerts", js_alerts == py_alerts and len(py_alerts) > 5),
          ("the cap is respected", len(js_alerts) <= cfg["max_alerts_per_run"]), ("the floor was exercised", any(v[1] for v in js.values())),
          ("a board that is down is reported", cfg["boards"]["greenhouse"][0] in n8n["summary"]["body"]),
          ("test mode is the default", n8n["summary"]["live"] is False and not any(r["decision"] == "send" for r in rows))]
for name, ok in checks: print("PASS" if ok else "FAIL", name)
print(f"{len(py)} jobs scored by both, {len(py_alerts)} alerts")
sys.exit(not all(ok for _, ok in checks))
