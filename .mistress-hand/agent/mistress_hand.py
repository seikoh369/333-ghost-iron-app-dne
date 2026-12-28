# MISTRESS hand v5: reads and writes files in ONE folder, and asks you before every job.
# It cannot run commands. Its notes live on the "mistress-hand" branch, so they never rebuild the site.
# That repo is public: anything you agree to share can be seen by anyone.
import base64, getpass, json, os, pathlib, re, sys, time
import requests

API = "https://api.github.com/repos/seikoh369/333-ghost-iron-app-dne/contents/.mistress-hand/"
BRANCH = "mistress-hand"
ROOT = (pathlib.Path.home() / ".mistress-hand").resolve()
MAX_SHARE, MAX_WRITE, STALE, BEAT, POLL = 20000, 200000, 3600, 600, 20
SECRET = re.compile(r"sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AIza[\w-]{30,}|AKIA[A-Z0-9]{16}|PRIVATE KEY")
HEAD = {}


def clean(text):
    """Show control characters as ?, so a job can't disguise itself on screen."""
    return "".join(c if c in "\n\t" or c.isprintable() else "?" for c in str(text))


def get(name):
    r = requests.get(API + name, headers=HEAD, params={"ref": BRANCH}, timeout=30)
    if r.status_code == 404:
        return None, None
    r.raise_for_status()
    j = r.json()
    return json.loads(base64.b64decode(j["content"])), j["sha"]


def put(name, data, sha):
    body = {"message": "hand: " + name, "branch": BRANCH,
            "content": base64.b64encode(json.dumps(data, indent=1).encode()).decode()}
    if sha:
        body["sha"] = sha
    requests.put(API + name, headers=HEAD, json=body, timeout=30).raise_for_status()


def beat():
    _, sha = get("heartbeat.json")
    put("heartbeat.json", {"t": int(time.time() * 1000), "version": 5, "can": ["read", "write"]}, sha)


def inside(name):
    """Only a file inside the work folder, wherever links or .. try to lead."""
    if not isinstance(name, str) or not name.strip() or "\0" in name:
        raise ValueError("no file name")
    f = (ROOT / name).resolve()
    if ROOT not in f.parents:
        raise ValueError("outside the work folder")
    return f


def ask(question):
    return input(question + " Type yes to allow: ").strip().lower() == "yes"


def work(job):
    if not isinstance(job, dict):
        raise ValueError("bad job")
    kind = job.get("kind")
    p = job.get("payload") if isinstance(job.get("payload"), dict) else {}
    if kind not in ("read", "write"):
        raise ValueError("this hand only reads and writes files; it can't run commands")
    if time.time() - float(job.get("t") or 0) / 1000 > STALE:
        raise ValueError("too old, ask again")
    f = inside(p.get("path"))
    name = clean(f.relative_to(ROOT))
    if kind == "read":
        if not f.is_file():
            raise ValueError("no such file")
        with f.open("rb") as fh:
            text = fh.read(MAX_SHARE).decode(errors="replace")
        if SECRET.search(text):
            raise ValueError("looks like it holds a key, so it was not shared")
        print("\nShe wants to READ:", name, "\n-----\n" + clean(text[:1500]) + "\n-----")
        if not ask("This puts it on a PUBLIC page."):
            raise ValueError("the user said no")
        return text
    text = p.get("text")
    if not isinstance(text, str) or len(text) > MAX_WRITE:
        raise ValueError("no text, or too long")
    print("\nShe wants to", "REPLACE:" if f.exists() else "WRITE:", name, "\n-----\n" + clean(text) + "\n-----")
    if not ask("Save this file?"):
        raise ValueError("the user said no")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    return "saved " + name


def once(done):
    """Answer each waiting job once. Results are kept apart, so jobs are never rewritten."""
    jobs, _ = get("jobs.json")
    old, _ = get("results.json")
    done.update(r.get("id") for r in old or [])
    for job in (jobs or [])[-10:]:
        jid = job.get("id") if isinstance(job, dict) else None
        if not isinstance(jid, str) or jid in done:
            continue
        done.add(jid)
        try:
            res = {"id": jid, "ok": True, "output": work(job)}
        except (ValueError, TypeError, OSError) as e:
            res = {"id": jid, "ok": False, "output": str(e) if isinstance(e, ValueError) else "couldn't use that file"}
        print("->", "done" if res["ok"] else clean(res["output"]))
        old, sha = get("results.json")
        put("results.json", ((old or []) + [res])[-30:], sha)


def main():
    if not sys.stdin.isatty():
        sys.exit("Run this in a terminal window: it has to be able to ask you.")
    token = os.environ.pop("MISTRESS_GH_TOKEN", "") or getpass.getpass("GitHub token (hidden as you paste): ").strip()
    if not token:
        sys.exit("No token, so nothing started.")
    HEAD.update({"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"})
    ROOT.mkdir(exist_ok=True)
    print("Hand is on. Only folder it can touch:", ROOT, "\nCtrl+C stops it.")
    done, last = set(), 0
    while True:
        try:
            if time.time() - last > BEAT:
                beat()
                last = time.time()
            once(done)
        except (requests.RequestException, ValueError) as e:
            code = getattr(getattr(e, "response", None), "status_code", "")
            print("GitHub problem", code, "- trying again")
        time.sleep(POLL)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nHand is off.")
