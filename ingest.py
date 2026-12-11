#!/usr/bin/env python3
"""Fetch, normalise and rank jobs for Vishal's profile.

Sources fall into two kinds and it matters which is which:

  * ATS boards (Greenhouse, Ashby, Lever, Workable, SmartRecruiters) - the company
    publishes its own openings on an endpoint meant to be read. Fresher than any
    aggregator, and the link goes to the real posting.
  * Aggregators (Remotive, Arbeitnow, Himalayas, Jobicy, RemoteOK, WWR, HN) - wide
    but noisy; several are remote-only or EU-skewed.

Every source is fail-soft: one dead endpoint must never take the run down. The
output is data/jobs.json, which the site reads directly.
"""
import json, re, sys, time, html, urllib.request, urllib.error
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import os
# ROOT is wherever this script lives, so the same file works on this box and in CI
ROOT = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/125 Safari/537.36",
      "Accept": "application/json, text/xml, */*"}
TIMEOUT = 30

def get(url, headers=None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()

def jget(url, **kw):
    return json.loads(get(url, **kw))

def clean(s):
    if not s: return ""
    s = re.sub(r"<[^>]+>", " ", html.unescape(str(s)))
    return re.sub(r"\s+", " ", s).strip()

def iso(dt):
    if isinstance(dt, (int, float)):
        return datetime.fromtimestamp(dt, timezone.utc).isoformat()
    return dt or None

# ---------------------------------------------------------------- aggregators
def src_remotive():
    out = []
    for j in jget("https://remotive.com/api/remote-jobs?limit=400").get("jobs", []):
        out.append(dict(title=j.get("title"), company=j.get("company_name"),
                        location=j.get("candidate_required_location") or "Remote",
                        url=j.get("url"), source="Remotive", remote=True,
                        posted=iso(j.get("publication_date")),
                        desc=clean(j.get("description"))[:1200], salary=j.get("salary") or "",
                        tags=[t.lower() for t in (j.get("tags") or [])]))
    return out

def src_arbeitnow():
    out = []
    for j in jget("https://www.arbeitnow.com/api/job-board-api").get("data", []):
        out.append(dict(title=j.get("title"), company=j.get("company_name"),
                        location=j.get("location") or "", url=j.get("url"), source="Arbeitnow",
                        remote=bool(j.get("remote")), posted=iso(j.get("created_at")),
                        desc=clean(j.get("description"))[:1200], salary=j.get("salary") or "",
                        tags=[t.lower() for t in (j.get("tags") or [])]))
    return out

def src_himalayas():
    out = []
    for j in jget("https://himalayas.app/jobs/api?limit=200").get("jobs", []):
        out.append(dict(title=j.get("title"), company=j.get("companyName"),
                        location=(j.get("locationRestrictions") or ["Remote"])[0] if isinstance(j.get("locationRestrictions"), list) else "Remote",
                        url=j.get("applicationLink") or j.get("guid") or "",
                        source="Himalayas", remote=True, posted=iso(j.get("pubDate")),
                        desc=clean(j.get("description"))[:1200],
                        salary=(f"{j.get('minSalary')}-{j.get('maxSalary')} {j.get('salaryCurrency') or ''}".strip(" -") if j.get("minSalary") else ""),
                        tags=[t.lower() for t in (j.get("categories") or [])]))
    return out

def src_jobicy():
    out = []
    for j in jget("https://jobicy.com/api/v2/remote-jobs?count=100").get("jobs", []):
        out.append(dict(title=j.get("jobTitle"), company=j.get("companyName"),
                        location=j.get("jobGeo") or "Remote", url=j.get("url"), source="Jobicy",
                        remote=True, posted=iso(j.get("pubDate")),
                        desc=clean(j.get("jobExcerpt"))[:1200],
                        salary=(f"{j.get('annualSalaryMin')}-{j.get('annualSalaryMax')} {j.get('salaryCurrency') or ''}".strip(" -") if j.get("annualSalaryMin") else ""),
                        tags=[t.lower() for t in (j.get("jobIndustry") or [])]))
    return out

def src_remoteok():
    data = jget("https://remoteok.com/api")
    out = []
    for j in data[1:] if isinstance(data, list) else []:
        out.append(dict(title=j.get("position"), company=j.get("company"),
                        location=j.get("location") or "Remote", url=j.get("url") or j.get("apply_url"),
                        source="RemoteOK", remote=True, posted=iso(j.get("epoch")),
                        desc=clean(j.get("description"))[:1200], salary=j.get("salary_min") and str(j.get("salary_min")) or "",
                        tags=[t.lower() for t in (j.get("tags") or [])]))
    return out

def src_wwr():
    import xml.etree.ElementTree as ET
    body = get("https://weworkremotely.com/categories/remote-programming-jobs.rss")
    root = ET.fromstring(body)
    out = []
    for it in root.iter("item"):
        title = clean(it.findtext("title") or "")
        parts = title.split(":", 1)
        co, ti = (parts[0].strip(), parts[1].strip()) if len(parts) == 2 else ("", title)
        out.append(dict(title=ti, company=co, location=clean(it.findtext("region") or "Remote"),
                        url=it.findtext("link"), source="WeWorkRemotely", remote=True,
                        posted=iso(it.findtext("pubDate")), desc=clean(it.findtext("description"))[:1200],
                        salary="", tags=[]))
    return out

# ---------------------------------------------------------------- company ATS
def src_greenhouse(tokens):
    out = []
    for tok in tokens:
        try:
            d = jget(f"https://boards-api.greenhouse.io/v1/boards/{tok}/jobs?content=false")
        except Exception:
            continue
        for j in d.get("jobs", []):
            out.append(dict(title=j.get("title"), company=j.get("company_name") or tok.title(),
                            location=(j.get("location") or {}).get("name") or "",
                            url=j.get("absolute_url"), source=f"Greenhouse · {tok}",
                            remote="remote" in ((j.get("location") or {}).get("name") or "").lower(),
                            posted=iso(j.get("updated_at")), desc="", salary="", tags=[]))
    return out

def src_ashby(tokens):
    out = []
    for tok in tokens:
        try:
            d = jget(f"https://api.ashbyhq.com/posting-api/job-board/{tok}")
        except Exception:
            continue
        for j in d.get("jobs", []):
            out.append(dict(title=j.get("title"), company=tok.title(), location=j.get("location") or "",
                            url=j.get("jobUrl"), source=f"Ashby · {tok}", remote=bool(j.get("isRemote")),
                            posted=iso(j.get("publishedAt")), desc=clean(j.get("descriptionHtml"))[:1200],
                            salary="", tags=[]))
    return out

def src_smartrec(tokens):
    out = []
    for tok in tokens:
        try:
            d = jget(f"https://api.smartrecruiters.com/v1/companies/{tok}/postings?limit=100")
        except Exception:
            continue
        for j in d.get("content", []):
            loc = j.get("location") or {}
            out.append(dict(title=j.get("name"), company=(j.get("company") or {}).get("name") or tok.title(),
                            location=", ".join(filter(None, [loc.get("city"), loc.get("country")])),
                            url=f"https://jobs.smartrecruiters.com/{tok}/{j.get('id')}",
                            source=f"SmartRecruiters · {tok}", remote=bool(loc.get("remote")),
                            posted=iso(j.get("releasedDate")), desc="", salary="", tags=[]))
    return out

def src_lever(tokens):
    out = []
    for tok in tokens:
        try:
            d = jget(f"https://api.lever.co/v0/postings/{tok}?mode=json")
        except Exception:
            continue
        for j in d if isinstance(d, list) else []:
            out.append(dict(title=j.get("text"), company=tok.title(),
                            location=(j.get("categories") or {}).get("location") or "",
                            url=j.get("hostedUrl"), source=f"Lever · {tok}",
                            remote="remote" in (((j.get("categories") or {}).get("location") or "").lower()),
                            posted=iso((j.get("createdAt") or 0) / 1000 if j.get("createdAt") else None),
                            desc=clean(j.get("descriptionPlain"))[:1200], salary="", tags=[]))
    return out

# India-first boards where they exist, then global infrastructure companies.
# Each token was probed for a non-empty board before being added.
GH = ["druva", "zenoti", "hackerrank", "gitlab", "samsara", "stripe", "cloudflare", "hashicorp",
      "canonical", "datadog", "confluent", "grafanalabs", "cockroachlabs", "neondatabase",
      "supabase", "retool", "vercel", "databricks", "docker",
      # Indian boards that answered a token probe (phonepe/flipkart/swiggy etc. publish nothing public)
      "druva", "zenoti", "hackerrank"]
ASHBY = ["sarvam", "atlan", "navi", "ramp", "openai", "linear", "vanta", "replit", "posthog", "modal",
         "together", "baseten", "clerk"]
SMARTREC = ["freshworks"]
LEVER = ["paytm", "zeta", "fampay", "meesho", "cred"]

# Optional: aggregators that resell LinkedIn/Indeed-style inventory behind a free key.
# They stay inert until the keys exist, rather than failing every run.
def src_adzuna():
    app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        raise RuntimeError("no ADZUNA_APP_ID/ADZUNA_APP_KEY set - skipping")
    out = []
    for page in (1, 2):
        url = (f"https://api.adzuna.com/v1/api/jobs/in/search/{page}"
               f"?app_id={app_id}&app_key={app_key}&results_per_page=50&content-type=application/json"
               f"&what=platform%20engineer")
        for j in jget(url).get("results", []):
            out.append(dict(title=j.get("title"), company=(j.get("company") or {}).get("display_name"),
                            location=(j.get("location") or {}).get("display_name") or "India",
                            url=j.get("redirect_url"), source="Adzuna (India)", remote=False,
                            posted=iso(j.get("created")), desc=clean(j.get("description"))[:1200],
                            salary="", tags=[]))
    return out

def src_jooble():
    key = os.environ.get("JOOBLE_KEY")
    if not key:
        raise RuntimeError("no JOOBLE_KEY set - skipping")
    import urllib.request as _u
    body = json.dumps({"keywords": "kubernetes platform engineer", "location": "Bengaluru", "page": "1"}).encode()
    req = _u.Request(f"https://jooble.org/api/{key}", data=body,
                     headers={"Content-Type": "application/json", **UA})
    d = json.loads(_u.urlopen(req, timeout=TIMEOUT).read())
    return [dict(title=j.get("title"), company=j.get("company"), location=j.get("location") or "",
                 url=j.get("link"), source="Jooble", remote=False, posted=iso(j.get("updated")),
                 desc=clean(j.get("snippet"))[:1200], salary=j.get("salary") or "", tags=[])
            for j in d.get("jobs", [])]

# ---------------------------------------------------------------- scoring
US_ONLY = ["us only", "usa only", "united states only", "us-remote", "must be located in the us",
           "authorized to work in the us", "authorised to work in the us", "us work authorization",
           "canada only", "must reside in the us", "us residents only"]
REMOTE_ANY = ["anywhere", "worldwide", "global", "remote - anywhere", "remote (global)"]
INDIA = ["bangalore", "bengaluru", "india", "hyderabad", "pune", "chennai", "gurgaon", "noida", "mumbai"]
GULF = ["dubai", "abu dhabi", "uae", "saudi", "riyadh", "qatar", "doha", "kuwait", "oman", "bahrain"]
EUROPE = ["berlin", "amsterdam", "london", "paris", "munich", "dublin", "lisbon", "barcelona",
          "stockholm", "zurich", "europe", "germany", "netherlands", "ireland", "spain", "portugal"]

def region_of(job):
    loc = f"{(job.get('location') or '')}".lower()
    title = job["title"].lower()
    US_CITY = ("ca", "ny", "wa", "tx", "ma", "il", "co", "ga", "seattle", "san francisco", "new york",
               "austin", "boston", "chicago", "denver", "atlanta", "los angeles", "foster city",
               "palo alto", "mountain view", "sunnyvale", "usa", "united states", "canada", "toronto")
    if any(k in loc for k in INDIA): return "India"
    if any(k in loc for k in GULF): return "Gulf"
    if any(k in loc for k in EUROPE): return "Europe"
    if any(k in loc for k in US_ONLY) or any(k in loc for k in US_CITY):
        return "US/Canada"
    if any(k in loc for k in REMOTE_ANY) or job.get("remote"): return "Remote (global)"
    return "Other"

def score(job, prof):
    text = f"{job['title']} {job.get('desc','')} {' '.join(job.get('tags') or [])}".lower()
    title = job["title"].lower()
    loc = (job.get("location") or "").lower()

    s = 0
    hits = []
    for kw, w in prof["core"].items():
        if kw in text:
            s += w
            hits.append(kw)
    for kw, w in prof["title_boost"].items():
        if kw in title:
            s += w
    for kw in prof["title_block"]:
        if kw in title:
            s -= 40
    for kw, w in prof["locations"].items():
        if kw in loc:
            s += w
    if any(x in title for x in ("senior", "staff", "lead", "principal")):
        s += 5
    if any(x in title for x in ("junior", "associate", "entry")):
        s -= 10
    # a job he cannot legally take is not a lead, however good the stack match
    reg = region_of(job)
    job["region"] = reg
    s += {"India": 26, "Gulf": 10, "Europe": 8, "Remote (global)": 12,
          "US/Canada": -28, "Other": -4}[reg]
    if any(k in text for k in US_ONLY):
        s -= 22
    if reg == "Remote (global)" and any(k in text for k in ("india", "ist", "asia")):
        s += 6
    FIX = {"openai": "OpenAI", "grafanalabs": "Grafana Labs", "cockroachlabs": "Cockroach Labs",
           "temporaltechnologies": "Temporal", "neondatabase": "Neon", "mitre media": "MITRE Media"}
    co = (job.get("company") or "").strip()
    job["company"] = FIX.get(co.lower(), co)
    job["score"] = s
    job["matched"] = sorted(set(hits), key=lambda k: -prof["core"][k])[:8]
    return job

def main():
    prof = json.load(open(f"{ROOT}/profile.json"))
    sources = [
        ("Remotive", src_remotive), ("Arbeitnow", src_arbeitnow), ("Himalayas", src_himalayas),
        ("Jobicy", src_jobicy), ("RemoteOK", src_remoteok), ("WeWorkRemotely", src_wwr),
        ("Greenhouse", lambda: src_greenhouse(GH)), ("Ashby", lambda: src_ashby(ASHBY)),
        ("Lever", lambda: src_lever(LEVER)),
        ("SmartRecruiters", lambda: src_smartrec(SMARTREC)),
        ("Adzuna", src_adzuna), ("Jooble", src_jooble),
    ]
    all_jobs, stats = [], {}
    for name, fn in sources:
        t0 = time.time()
        try:
            rows = fn()
            stats[name] = {"ok": True, "count": len(rows), "secs": round(time.time() - t0, 1)}
        except Exception as e:
            rows = []
            stats[name] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:90]}", "count": 0}
        all_jobs += [r for r in rows if r.get("title") and r.get("url")]
        print(f"{name:14} {stats[name]}", file=sys.stderr)

    # dedupe on url, then on title+company
    seen_u, seen_t, uniq = set(), set(), []
    for j in all_jobs:
        u = (j["url"] or "").split("?")[0]
        k = (j["title"].strip().lower(), (j.get("company") or "").strip().lower())
        if u in seen_u or k in seen_t:
            continue
        seen_u.add(u); seen_t.add(k); uniq.append(j)

    scored = [score(j, prof) for j in uniq]
    # a title must contain an engineering signal — score alone let HR and DS roles through
    MUST = ("engineer", "developer", "sre", "reliability", "platform", "infrastructur", "devops",
            "backend", "back-end", "systems", "cloud", "architect", "technical", "software")
    KILL = ("industrial relations", "data scientist", "machine learning scientist", "recruiter",
            "talent acquisition", "people systems", "product manager", "program manager",
            "account manager", "finance", "legal", "nurse", "sales")
    keep = [j for j in scored
            if j["score"] >= 22
            and any(m in j["title"].lower() for m in MUST)
            and not any(k in j["title"].lower() for k in KILL)]
    keep.sort(key=lambda j: (-j["score"], j.get("posted") or ""), reverse=False)

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "profile": prof["name"],
        "total_fetched": len(all_jobs),
        "total_unique": len(uniq),
        "total_matched": len(keep),
        "sources": stats,
        "jobs": keep[:400],
    }
    json.dump(out, open(f"{ROOT}/data/jobs.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nfetched={len(all_jobs)} unique={len(uniq)} matched={len(keep)}", file=sys.stderr)

if __name__ == "__main__":
    main()
