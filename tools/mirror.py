#!/usr/bin/env python3
"""Copy tonight's Courtside Edge data from the Claude app's saved database docs into data/*.json for this site.

  python3 tools/mirror.py plan  DOCS DATE                 -> prints the uploaded-file ids to download (JSON list)
  python3 tools/mirror.py build DOCS ASSETS REPO DATE     -> writes REPO/data/{board,players,lock,live,lines,record,crowd}.json

DOCS   = folder written by ArtifactData reads with out_dir (DOCS/boards/DATE.json, DOCS/live/*.json, DOCS/record/*.json)
ASSETS = folder searched (recursively) for the downloaded files, named <asset id>.<ext>
Data files are written only when their content changed. The public record keeps Heat Check fields only.
"""
import sys, os, json, glob, struct, io, zipfile

DROP = {"pass", "soft", "threat", "threat2", "likely", "odd", "brk", "cal", "cal2", "pool", "lg"}


def load(p):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return None


def ptr_ids(doc):
    ids = []
    if not isinstance(doc, dict):
        return ids
    for k in ("boardAsset", "playersAsset", "fileAsset"):
        a = doc.get(k)
        if isinstance(a, dict) and isinstance(a.get("id"), str):
            ids.append(a["id"])
    return ids


def decode(path):
    b = open(path, "rb").read()
    if b[:4] == b"PK\x03\x04":
        z = zipfile.ZipFile(io.BytesIO(b))
        return json.loads(z.read(z.namelist()[0]))
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        from PIL import Image
        px = Image.open(io.BytesIO(b)).convert("L").tobytes()
        if px[:4] != b"CEJ1":
            raise ValueError("not a data image")
        n = struct.unpack(">I", px[4:8])[0]
        return json.loads(px[8:8 + n])
    return json.loads(b.decode("utf-8"))


def find_asset(root, aid):
    hits = glob.glob(os.path.join(root, "**", aid + "*"), recursive=True)
    return hits[0] if hits else None


def docs_for(docs, date):
    board = load(os.path.join(docs, "boards", date + ".json"))
    live = load(os.path.join(docs, "live", date + ".json"))
    lock = load(os.path.join(docs, "live", "lock-" + date + ".json"))
    crowd = load(os.path.join(docs, "live", "crowd-" + date + ".json"))
    lines = {}
    for p in glob.glob(os.path.join(docs, "live", "lines-" + date + "-*.json")):
        gid = os.path.basename(p)[len("lines-" + date + "-"):-5]
        lines[gid] = load(p)
    return board, live, lock, lines, crowd


def plan(docs, date):
    board, live, lock, lines, crowd = docs_for(docs, date)
    ids = []
    for d in [board, live, lock, crowd] + list(lines.values()):
        ids += ptr_ids(d)
    print(json.dumps(sorted(set(ids))))


def hyd(doc, assets):
    if isinstance(doc, dict) and doc.get("ptr") and isinstance(doc.get("fileAsset"), dict):
        p = find_asset(assets, doc["fileAsset"]["id"])
        if not p:
            raise FileNotFoundError("missing file " + doc["fileAsset"]["id"])
        out = decode(p)
        out["fileAsset"] = doc["fileAsset"]
        return out
    return doc


def write_if_changed(path, obj, log):
    s = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
    old = None
    if os.path.exists(path):
        old = open(path, encoding="utf-8").read()
    if old != s:
        with open(path, "w", encoding="utf-8") as f:
            f.write(s)
        log.append(os.path.basename(path))


def build(docs, assets, repo, date):
    out = os.path.join(repo, "data")
    os.makedirs(out, exist_ok=True)
    changed, notes = [], []
    board, live, lock, lines, crowd = docs_for(docs, date)
    if board:
        if board.get("boardAsset") and board.get("playersAsset"):
            bp = find_asset(assets, board["boardAsset"]["id"])
            pp = find_asset(assets, board["playersAsset"]["id"])
            if not bp or not pp:
                raise FileNotFoundError("board files not downloaded")
            b = decode(bp)
            p = decode(pp)
            if not b.get("updatedAt") and board.get("updatedAt"):
                b["updatedAt"] = board["updatedAt"]
            b.setdefault("date", date)
            if len(p) < 20 or not b.get("games"):
                raise ValueError("board looks empty: %d players, %d games" % (len(p), len(b.get("games") or [])))
            write_if_changed(os.path.join(out, "board.json"), b, changed)
            write_if_changed(os.path.join(out, "players.json"), p, changed)
        else:
            notes.append("board doc is not in the file format; board not copied")
    else:
        notes.append("no board yet for " + date)
    if lock:
        v = hyd(lock, assets)
        if v.get("date") == date:
            # games engine v2 reads are admin-only: keep them out of the public copy
            v = dict(v); v.pop("watch", None); v["games"] = {k: {kk: vv for kk, vv in (g or {}).items() if kk != "ge2"} for k, g in (v.get("games") or {}).items()}
            write_if_changed(os.path.join(out, "lock.json"), v, changed)
    if live:
        v = hyd(live, assets)
        write_if_changed(os.path.join(out, "live.json"), v, changed)
    if crowd:  # Crowd Noise scan (written sources + YouTube cappers)
        v = hyd(crowd, assets)
        if isinstance(v, dict) and v.get("date") == date and v.get("picks"):
            v = {k: x for k, x in v.items() if k != "fileAsset"}
            write_if_changed(os.path.join(out, "crowd.json"), v, changed)
    if lines:
        arr = []
        for gid, d in sorted(lines.items()):
            v = hyd(d, assets)
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault("gid", gid)
                arr.append(v)
        write_if_changed(os.path.join(out, "lines.json"), arr, changed)
    recs = []
    for f in sorted(glob.glob(os.path.join(docs, "record", "*.json"))):
        rid = os.path.basename(f)[:-5]
        if not rid[:4].isdigit():
            continue
        r = load(f)
        if isinstance(r, dict):
            r = hyd(r, assets)
            recs.append(dict({k: v for k, v in r.items() if k not in DROP and k != "fileAsset"}, id=rid))
    if len(recs) >= 40:
        write_if_changed(os.path.join(out, "record.json"), recs, changed)
    else:
        notes.append("record has only %d nights; not replaced" % len(recs))
    # Point-in-time archive of the NBA.com player snapshot (for honest backtests of tracking stats):
    # one file per pull day, data/trk-hist/<Toronto date of "at">.json, written once and never changed.
    try:
        t = load(os.path.join(out, "tracking.json"))
        if isinstance(t, dict) and t.get("at") and t.get("cur"):
            import datetime as _dt
            from zoneinfo import ZoneInfo
            d = _dt.datetime.fromisoformat(t["at"].replace("Z", "+00:00")).astimezone(ZoneInfo("America/Toronto")).strftime("%Y-%m-%d")
            hp = os.path.join(out, "trk-hist", d + ".json")
            if not os.path.exists(hp):
                os.makedirs(os.path.dirname(hp), exist_ok=True)
                with open(hp, "w") as f:
                    json.dump({"at": t["at"], "F": t.get("F"), "cur": t["cur"], "l5": t.get("l5"), "teams": t.get("teams"), "names": t.get("names")}, f, separators=(",", ":"))
                changed.append("trk-hist/" + d + ".json")
    except Exception as e:
        notes.append("trk-hist: " + str(e)[:80])
    print(json.dumps({"ok": True, "date": date, "changed": changed, "notes": notes}))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "plan" and len(a) == 3:
        plan(a[1], a[2])
    elif a and a[0] == "build" and len(a) == 5:
        build(a[1], a[2], a[3], a[4])
    else:
        print(__doc__)
        sys.exit(2)
