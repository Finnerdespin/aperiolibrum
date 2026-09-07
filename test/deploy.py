"""Automatischer Deploy: commit op development, push, merge naar main, push main.

Gebruik:
    python test/deploy.py "Mijn commit message"
    python test/deploy.py                    # pakt automatisch wijzigingen als message
"""
import subprocess, sys, os, re

def run(cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"FAAL: {' '.join(cmd)}\n{r.stderr.strip()}")
    return r.stdout.strip()

def main():
    msg = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None

    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    if branch != "development":
        sys.exit(f"Moet op development branch staan, nu: {branch}")

    status = run(["git", "status", "--porcelain"])
    if not status:
        sys.exit("Niets om te committen.")

    if not msg:
        # Pak wijzigingen als korte beschrijving
        files = [l.strip().split(None, 1)[-1] for l in status.strip().splitlines() if l.strip()]
        base = os.path.commonprefix(files)
        short = [f[len(base):] if base else f for f in files]
        msg = "Wijzigingen: " + ", ".join(short[:3])
        if len(short) > 3:
            msg += f" +{len(short)-3}"

    run(["git", "add", "-A"])
    run(["git", "commit", "-m", msg])
    print(f"[OK] Gecommit op development: {msg}")

    run(["git", "push", "origin", "development"])
    print("[OK] Pushed naar development")

    run(["git", "fetch", "origin", "main"])
    run(["git", "checkout", "main"])
    run(["git", "merge", "origin/main", "--no-edit"])
    run(["git", "merge", "development", "--no-edit"])
    run(["git", "push", "origin", "main"])
    run(["git", "checkout", "development"])
    print("[OK] Gemerged en gepusht naar main")

if __name__ == "__main__":
    main()
