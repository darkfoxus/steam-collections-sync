#!/usr/bin/env python3
"""Sync non-Steam artwork and titles: desktop Steam -> repo -> Wolf Steam.

Always run from the desktop. The server is only reached over SSH.
  check  compare desktop vs server (read-only)
  save   desktop -> ./data/  (commit this)
  push   ./data/ -> server   (shows the plan, asks, backs up first)
"""
import json, os, re, shlex, shutil, struct, subprocess, sys, tempfile, time
from pathlib import Path

def load_env():
    f = Path(__file__).resolve().parent / ".env"
    if not f.exists():
        sys.exit("Missing .env  ->  cp .env.example .env  and edit it")
    for line in f.read_text().splitlines():
        key, sep, val = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), val.strip().strip("\"'"))

def E(key):
    return os.environ.get(key) or sys.exit(f"Missing {key} in .env")

load_env()
HOST = E("STEAM_SYNC_HOST")
ACCOUNT = E("STEAM_SYNC_ACCOUNT")
LOCAL = Path(E("STEAM_SYNC_LOCAL")).expanduser() / ACCOUNT / "config"
REMOTE = E("STEAM_SYNC_REMOTE") + f"/{ACCOUNT}/config"
SKIP = re.compile(E("STEAM_SYNC_SKIP"), re.I)
DATA = Path(__file__).resolve().parent / "data"
ENTRY = re.compile(rb"(?i)\x02appid\x00(.{4})\x01appname\x00([^\x00]*)", re.S)


def sh(*cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)

def ssh(command, **kw):
    return sh("ssh", HOST, command, **kw)

def games(blob):
    return [(struct.unpack("<I", m[1])[0], m[2].decode(), m.span(2)) for m in ENTRY.finditer(blob)]

def norm(name):
    return "".join(c for c in name.casefold() if c.isalnum())

def art_of(files, appid):
    pat = re.compile(rf"^{appid}(?=\D)")
    return {f: pat.sub("", f) for f in files if pat.match(f)}

def local_games():
    return [(i, n) for i, n, _ in games((LOCAL / "shortcuts.vdf").read_bytes()) if not SKIP.search(n)]

def remote_state():
    blob = ssh(f"cat {shlex.quote(REMOTE + '/shortcuts.vdf')}", capture_output=True).stdout
    g = shlex.quote(REMOTE + "/grid")
    files = ssh(f"if [ -d {g} ]; then ls -1 {g}; fi", capture_output=True).stdout.decode().splitlines()
    return blob, files

def find(appid, name, remote):
    hits = [r for r in remote if r[0] == appid] or [r for r in remote if norm(r[1]) == norm(name)]
    return hits[0] if len(hits) == 1 else None


def check():
    blob, files = remote_state()
    remote = games(blob)
    grid = os.listdir(LOCAL / "grid")
    local = local_games()
    w = max((len(n) for _, n in local), default=4)

    print("FOUND   = on this desktop and on the server")
    print("MISSING = on this desktop, not matched on the server (add it in Wolf Steam first)")
    print("ART     = number of artwork files, desktop/server")
    print("ID      = 'same', or desktop id -> server id\n")
    print(f"{'STATUS':8} {'GAME':{w}}  {'ART':5}  ID")

    for appid, name in local:
        r = find(appid, name, remote)
        la = len(art_of(grid, appid))
        if not r:
            print(f"{'MISSING':8} {name:{w}}  {f'{la}/-':5}  -")
        else:
            ids = "same" if r[0] == appid else f"{appid} -> {r[0]}"
            art = f"{la}/{len(art_of(files, r[0]))}"
            print(f"{'FOUND':8} {name:{w}}  {art:5}  {ids}")


def save():
    tmp = Path(tempfile.mkdtemp(dir=DATA.parent))
    manifest = []
    grid = os.listdir(LOCAL / "grid")
    for appid, name in local_games():
        art = art_of(grid, appid)
        d = tmp / str(appid)
        d.mkdir()
        for f, suffix in art.items():
            shutil.copy2(LOCAL / "grid" / f, d / ("art" + suffix))
        manifest.append({"appid": appid, "name": name})
        print(f"saved  {name}  ({len(art)} files)")
    (tmp / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    tmp.chmod(0o755)
    if DATA.exists():
        shutil.rmtree(DATA)
    tmp.rename(DATA)


def push():
    manifest = json.loads((DATA / "manifest.json").read_text())
    blob, files = remote_state()
    remote = games(blob)
    stage = Path(tempfile.mkdtemp())
    (stage / "grid").mkdir()
    renames, stale = [], []
    for g in manifest:
        r = find(g["appid"], g["name"], remote)
        if not r:
            print(f"skip   {g['name']}  (not on server)")
            continue
        rid, rname, span = r
        src = list((DATA / str(g["appid"])).glob("art*"))
        for f in src:
            shutil.copy2(f, stage / "grid" / f"{rid}{f.name[3:]}")
        # same image slot with another extension would compete with the new one
        new = {f"{rid}{f.name[3:]}" for f in src}
        stems = {os.path.splitext(n)[0] for n in new}
        stale += [f for f in art_of(files, rid) if f not in new and os.path.splitext(f)[0] in stems]
        print(f"art    {g['name']}  -> {rid}  ({len(src)} files)")
        if rname != g["name"]:
            renames.append((span, g["name"]))
            print(f"title  {rname}  -> {g['name']}")
    for (a, b), name in sorted(renames, reverse=True):
        blob = blob[:a] + name.encode() + blob[b:]

    if input("\nIs Steam CLOSED in Wolf, and do you want to apply this? [y/N] ").lower() != "y":
        sys.exit("Nothing changed.")
    q = shlex.quote(REMOTE)
    backup = f"$HOME/steam-sync-backups/{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    ssh(f'mkdir -p "$HOME/steam-sync-backups" && cd {q} && mkdir -p grid && tar czf "{backup}" shortcuts.vdf grid')
    print(f"backup on server: {backup}")
    for f in stale:
        ssh(f"rm -f -- {shlex.quote(REMOTE + '/grid/' + f)}")
    sh("rsync", "-r", "--inplace", f"{stage}/grid/", f"{HOST}:{REMOTE}/grid/")
    if renames:
        (stage / "shortcuts.vdf").write_bytes(blob)
        sh("rsync", "--inplace", str(stage / "shortcuts.vdf"), f"{HOST}:{REMOTE}/shortcuts.vdf")
    shutil.rmtree(stage)
    print("Done. Open Steam in Wolf.")


def read_side(vdf, cloud, config):
    names = {i: n for i, n, _ in games(vdf)}
    items = {k: json.loads(v["value"]) for k, v in json.loads(cloud)
             if k.startswith(("user-collections.", "showcases.")) and not v.get("is_deleted")}
    titles = {c["id"]: c["name"] for k, c in items.items() if k.startswith("user-collections.")}

    # localconfig.vdf keeps the assignments as escaped JSON on one line
    m = re.search(r'^\s*"user-collections"\s+"((?:[^"\\]|\\.)*)"', config.decode(errors="replace"), re.M)
    assigned = json.loads(re.sub(r"\\(.)", r"\1", m[1])) if m else {}

    members = {}
    for cid in titles.keys() | assigned.keys():
        ids = assigned.get(cid, {}).get("added", [])
        members[titles.get(cid, cid)] = [names.get(i, f"unknown id {i}") for i in ids]

    shelves = [s for k, s in items.items() if k.startswith("showcases.")]
    shelves.sort(key=lambda s: s.get("nOrder", s.get("nLastChangedMS", 0)), reverse=True)
    order = [titles.get(s["strCollectionId"], s["strCollectionId"]) for s in shelves if s["strCollectionId"]]
    return members, order


def collections():
    cloud = "cloudstorage/cloud-storage-namespace-1.json"
    def fetch(path):
        return ssh(f"cat {shlex.quote(REMOTE + '/' + path)}", capture_output=True).stdout

    blob, _ = remote_state()
    sides = {
        "DESKTOP": read_side((LOCAL / "shortcuts.vdf").read_bytes(), (LOCAL / cloud).read_bytes(),
                             (LOCAL / "localconfig.vdf").read_bytes()),
        "SERVER": read_side(blob, fetch(cloud), fetch("localconfig.vdf")),
    }
    for side, (members, order) in sides.items():
        print(f"\n=== {side} ===")
        for title, found in sorted(members.items()):
            print(f"{title}: {', '.join(found) or '(empty)'}")
        print("Shelves:", " > ".join(order))

def assignments(config):
    text = config.decode("utf-8", "surrogateescape")
    m = re.search(r'^\s*"user-collections"\s+"((?:[^"\\]|\\.)*)"', text, re.M)
    if not m:
        sys.exit("No user-collections line in localconfig.vdf. Nothing changed.")
    return text, m, json.loads(re.sub(r"\\(.)", r"\1", m[1]))


def push_collections():
    def fetch(path):
        return ssh(f"cat {shlex.quote(REMOTE + '/' + path)}", capture_output=True).stdout

    blob, _ = remote_state()
    remote = games(blob)
    names = {r[0]: r[1] for r in remote}
    ids = {}
    for appid, name, _ in games((LOCAL / "shortcuts.vdf").read_bytes()):
        r = find(appid, name, remote)
        if r:
            ids[appid] = r[0]

    mine = assignments((LOCAL / "localconfig.vdf").read_bytes())[2]
    text, m, theirs = assignments(fetch("localconfig.vdf"))
    cloud = json.loads(fetch("cloudstorage/cloud-storage-namespace-1.json"))
    titles = {c["id"]: c["name"] for c in (json.loads(v["value"]) for k, v in cloud
              if k.startswith("user-collections.") and not v.get("is_deleted"))}

    changed = False
    for cid in mine.keys() | theirs.keys():
        if cid not in titles:
            print(f"skip   {cid}  (collection not on server)")
            continue
        old = theirs.get(cid, {}).get("added", [])
        want = [ids[i] for i in mine.get(cid, {}).get("added", []) if i in ids]
        new = [i for i in old if i not in ids.values()] + want
        if set(new) == set(old):
            continue
        changed = True
        for i in set(new) - set(old):
            print(f"add     {names[i]}  -> {titles[cid]}")
        for i in set(old) - set(new):
            print(f"remove  {names[i]}  <- {titles[cid]}")
        entry = theirs.setdefault(cid, {"id": cid, "added": [], "removed": []})
        entry["added"] = new
        entry["removed"] = [i for i in entry.get("removed", []) if i not in want]

    if not changed:
        sys.exit("Collections already match.")
    if input("\nIs Steam CLOSED in Wolf, and do you want to apply this? [y/N] ").lower() != "y":
        sys.exit("Nothing changed.")

    backup = f"$HOME/steam-sync-backups/collections-{time.strftime('%Y%m%d-%H%M%S')}.vdf"
    target = shlex.quote(REMOTE + "/localconfig.vdf")
    ssh(f'mkdir -p "$HOME/steam-sync-backups" && cp {target} "{backup}"')
    print(f"backup on server: {backup}")

    value = json.dumps(theirs, separators=(",", ":"), ensure_ascii=False)
    value = value.replace("\\", "\\\\").replace('"', '\\"')
    text = text[:m.start(1)] + value + text[m.end(1):]
    ssh(f"cat > {target}", input=text.encode("utf-8", "surrogateescape"))
    print("Done. Open Steam in Wolf.")


cmds = {"check": check, "save": save, "push": push, "collections": collections, "push-collections": push_collections}
if len(sys.argv) != 2 or sys.argv[1] not in cmds:
    sys.exit(__doc__)
try:
    cmds[sys.argv[1]]()
except subprocess.CalledProcessError as e:
    sys.exit(f"Failed: {e}\n{(e.stderr or b'').decode()}")
