"""
Rebuilds index.html (the Difficult Teams trainer guide) from the latest
Difficult Teams release.

Usage:  python tools/update_guide.py [--force] [--tag TAG]

  --force      rebuild even if the latest release was already built
  --tag TAG    build a specific release instead of the latest (e.g. --tag v2.0.6-1)

Needs: Python 3.8+, Git, and the Pillow package (pip install pillow).
Nothing is committed or pushed; review index.html and push it yourself.
"""
import base64, collections, datetime, io, json, re, subprocess, sys, urllib.request
from pathlib import Path

OWNER_REPO = "luigipeachbowser-ai/pokemonHnS-Difficult-Teams-2.0"
REPO_URL = f"https://github.com/{OWNER_REPO}.git"
API_LATEST = f"https://api.github.com/repos/{OWNER_REPO}/releases/latest"

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
CACHE = TOOLS / ".cache"
GIT_DIR = CACHE / "dt-repo"
STATE = TOOLS / "last_build.json"
TEMPLATE = TOOLS / "template.html"
OUTPUT = ROOT / "index.html"


def log(msg):
    print(msg, flush=True)


def http_get(url, accept=None):
    req = urllib.request.Request(url, headers={"User-Agent": "HnS-DT-Glossary-Updater"})
    if accept:
        req.add_header("Accept", accept)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def git(*args, check=True, capture=True, stdin=None):
    p = subprocess.run(["git", "-C", str(GIT_DIR), *args], input=stdin,
                       capture_output=capture, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{p.stderr}")
    return p.stdout


# ----------------------------------------------------------------- release info
def latest_release():
    """Latest release tag. Tries the GitHub API, then the releases page, then the repo's tags."""
    try:
        rel = json.loads(http_get(API_LATEST, "application/vnd.github+json"))
        asset = next((a for a in rel.get("assets", []) if a["name"] == "trainers_hns.party"), None)
        return {"tag": rel["tag_name"], "published": rel.get("published_at", "")[:10],
                "asset": asset["browser_download_url"] if asset else None}
    except Exception as ex:
        log(f"  (GitHub API unavailable: {ex}; trying the releases page)")
    tag = None
    try:
        req = urllib.request.Request(f"https://github.com/{OWNER_REPO}/releases/latest",
                                     headers={"User-Agent": "HnS-DT-Glossary-Updater"})
        with urllib.request.urlopen(req, timeout=60) as r:
            m = re.search(r"/releases/tag/([^/?#]+)$", r.geturl())
            tag = m.group(1) if m else None
    except Exception as ex:
        log(f"  (releases page unavailable: {ex}; using the newest version tag instead)")
    if not tag:
        out = subprocess.run(["git", "ls-remote", "--tags", REPO_URL], capture_output=True, text=True, check=True).stdout
        tags = {l.split("refs/tags/")[1].replace("^{}", "") for l in out.splitlines() if "refs/tags/" in l}
        verkey = lambda t: [int(x) for x in re.findall(r"\d+", t)]
        tag = max(tags, key=verkey)
    return {"tag": tag, "published": "",
            "asset": f"https://github.com/{OWNER_REPO}/releases/download/{tag}/trainers_hns.party"}


# ----------------------------------------------------------------- repo access
def prepare_repo(tag):
    CACHE.mkdir(parents=True, exist_ok=True)
    if not (GIT_DIR / ".git").exists():
        log("Downloading the Difficult Teams repository history (first run only, this can take a few minutes)...")
        subprocess.run(["git", "clone", "--filter=blob:none", "--no-checkout", REPO_URL, str(GIT_DIR)], check=True)
    else:
        log("Fetching repository updates...")
    git("fetch", "--force", "--tags", "origin", capture=True)
    commit = git("rev-parse", f"{tag}^{{commit}}").strip()
    return commit


def find_base(commit):
    """The upstream (vanilla Heart & Soul) commit most recently merged into this release."""
    out = git("log", "--merges", "--first-parent", "--format=%H %P%x09%s", commit)
    for line in out.splitlines():
        ids, _, subj = line.partition("\t")
        parts = ids.split()
        if len(parts) >= 3 and "upstream" in subj.lower():
            base = parts[2]
            return base, git("log", "-1", "--format=%h %s", base).strip()
    raise RuntimeError("Could not find the upstream Heart & Soul merge in the release's history.")


def checkout(commit, patterns):
    git("sparse-checkout", "set", "--no-cone", "--stdin", stdin="\n".join(patterns) + "\n")
    git("checkout", "--force", "--detach", commit)


# ----------------------------------------------------------------- parsing
def parse_party(txt):
    txt = re.sub(r"/\*.*?\*/", "", txt, flags=re.S)
    parts = re.split(r"^=== (TRAINER_[A-Z0-9_]+) ===\s*$", txt, flags=re.M)
    out, order = {}, []
    for tid, body in zip(parts[1::2], parts[2::2]):
        paras = [p.strip("\n") for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
        if not paras:
            continue
        hdr = {}
        for l in paras[0].splitlines():
            k, _, v = l.partition(":")
            hdr[k.strip()] = v.strip()
        mons = []
        for p in paras[1:]:
            lines = p.splitlines()
            first = lines[0].strip()
            m = {"item": None, "nick": None, "gender": None}
            if "@" in first:
                first, it = first.split("@", 1)
                m["item"] = it.strip()
                first = first.strip()
            g = re.search(r"\((M|F)\)\s*$", first)
            if g:
                m["gender"] = g.group(1)
                first = first[:g.start()].strip()
            n = re.match(r"^(.*)\((.+)\)$", first)
            if n:
                m["nick"] = n.group(1).strip()
                first = n.group(2).strip()
            m["species"] = first
            m["moves"] = []
            for l in lines[1:]:
                l = l.strip()
                if l.startswith("-"):
                    m["moves"].append(l[1:].strip())
                elif l.endswith(" Nature"):
                    m["nature"] = l[:-7]
                else:
                    k, _, v = l.partition(":")
                    m[k.strip().lower()] = v.strip()
            try:
                m["level"] = int(m.get("level"))
            except (TypeError, ValueError):
                pass
            mons.append(m)
        out[tid] = {"id": tid, "hdr": hdr, "mons": mons}
        order.append(tid)
    return out, order


def read(path):
    return Path(path).read_text(encoding="utf-8", errors="replace")


def pretty_map(m):
    m = re.sub(r"_hns$", "", m)
    segs = [re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", s)
            for s in m.split("_")]
    return " · ".join(segs)


def trainer_class(c):
    c = re.sub(r"\s*Hns$", "", c)
    return "Pkmn Trainer" if c.startswith("Pkmn Trainer") else c



# ----------------------------------------------------------------- species types
TYPE_NAMES = None


def _preprocess(text, defs):
    """Keep only the lines the game is built with for P_UPDATED_TYPES-style checks."""
    out, stack = [], []          # stack of (this_branch_active, any_branch_taken)
    active = lambda: all(a for a, _ in stack)
    for line in text.splitlines():
        st = line.strip()
        m = re.match(r"#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)", st)
        if m:
            kw, cond = m.group(1), m.group(2).strip()
            if kw in ("if", "ifdef", "ifndef"):
                v = _eval_cond(cond, defs) if kw == "if" else True
                stack.append((v, v))
            elif kw == "elif" and stack:
                taken = stack[-1][1]
                v = (not taken) and _eval_cond(cond, defs)
                stack[-1] = (v, taken or v)
            elif kw == "else" and stack:
                stack[-1] = (not stack[-1][1], True)
            elif kw == "endif" and stack:
                stack.pop()
            continue
        if active():
            out.append(line)
    return "\n".join(out)


def _eval_cond(cond, defs):
    m = re.fullmatch(r"\(?\s*(P_UPDATED_\w+)\s*(>=|>|<=|<|==)\s*GEN_(\d+)\s*\)?", cond)
    if not m:
        return True                       # family / feature switches: assume enabled
    lhs = defs.get(m.group(1), 99)
    rhs = int(m.group(3))
    return {">=": lhs >= rhs, ">": lhs > rhs, "<=": lhs <= rhs, "<": lhs < rhs, "==": lhs == rhs}[m.group(2)]


def _resolve_types(expr, macros, defs, depth=0):
    """Turn a .types expression into a list of type names."""
    expr = expr.strip()
    for _ in range(10):
        # ternaries like (P_UPDATED_TYPES >= GEN_2 ? TYPE_STEEL : TYPE_ELECTRIC)
        new = re.sub(r"\(\s*(P_UPDATED_\w+\s*(?:>=|>|<=|<|==)\s*GEN_\d+)\s*\?\s*(\w+)\s*:\s*(\w+)\s*\)",
                     lambda m: m.group(2) if _eval_cond(m.group(1), defs) else m.group(3), expr)
        new = re.sub(r"\b([A-Z][A-Z0-9_]*)\b(?!\s*\()",
                     lambda m: macros[m.group(1)] if m.group(1) in macros and not m.group(1).startswith("TYPE_") else m.group(1),
                     new)
        if new == expr:
            break
        expr = new
    types = re.findall(r"TYPE_([A-Z]+)", expr)
    out = []
    for t in types:
        if t.title() not in out:
            out.append(t.title())
    return out


def species_types_and_icons(R):
    cfg = ""
    for f in (R / "include/config").glob("*.h"):
        cfg += read(f) + "\n"
    latest = re.search(r"#define\s+GEN_LATEST\s+GEN_(\d+)", cfg)
    latest = int(latest.group(1)) if latest else 9
    defs = {}
    for name, val in re.findall(r"#define\s+(P_UPDATED_\w+)\s+(\w+)", cfg):
        g = re.fullmatch(r"GEN_(\d+)", val)
        defs[name] = latest if val == "GEN_LATEST" else (int(g.group(1)) if g else 99)
    info = {}
    for f in sorted((R / "src/data/pokemon/species_info").glob("gen_*_families.h")):
        text = _preprocess(read(f).replace("\\\n", " "), defs)
        macros, fmacros = {}, {}
        for m in re.finditer(r"^\s*#define\s+(\w+)\(([^)]*)\)\s*(.*)$", text, flags=re.M):
            fmacros[m.group(1)] = ([a.strip() for a in m.group(2).split(",")], m.group(3))
        for m in re.finditer(r"^\s*#define\s+(\w+)(?!\()\s+(.*)$", text, flags=re.M):
            macros.setdefault(m.group(1), m.group(2).strip())
        parts = re.split(r"\[(SPECIES_[A-Z0-9_]+)\]\s*=", text)
        for sp_, body in zip(parts[1::2], parts[2::2]):
            body = body.split("\n    [SPECIES_")[0]
            seen, scan = set(), body
            for _ in range(4):                                 # species built from (nested) macros, e.g. Unown, Floette
                nxt = ""
                for call in re.finditer(r"\b(\w+)\(([^()]*)\)", scan):
                    name = call.group(1)
                    if name not in fmacros or name in seen:
                        continue
                    seen.add(name)
                    params, mbody = fmacros[name]
                    args = [a.strip() for a in call.group(2).split(",")]
                    for prm, arg in zip(params, args):
                        mbody = re.sub(r"\b%s\b" % re.escape(prm), arg, mbody)
                    nxt += "\n" + mbody.replace("##", "")
                if not nxt:
                    break
                body += nxt
                scan = nxt
            ty = re.search(r"\.types\s*=\s*(MON_TYPES\(([^)]*)\)|\{[^}]*\}|[A-Z0-9_]+)", body)
            ic = re.search(r"\.iconSprite\s*=\s*(gMonIcon_\w+)", body)
            info[sp_] = {"types": _resolve_types(ty.group(1), macros, defs) if ty else [],
                         "icon": ic.group(1) if ic else None}
    return info


# ----------------------------------------------------------------- build
def build(release, commit, base, base_info):
    R = GIT_DIR
    log("Reading trainer data...")
    dt_txt = None
    if release["asset"]:
        try:
            dt_txt = http_get(release["asset"]).decode("utf-8", errors="replace")
        except Exception as ex:
            log(f"  (release file unavailable: {ex}; using the release's source instead)")
    if not dt_txt:
        dt_txt = git("show", f"{commit}:src/data/trainers_hns.party")
    base_txt = git("show", f"{base}:src/data/trainers_hns.party")
    dt, dt_order = parse_party(dt_txt)
    vb, _ = parse_party(base_txt)

    log("Reading map scripts, species data and rematch tables...")
    checkout(commit, ["/data/maps/*_hns/scripts.inc", "/data/maps/*_hns/*.pory", "/data/scripts/",
                      "/src/*.c", "/src/data/pokemon/species_info/", "/src/data/graphics/pokemon.h",
                      "/include/config/"])

    # where each trainer is fought, and under which script label
    loc = collections.defaultdict(list)
    labels = collections.defaultdict(list)
    for f in list((R / "data/maps").glob("*/scripts.inc")) + list((R / "data/maps").glob("*/*.pory")):
        mp = f.parent.name
        lab = None
        for line in read(f).splitlines():
            mm = re.match(r"^(\w+)::", line)
            if mm:
                lab = mm.group(1)
            for t in re.findall(r"TRAINER_[A-Z0-9_]+_HNS", line):
                if mp not in loc[t]:
                    loc[t].append(mp)
                if f.name == "scripts.inc":
                    labels[t].append(lab or "")
    other = collections.defaultdict(set)
    for f in list((R / "data/scripts").rglob("*")) + list((R / "src").glob("*.c")):
        if f.is_file():
            for t in set(re.findall(r"TRAINER_[A-Z0-9_]+_HNS", read(f))):
                other[t].add(f.name)

    # phone rematch tiers
    phone = {}
    bs = read(R / "src/battle_setup.c")
    i = bs.find("#if IS_HNS")
    if i >= 0:
        for row in re.findall(r"REMATCH\(([^)]*)\)", bs[i:i + 20000]):
            p = [x.strip() for x in row.split(",")][:-1]
            for n, t in enumerate(dict.fromkeys(p)):
                if n:
                    phone[t] = (p[0], n)
    first_of_phone = {p[0] for p in phone.values()}

    # species -> types + icon
    info = species_types_and_icons(R)
    gfx = dict(re.findall(r'(gMonIcon_\w+)\[\]\s*=\s*INCBIN_U8\(\s*"([^"]+)"\)', read(R / "src/data/graphics/pokemon.h")))
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    by_norm = {norm(k[8:]): k for k in info}
    manual = {"tauros-paldea-blaze": "SPECIES_TAUROS_PALDEA_BLAZE", "tauros-paldea-combat": "SPECIES_TAUROS_PALDEA_COMBAT",
              "tauros-paldea-aqua": "SPECIES_TAUROS_PALDEA_AQUA", "sirfetch’d": "SPECIES_SIRFETCHD",
              "castform": "SPECIES_CASTFORM_NORMAL", "dudunsparce": "SPECIES_DUDUNSPARCE_TWO_SEGMENT"}
    names = sorted({m["species"] for t in list(dt.values()) + list(vb.values()) for m in t["mons"]})
    species = {}
    for n in names:
        k = manual.get(n.lower()) or by_norm.get(norm(n)) or by_norm.get(norm(n) + "normal")
        if not k or k not in info:
            log(f"  warning: no species data found for '{n}' (shown without icon/types)")
            species[n] = {"types": [], "icon": None}
            continue
        p = gfx.get(info[k]["icon"])
        icon = p.replace(".4bpp", ".png") if p else f"graphics/pokemon/{norm(n)}/icon.png"
        species[n] = {"types": info[k]["types"], "icon": icon}

    log("Reading party icons...")
    icon_paths = sorted({"/" + v["icon"] for v in species.values() if v["icon"]})
    checkout(commit, icon_paths)
    from PIL import Image
    icons = {}
    for n, v in species.items():
        f = R / v["icon"] if v["icon"] else None
        if not f or not f.exists():
            continue
        im = Image.open(f)
        frame = im.crop((0, 0, 32, 32))
        rgba = frame.convert("RGBA")
        if im.mode == "P":
            idx = frame.load()
            px = rgba.load()
            for y in range(32):
                for x in range(32):
                    if idx[x, y] == 0:
                        px[x, y] = (0, 0, 0, 0)
        b = io.BytesIO()
        rgba.save(b, "PNG")
        icons[n] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()

    log("Comparing teams...")

    def key(m):
        return (m["species"], m.get("level"), tuple(m["moves"]), m["item"], m.get("ability"), m.get("nature"))

    def full(m):
        x = species.get(m["species"], {})
        return dict(sp=m["species"], nick=m["nick"], lv=m.get("level"), item=m["item"], ab=m.get("ability"),
                    nat=m.get("nature"), mv=m["moves"], iv=m.get("ivs"), ev=m.get("evs"), ty=x.get("types", []),
                    tera=m.get("tera type"))

    def category(tid):
        t, b = dt[tid], vb.get(tid)
        if b is None:
            return "new"
        if sorted(m["species"] for m in b["mons"]) != sorted(m["species"] for m in t["mons"]):
            return "overhauled"
        if [key(m) for m in b["mons"]] != [key(m) for m in t["mons"]] or b["hdr"] != t["hdr"]:
            return "retuned"
        return "ivs" if json.dumps(b) != json.dumps(t) else "same"

    def stage(tid):
        labs = labels.get(tid, [])
        if "POSTOBC" in tid or any("PostOBC" in l for l in labs):
            return "post", []
        if tid in phone:
            return "rematch", [f"Phone rematch #{phone[tid][1]} (after the first battle, call them back for a rematch)"]
        re_l = [l for l in labs if "Rematch" in l and "EventScript_Rematch" not in l]
        oth = [l for l in labs if "Rematch" not in l]
        if re.match(r"TRAINER_RIVAL_[A-Z]+_7_HNS", tid):
            return "rematch", ["Daily rematch at the Indigo Plateau Pokémon Center"]
        if re_l and not oth:
            return "rematch", ["Rematch before Sinjoh Ruins"]
        notes = []
        if re_l and oth:
            notes.append("First battle. The same team is reused for rematches at the Saffron Fighting Dojo until Sinjoh Ruins")
        if tid == "TRAINER_RED_HNS":
            notes.append("First battle. The same team is reused for rematches until Sinjoh Ruins")
        if tid in first_of_phone:
            notes.append("Can be rematched by phone later (see the phone rematch cards)")
        return "first", notes

    def series_key(tid, name):
        """Same key for every battle against the same trainer (first battles, rematches, post-Sinjoh)."""
        k = re.sub(r"^TRAINER_|_HNS$", "", tid)
        k = k.replace("_POSTOBC", "")
        k = re.sub(r"^RIVAL_(CHIKORITA|CYNDAQUIL|TOTODILE)_\d+$", "RIVAL", k)
        k = re.sub(r"^CHAMPION", "", k)
        k = re.sub(r"_ROUTE39(_STRONG)?$", "", k)
        k = re.sub(r"(_\d+)+$", "", k)
        return k + "|" + name.lower()

    out, unplaced = [], []
    for tid in dt_order:
        cat = category(tid)
        st, notes = stage(tid)
        changed = cat in ("overhauled", "retuned", "new")
        keep = changed or (st in ("rematch", "post") and bool(loc.get(tid))) or tid in phone
        if not keep and not loc.get(tid):
            continue
        r = dt[tid]
        h = r["hdr"]
        mons = [full(m) for m in r["mons"]]
        base_mons = [full(m) for m in vb[tid]["mons"]] if tid in vb else []
        locs = [pretty_map(x) for x in loc.get(tid, [])]
        if tid in phone and not locs:
            locs = [pretty_map(x) for x in loc.get(phone[tid][0], [])]
        if not locs and any("frontier" in o for o in other.get(tid, ())):
            locs = ["Battle Frontier (Frontier Brain)"]
        lv = [m["lv"] for m in mons if isinstance(m["lv"], int)]
        nm = h.get("Name", "")
        nm = nm.title() if nm.isupper() else nm
        nm = {"Ltsurge": "Lt. Surge"}.get(nm, nm)
        e = dict(id=tid, name=nm, cls=trainer_class(h.get("Class", "")),
                 cat=cat if changed else "same", stage=st, notes=notes, dbl=h.get("Double Battle") == "Yes",
                 items=h.get("Items"), locs=locs, mons=mons, base=base_mons,
                 maxlv=max(lv) if lv else 0, avglv=round(sum(lv) / len(lv), 1) if lv else 0, keep=keep,
                 phone_tier=phone[tid][1] if tid in phone else 0)
        e["series"] = series_key(phone[tid][0] if tid in phone else tid, e["name"])
        c = e["cls"].lower()
        e["boss"] = any(k in c for k in ["leader", "elite", "champion", "rival", "admin", "kimono", "mystery", "pkmn trainer"])
        if locs:
            out.append(e)
        elif keep:
            unplaced.append(e)
    out.sort(key=lambda e: (e["maxlv"], e["avglv"], e["locs"][0]))

    # one card with tabs for teams that depend on your starter / gym order / badges
    pick = {"Chikorita": "Totodile", "Cyndaquil": "Chikorita", "Totodile": "Cyndaquil"}

    def variant_key(e):
        m = re.match(r"TRAINER_RIVAL_(CHIKORITA|CYNDAQUIL|TOTODILE)_(\d+)_HNS", e["id"])
        if m:
            st_ = m.group(1).title()
            return "RIVAL" + m.group(2), f"Rival took {st_} (you picked {pick[st_]})", list(pick).index(st_)
        m = re.match(r"TRAINER_(CHUCK|JASMINE|PRYCE)_1(?:_(\d))?_HNS", e["id"])
        if m:
            n = int(m.group(2) or 1)
            return m.group(1), ["If this is the first", "If this is the second", "If this is the third"][n - 1] + \
                " of the Cianwood / Olivine / Mahogany gyms you beat", n
        if e["id"] in ("TRAINER_WILL_ROUTE39_HNS", "TRAINER_WILL_ROUTE39_STRONG_HNS"):
            s = "STRONG" in e["id"]
            return "WILL39", ("If you have 5+ badges" if s else "If you have fewer than 5 badges"), int(s)
        return None

    merged, groups = [], {}
    for e in out:
        k = variant_key(e)
        if k:
            g, label, o = k
            if e["id"].startswith("TRAINER_RIVAL_"):
                e["name"], e["cls"] = "Silver", "Rival"
            v = dict(label=label, o=o, mons=e["mons"], base=e["base"], cat=e["cat"], maxlv=e["maxlv"])
            if g in groups:
                groups[g]["variants"].append(v)
                continue
            e["variants"] = [v]
            groups[g] = e
        merged.append(e)
    for G in groups.values():
        G["variants"].sort(key=lambda v: v["o"])
        lvs = [v["maxlv"] for v in G["variants"]]
        G["lvrange"] = f"{min(lvs)}–{max(lvs)}" if min(lvs) != max(lvs) else None
        if all(v["cat"] == "same" for v in G["variants"]):
            G["cat"] = "same"

    # ---- link every battle against the same trainer, and order them first -> rematch -> post-Sinjoh
    rank = {"first": 0, "rematch": 1, "post": 2}
    by_series = collections.defaultdict(list)
    for e in merged:
        by_series[e["series"]].append(e)
    linked = set()
    for key, grp in by_series.items():
        kept = [e for e in grp if e["keep"]]
        if not kept or len(grp) < 2:
            continue
        if any(e["stage"] != "first" for e in grp) or all(e["boss"] for e in grp):
            linked.add(key)
    merged = [e for e in merged if e["keep"] or e["series"] in linked]
    for e in merged:
        if not e["keep"]:
            e["cat"] = "same"          # unchanged first battle, listed so the trainer's battles are complete
    for i, e in enumerate(merged):
        e["sortkey"] = [e["maxlv"], e["avglv"], i]
    by_series = collections.defaultdict(list)
    for e in merged:
        by_series[e["series"]].append(e)
    for key, grp in by_series.items():
        grp.sort(key=lambda e: (rank[e["stage"]], e["phone_tier"], e["sortkey"]))
        if key not in linked:
            continue
        prev = None
        for e in grp:              # a later battle never comes before an earlier one
            if prev and e["sortkey"] <= prev:
                e["sortkey"] = [prev[0], prev[1], prev[2] + 0.001]
            prev = e["sortkey"]
        series = []
        for e in grp:
            label = {"first": "First battle", "rematch": "Rematch", "post": "Post-Sinjoh Ruins"}[e["stage"]]
            if e["phone_tier"]:
                label = f"Phone rematch #{e['phone_tier']}"
            series.append({"id": e["id"], "label": label, "lv": e.get("lvrange") or e["maxlv"],
                           "loc": e["locs"][0] if e["locs"] else ""})
        for e in grp:
            e["series_links"] = series
    merged.sort(key=lambda e: e["sortkey"])
    for e in merged:
        e["bandlv"] = e["sortkey"][0]
        for k in ("sortkey", "keep", "series", "phone_tier"):
            e.pop(k, None)
    for e in unplaced:
        for k in ("keep", "series", "phone_tier"):
            e.pop(k, None)

    data = {"trainers": merged, "unplaced": unplaced}
    html = read(TEMPLATE)
    html = (html.replace("__DATA__", json.dumps(data, ensure_ascii=False))
                .replace("__ICONS__", json.dumps(icons))
                .replace("__DTVER__", release["tag"])
                .replace("__BASEINFO__", f"(upstream commit {base_info})")
                .replace("__BUILT__", datetime.date.today().isoformat()))
    OUTPUT.write_text(html, encoding="utf-8")
    changed_n = sum(1 for e in merged if e.get("cat") != "same")
    return len(merged), changed_n


def main():
    force = "--force" in sys.argv
    log("Checking the latest Difficult Teams release...")
    if "--tag" in sys.argv:
        tag = sys.argv[sys.argv.index("--tag") + 1]
        rel = {"tag": tag, "published": "",
               "asset": f"https://github.com/{OWNER_REPO}/releases/download/{tag}/trainers_hns.party"}
        force = True
    else:
        rel = latest_release()
    log(f"  Latest release: {rel['tag']}" + (f" ({rel['published']})" if rel["published"] else ""))
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    if state.get("tag") == rel["tag"] and OUTPUT.exists() and not force:
        log(f"index.html is already built from {rel['tag']}. Nothing to do.")
        log("(Run with --force to rebuild anyway.)")
        return 0
    if state.get("tag"):
        log(f"  Previously built from: {state['tag']}")
    commit = prepare_repo(rel["tag"])
    base, base_info = find_base(commit)
    log(f"  Vanilla Heart & Soul base: {base_info}")
    total, changed_n = build(rel, commit, base, base_info)
    STATE.write_text(json.dumps({"tag": rel["tag"], "commit": commit, "base": base, "base_info": base_info,
                                 "built": datetime.datetime.now().isoformat(timespec="seconds")}, indent=2),
                     encoding="utf-8")
    log("")
    log(f"Done. index.html rebuilt from {rel['tag']}: {total} battles listed, {changed_n} with changed teams.")
    log("Open index.html to check it, then commit and push it to update the GitHub Pages site.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as ex:
        log(f"\nERROR: {ex}")
        sys.exit(1)
