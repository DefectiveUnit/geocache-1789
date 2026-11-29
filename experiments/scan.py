"""E1: polite scan of http://nightcaching.org/frenchisland/<xyz>.

- Five requests per second, aaa..zzz (lowercase) by default.
- 404 = miss. Anything else (200, 301, 403...) is recorded and the scan stops.
- Stops immediately on 429 / 5xx / connection trouble.
- Progress is saved, so a restart resumes where it left off.
- Every PUSH_EVERY seconds it updates data/state.json and pushes to GitHub,
  so the public page shows progress.

Usage:  python experiments/scan.py --exp E7 [--alphabet lower|upper|digits] [--ext .htm] [--no-push]
"""
from concurrent.futures import ThreadPoolExecutor
import argparse, itertools, json, string, subprocess, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "state.json"
BASE = "http://nightcaching.org/frenchisland/"
RATE = 5  # requests per second (5 in parallel, then wait out the second)
PUSH_EVERY = 5 * 60
AEST = timezone(timedelta(hours=11))
ALPHABETS = {"lower": string.ascii_lowercase, "upper": string.ascii_uppercase, "digits": string.digits}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


opener = urllib.request.build_opener(NoRedirect())


def check(url):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "puzzle-solver (1 req/s)"})
    try:
        with opener.open(req, timeout=20) as r:
            return r.status, r.headers.get("Location", "")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location", "")


def now():
    return datetime.now(AEST).isoformat(timespec="seconds")


def load():
    return json.loads(STATE.read_text(encoding="utf-8"))


def save(s):
    s["updated"] = now()
    STATE.write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def exp(s, eid):
    return next(e for e in s["experiments"] if e["id"] == eid)


def push(msg, enabled):
    if not enabled:
        return
    try:
        subprocess.run(["git", "-C", str(ROOT), "add", "data/state.json"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(ROOT), "commit", "-m", msg], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(ROOT), "pull", "--rebase", "-q"], check=False, capture_output=True)
        subprocess.run(["git", "-C", str(ROOT), "push", "-q"], check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        print("push failed:", e.stderr.decode(errors="ignore")[:200], flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alphabet", default="lower", choices=ALPHABETS)
    ap.add_argument("--exp", default="E1")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--ext", default="", help="suffix added to each name, e.g. .htm")
    ap.add_argument("--length", type=int, default=3)
    ap.add_argument("--wordlist", help="file of names; each is tried bare and with .htm")
    a = ap.parse_args()
    do_push = not a.no_push

    if a.wordlist:
        words = [w.strip() for w in (ROOT / a.wordlist).read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")]
        combos = list(dict.fromkeys(words + [w + ".htm" for w in words]))
    else:
        combos = ["".join(t) for t in itertools.product(ALPHABETS[a.alphabet], repeat=a.length)]
    s = load()
    e = exp(s, a.exp)
    start = e.get("progress", {}).get("done", 0)

    # Controls: known page 200, known-missing 404
    if check(BASE)[0] != 200 or check(BASE + "zzzzzz")[0] != 404:
        print("Control checks failed; not scanning.")
        return 1

    e["status"] = "running"
    e["progress"] = {"done": start, "total": len(combos), "last": e.get("progress", {}).get("last")}
    s["log"].append({"t": now(), "msg": f"{a.exp} started/resumed at #{start}."})
    save(s); push(f"{a.exp}: start at {start}", do_push)

    last_push = time.time()
    hits = []
    def safe(sfx):
        try:
            return check(BASE + sfx + a.ext)
        except Exception as ex:  # network trouble
            return None, str(ex)

    pool = ThreadPoolExecutor(RATE)
    for b in range(start, len(combos), RATE):
        t0 = time.time()
        batch = combos[b:b + RATE]
        for k, (code, loc) in enumerate(pool.map(safe, batch)):
            i, sfx = b + k, batch[k]
            print(f"{i+1}/{len(combos)} {sfx} {code}", flush=True)

            if code is None or code == 429 or code >= 500:
                s = load(); e = exp(s, a.exp)
                e["status"] = "queued"; e["progress"].update(done=i, last=sfx)
                s["log"].append({"t": now(), "msg": f"{a.exp} paused at '{sfx}': {code or loc}. Will resume later."})
                save(s); push(f"{a.exp}: paused", do_push)
                return 2

            if code != 404:
                hits.append(f"{sfx} → HTTP {code} {loc}".strip())
                s = load(); e = exp(s, a.exp)
                e["status"] = "done"; e["progress"].update(done=i + 1, last=sfx)
                e["result"] = "HIT: " + BASE + sfx + a.ext + f" (HTTP {code}{' → ' + loc if loc else ''})"
                s["log"].append({"t": now(), "msg": f"🎯 {a.exp} found something: {BASE}{sfx}{a.ext} (HTTP {code})"})
                save(s); push(f"{a.exp}: HIT {sfx}", do_push)
                return 0

            if time.time() - last_push > PUSH_EVERY:
                s = load(); e = exp(s, a.exp)
                e["progress"].update(done=i + 1, last=sfx)
                save(s); push(f"{a.exp}: progress {i+1}", do_push)
                last_push = time.time()
            elif (i + 1) % 50 == 0:
                s = load(); exp(s, a.exp)["progress"].update(done=i + 1, last=sfx); save(s)
        time.sleep(max(0, 1 - (time.time() - t0)))

    s = load(); e = exp(s, a.exp)
    e["status"] = "done"; e["progress"].update(done=len(combos), last=combos[-1])
    e["result"] = f"No hits in all {len(combos):,} combinations."
    s["log"].append({"t": now(), "msg": f"{a.exp} finished with no hits."})
    save(s); push(f"{a.exp}: complete, no hits", do_push)
    return 0


if __name__ == "__main__":
    sys.exit(main())
