"""`bsp.py mapsounds`: the original sounds that a set of mapping reports names, for Nightly's side-by-side view.

A sound comes, in this order, from the pakfile of a map that uses it, a loose `sound/` folder, or the base-game
archives (`vpk.BaseGame`). A soundscript name (`ambient.steam01`) is played as its first wave.
The files are the source games' own: INTERNAL ONLY, so the output folder must be outside every git checkout.
Written: `<out>/<path under sound/>`, and `<out>/index.json` ({name in the report: file}).
"""
import collections
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile

from . import reader, vpk

EXT = (".wav", ".mp3", ".ogg")
SCRIPT = re.compile(r"(^|/)(game_sounds|level_sounds|npc_sounds)[^/]*\.txt$|_level_sounds\.txt$")
_TOKEN = re.compile(r'//[^\n]*|"([^"]*)"|([{}])|([^\s{}"]+)')
_PLAYABLE = (1, 3)                 # PCM and float; browsers do not play the ADPCM most Source sounds are stored as


def clean(name):
    """A sound name without the engine's leading control characters (`*#@><^)(}$!?`), as a path under `sound/`; "" when it leaves it."""
    n = re.sub(r"^[*#@<>^()}$!?&~`+%\s]+", "", str(name).lower().replace("\\", "/"))
    n = re.sub(r"/{2,}", "/", n).strip("/ ")
    n = re.sub(r"^sound/", "", n)
    return "" if ".." in n.split("/") or "\0" in n else n


def waves(text):
    """{soundscript name: its first wave} of one `game_sounds*.txt`."""
    out, depth, name, last, key = {}, 0, "", "", ""
    for m in _TOKEN.finditer(text):
        if m.group(0).startswith("//"):
            continue
        if m.group(2) == "{":
            if depth == 0:
                name = last.lower()
            depth, key = depth + 1, ""
        elif m.group(2) == "}":
            depth, key = max(0, depth - 1), ""
        else:
            word = m.group(1) if m.group(1) is not None else m.group(3)
            if key == "wave" and name:
                out.setdefault(name, clean(word))
                key = ""
            else:
                key = word.lower()
            last = word
    return out


def wanted(reports):
    """{sound name: {map ids}} of every `*.mappings.json` under the folder, and how many reports there were."""
    want, n = collections.defaultdict(set), 0
    for d, _, files in os.walk(reports):
        for f in files:
            if not f.endswith(".mappings.json"):
                continue
            with open(os.path.join(d, f), encoding="utf-8") as h:
                doc = json.load(h)
            n += 1
            for e in doc.get("entries", ()):
                if e.get("kind") == "sound" and e.get("original"):
                    want[e["original"]].add(str(doc.get("map", "")).lower())
    return dict(want), n


class _Slice(io.RawIOBase):
    """A read-only file over `ln` bytes of an open file; closing it closes that file."""

    def __init__(self, f, off, ln):
        self._f, self._o, self._n, self._p = f, off, ln, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, pos, whence=0):
        self._p = max(0, pos if whence == 0 else self._p + pos if whence == 1 else self._n + pos)
        return self._p

    def readinto(self, b):
        k = max(0, min(len(b), self._n - self._p))
        self._f.seek(self._o + self._p)
        data = self._f.read(k)
        b[:len(data)] = data
        self._p += len(data)
        return len(data)

    def close(self):
        self._f.close()
        super().close()


class Pak:
    """The sounds and soundscripts in one map's pakfile; only the zip directory is read until a file is asked for."""

    def __init__(self, path):
        self.path, self.names = path, {}
        with self._zip() as z:
            for i in z.infolist():
                k = reader._pak_key(i).lower()
                if k.startswith("sound/") or SCRIPT.search(k):
                    self.names[k] = i

    def _zip(self):
        f = open(self.path, "rb")
        try:
            head = f.read(8 + 16 * 64)
            if len(head) < 8 + 16 * 64 or head[:4] != b"VBSP":
                raise ValueError("not a VBSP map")
            off, ln = struct.unpack_from("<ii", head, 8 + 16 * reader.LUMP_PAKFILE)
            return zipfile.ZipFile(io.BufferedReader(_Slice(f, off, ln)))
        except Exception:
            f.close()
            raise

    def get(self, key):
        i = self.names.get(key)
        if i is None:
            return None
        try:
            with self._zip() as z:
                return z.read(i)
        except (zipfile.BadZipFile, EOFError, OSError, ValueError, NotImplementedError):
            return None


class Sources:
    def __init__(self, roots=(), basegame=None):
        self.loose, self.scripts, bsps = {}, [], []
        for root in roots:
            for d, dirs, files in os.walk(root):
                dirs[:] = sorted(x for x in dirs if x != ".git")
                low = d.lower().replace("\\", "/") + "/"
                at = low.rfind("/sound/")
                for f in sorted(files):
                    p, lf = os.path.join(d, f), f.lower()
                    if lf.endswith(".bsp"):
                        bsps.append(p)
                    elif at >= 0 and lf.endswith(EXT):
                        self.loose.setdefault((low + lf)[at + len("/sound/"):], p)
                    elif SCRIPT.search(lf):
                        self.scripts.append(p)
        self.paks, self.unreadable = [], 0
        seen = set()
        for p in bsps:
            k = (os.path.basename(p).lower(), os.path.getsize(p))
            if k in seen:                       # the same map is often kept in several collections
                continue
            seen.add(k)
            try:
                pak = Pak(p)
            except (OSError, ValueError, struct.error, zipfile.BadZipFile):
                self.unreadable += 1
                continue
            if pak.names:
                self.paks.append((k[0][:-len(".bsp")], pak))
        self.game = vpk.BaseGame(basegame)
        self._scripts = None

    def _find(self, rel, maps):
        """(bytes, where) of `sound/<rel>`."""
        key = "sound/" + rel
        have = [(stem, pak) for stem, pak in self.paks if key in pak.names]
        have.sort(key=lambda x: not any(m and (m in x[0] or x[0] in m) for m in maps))   # a map that uses it first
        for _, pak in have:
            data = pak.get(key)
            if data:
                return data, "map"
        if rel in self.loose:
            with open(self.loose[rel], "rb") as f:
                return f.read(), "loose"
        try:
            data = self.game.get(key)
        except vpk.VpkError:
            data = None
        return (data, "game") if data else (None, "")

    def script(self, name):
        if self._scripts is None:
            self._scripts = {}
            texts = [pak.get(k) for _, pak in self.paks for k in pak.names if SCRIPT.search(k)]
            for p in self.scripts:
                with open(p, "rb") as f:
                    texts.append(f.read())
            for s in self.game.sets:
                for k in sorted(s.entries):
                    if k.startswith("scripts/") and SCRIPT.search(k):
                        try:
                            texts.append(s.get(k))
                        except OSError:
                            pass
            for t in texts:
                for k, v in waves((t or b"").decode("latin-1")).items():
                    self._scripts.setdefault(k, v)
        return self._scripts.get(name.lower(), "")

    def get(self, name, maps=()):
        """(path under sound/, bytes, where) or None."""
        rel = clean(name)
        if not rel:
            return None
        tries = [rel] if rel.endswith(EXT) else [rel + x for x in EXT]
        via = self.script(name) or self.script(rel) if not rel.endswith(EXT) else ""
        tries = [via] * bool(via) + tries
        # the engine takes the other format when the file itself is not there (TF2 ships its .wav voices as .mp3)
        tries += [os.path.splitext(r)[0] + x for r in tries for x in EXT if not r.endswith(x)]
        for r in dict.fromkeys(tries):
            data, where = self._find(r, maps)
            if data:
                return r, data, where
        return None


def playable(data):
    """False for a WAV in a codec browsers refuse (ADPCM)."""
    at = data.find(b"fmt ", 0, 4096) if data[:4] == b"RIFF" else -1
    if at < 0 or len(data) < at + 34:
        return True
    tag = struct.unpack_from("<H", data, at + 8)[0]
    if tag == 0xFFFE:
        tag = struct.unpack_from("<H", data, at + 32)[0] if len(data) >= at + 34 else 1
    return tag in _PLAYABLE


def _write(path, data, ffmpeg):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if ffmpeg and not playable(data):
        r = subprocess.run([ffmpeg, "-v", "error", "-i", "pipe:0", "-map", "0:a:0", "-c:a", "pcm_s16le", "-f", "wav", "pipe:1"],
                           input=data, capture_output=True)
        if r.returncode == 0 and len(r.stdout) > 44:
            # ffmpeg cannot seek back in a pipe, so the two sizes in the header are written here
            out = bytearray(r.stdout)
            struct.pack_into("<I", out, 4, len(out) - 8)
            d = out.find(b"data", 12)
            if d > 0:
                struct.pack_into("<I", out, d + 4, len(out) - d - 8)
            data = bytes(out)
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def extract(reports, out_dir, roots=(), basegame=None):
    """{found, missing: [names], where: {}, reports}."""
    if vpk._inside_repo(out_dir):
        raise ValueError("%s is inside a git checkout: original sounds stay out of git" % out_dir)
    want, n = wanted(reports)
    if not n:
        raise ValueError("no *.mappings.json under %s" % reports)
    src = Sources(roots, basegame)
    if not src.paks and not src.loose and not src.game:
        raise ValueError("no maps, sound folders or base-game archives found")
    index, missing, where, ffmpeg = {}, [], collections.Counter(), shutil.which("ffmpeg")
    for name in sorted(want):
        got = src.get(name, want[name])
        if got is None:
            missing.append(name)
            continue
        rel, data, how = got
        _write(os.path.join(out_dir, *rel.split("/")), data, ffmpeg)
        index[name] = rel
        where[how] += 1
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=0, sort_keys=True)
        f.write("\n")
    return {"found": len(index), "missing": missing, "where": dict(where), "reports": n, "maps_unreadable": src.unreadable}


def cmd(args):
    for r in args.root:
        if not os.path.isdir(r):
            print("mapsounds: no such folder: %s" % r, file=sys.stderr)
            return 2
    try:
        r = extract(args.reports, args.out, args.root, args.basegame)
    except ValueError as e:
        print("mapsounds: %s" % e, file=sys.stderr)
        return 2
    print(json.dumps(r) if args.json else "mapsounds: %d found (%s), %d missing%s" % (
        r["found"], ", ".join("%s %d" % x for x in sorted(r["where"].items())), len(r["missing"]),
        ": " + ", ".join(r["missing"][:20]) if r["missing"] else ""))
    return 0


def add_parser(sub):
    p = sub.add_parser("mapsounds", help="copy the original sounds that mapping reports name, for internal review (gsbsp/origsounds.py)")
    p.add_argument("reports", help="a folder of *.mappings.json")
    p.add_argument("--out", required=True, help="where to write them; refused inside a git checkout")
    p.add_argument("--root", action="append", default=[], help="a folder searched for source maps and loose sound/ folders; repeatable")
    p.add_argument("--basegame", help="the base-game archives; default $GS_BASEGAME or ~/mapsrc/basegame")
    p.add_argument("--json", action="store_true")
