"""Automatischer Deploy: commit op development, push, PR naar main (automatisch gemerged).

Gebruik:
    python test/deploy.py                                   # commit-msg + PR-titel uit wijzigingen
    python test/deploy.py "Mijn commit message"            # PR-titel = commit-msg
    python test/deploy.py "msg" --pr "Mijn PR titel"       # aparte PR-titel
    python test/deploy.py "msg" --close 29,30              # sluit issue #29 en #30 via "Closes #xx"
    python test/deploy.py "msg" --pr "Titel" --close 29    # combinatie

Opmerkingen:
    - Vereist GITHUB_TOKEN in .env (t/m PR aanmaken + mergen). Geen `gh` CLI nodig.
    - De PR-body bevat "Closes #xx" voor elk opgegeven issue (autoclose op GitHub).
    - Merge-methode = merge commit (behoudt alle commits).
"""
import subprocess, sys, os, re

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))
except Exception:
    pass

import requests


def run(cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"FAAL: {' '.join(cmd)}\n{r.stderr.strip()}")
    return r.stdout.strip()


def parse_args(argv):
    """Zet argv om naar (commit_msg, pr_title, close_issues)."""
    commit = None
    pr = None
    close = []
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--pr":
            if not args:
                sys.exit("--pr vereist een waarde")
            pr = args.pop(0)
        elif a == "--close":
            if not args:
                sys.exit("--close vereist een waarde (bv. 29 of 29,30)")
            val = args.pop(0)
            for part in re.split(r"[,\s]+", val):
                part = part.strip()
                if part:
                    if not part.isdigit():
                        sys.exit(f"Ongeldig issue-nummer: {part}")
                    close.append(part)
        else:
            commit = a
    if pr is None:
        pr = commit
    return commit, pr, close


def api_base_from_remote(resolved_remote):
    """Leest {owner}/{repo} uit de git remote URL (https of SSH)."""
    m = re.search(r"(?:@|://)[^:/]+[:/]([^/]+)/([^/]+?)(?:\.git)?/?$", resolved_remote)
    if not m:
        sys.exit(f"Kan owner/repo niet afleiden uit remote: {resolved_remote}")
    return m.group(1), m.group(2)


def gh(token, method, url, **kw):
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
    }
    if "json" in kw:
        headers["Content-Type"] = "application/json"
    r = requests.request(method, url, headers=headers, **kw)
    if r.status_code >= 400:
        sys.exit(f"GitHub API FAAL ({r.status_code}) {url}\n{r.text[:500]}")
    return r.json() if r.content else None


def main():
    commit_msg, pr_title, close_issues = parse_args(sys.argv[1:])

    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    if branch != "development":
        sys.exit(f"Moet op development branch staan, nu: {branch}")

    status = run(["git", "status", "--porcelain"])
    if not status:
        sys.exit("Niets om te committen.")

    if not commit_msg:
        files = [l.strip().split(None, 1)[-1] for l in status.strip().splitlines() if l.strip()]
        base = os.path.commonprefix(files)
        short = [f[len(base):] if base else f for f in files]
        commit_msg = "Wijzigingen: " + ", ".join(short[:3])
        if len(short) > 3:
            commit_msg += f" +{len(short)-3}"

    if not pr_title:
        pr_title = commit_msg

    # 1. Token + repo info (vóór de push). De git-remote bevat bewust géén
    #    token (zie security review C1); git push/fetch gebruiken GITHUB_TOKEN
    #    uit .env via een tijdelijke, niet-opgeslagen URL.
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN niet gevonden in .env")
    remote = run(["git", "ls-remote", "--get-url", "origin"], check=False) or "https://github.com/Finnerdespin/aperiolibrum.git"
    owner, repo = api_base_from_remote(remote)
    api = f"https://api.github.com/repos/{owner}/{repo}"
    push_url = f"https://x-access-token:{token}@github.com/{owner}/{repo}.git"

    # 2. Commit + push
    run(["git", "add", "-A"])
    run(["git", "commit", "-m", commit_msg])
    print(f"[OK] Gecommit op development: {commit_msg}")

    run(["git", "push", push_url, "development"])
    print("[OK] Pushed naar development")

    head_ref = "development"

    # 4. Maak PR (of pak bestaande open PR)
    existing = gh(token, "GET", f"{api}/pulls",
                  params={"base": "main", "head": f"{owner}:{head_ref}", "state": "open"})
    body_lines = []
    if close_issues:
        body_lines.append("Dit sluit:")
        body_lines.extend(f"Closes #{n}" for n in close_issues)
    body = "\n".join(body_lines)

    if existing:
        pr = existing[0]
        # update titel + body als er iets te wijzigen valt
        gh(token, "PATCH", f"{api}/pulls/{pr['number']}",
           json={"title": pr_title, "body": body})
        pr_number = pr["number"]
        print(f"[OK] Bestaande PR #{pr_number} bijgewerkt: {pr_title}")
    else:
        pr_data = gh(token, "POST", f"{api}/pulls", json={
            "title": pr_title,
            "head": head_ref,
            "base": "main",
            "body": body,
        })
        pr_number = pr_data["number"]
        print(f"[OK] PR #{pr_number} aangemaakt: {pr_title}")

    # 5. Merge (merge commit) — endpoint is PUT, niet POST (POST geeft 404)
    merge_resp = requests.put(
        f"{api}/pulls/{pr_number}/merge",
        headers={"Authorization": f"token {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"},
        json={"merge_method": "merge"},
    )
    if merge_resp.status_code == 409:
        print(f"[INFO] PR #{pr_number} merge conflicteert of is al gemerged.")
    elif merge_resp.status_code >= 400:
        sys.exit(f"Merge van PR #{pr_number} FAAL ({merge_resp.status_code})\n{merge_resp.text[:500]}")
    else:
        data = merge_resp.json()
        print(f"[OK] PR #{pr_number} gemerged op main: {pr_title}")

    # 6. haal main + development lokaal op (sync na merge op GitHub)
    run(["git", "fetch", push_url, "main:refs/remotes/origin/main", "development:refs/remotes/origin/development"])
    print("[OK] Klaar. main is gemerged en lokaal bijgewerkt.")


if __name__ == "__main__":
    main()