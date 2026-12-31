"""`regen`: a map's shipped output rebuilt from its store entry and the rules, nothing else.

The same passes as `importer.ship`, but every table is read through the four rule tiers
(`rules.py`), every lookup is recorded, and a coverage report is written beside the manifest.
A class, texture, model or sound no tier names takes a fallback and is listed, never dropped.
"""

import contextlib
import json
import os
import sys

from . import barriers, classes, climate, controlpoints, coverage, docboxes, environment, licence, loose, mapcfg, mappings_db, mapreport, mesh, movers, origtex, pbrmap, phy, phys, propfit, ramps, reader, rules, scripts, standins, store, units


def _json(path):
    with open(path) as f:
        return json.load(f)


def resolve(spec, root):
    """(source.bsp path, credit dict, name, sha256) of a store entry named by hash prefix or `<game>/<name>`."""
    ipath = os.path.join(root, "index.json")
    index = _json(ipath) if os.path.isfile(ipath) else {}
    name = spec.split("/", 1)[-1]
    h = index.get(spec)
    if h is None:
        hs = sorted({v for v in index.values() if v.startswith(spec)} or
                    {d for d in os.listdir(root) if d.startswith(spec) and os.path.isdir(os.path.join(root, d))}) if os.path.isdir(root) else []
        if len(hs) != 1:
            raise ValueError("%r names %d store entries in %s" % (spec, len(hs), root))
        h = hs[0]
        name = next((k.split("/", 1)[-1] for k, v in index.items() if v == h), h[:12])
    d = os.path.join(root, h)
    cp = os.path.join(d, "credit.json")
    credit = _json(cp) if os.path.isfile(cp) else {}
    return os.path.join(d, "source.bsp"), credit, name.split("~")[0], h


@contextlib.contextmanager
def applied(rs):
    """The converter's class decisions read through the rules for the length of one regen."""
    orig = classes.treatment
    classes.treatment = rs.treatment
    try:
        yield
    finally:
        classes.treatment = orig


def build(path, name, sha, credit, out, rs, scale=units.VISUAL, y0=0.0, cat=None, pbr_store=None, model_store=None, crop=None, orig_textures=False, orig_max_side=0,
          overlays=False, detail=False, orig_models=False, orig_content=(), sky_detail=True, tier_manifest=None):
    """Write the map at `out` (prefix); returns (manifest, coverage report, problems)."""
    with open(path, "rb") as f:
        bsp = reader.Bsp(path, data=f.read()).load()
    with applied(rs):
        m = mesh.build(bsp, tmap=rs.textures_view(), scale=scale, y0=y0, crop=crop, materials=rs.materials_view(),
                       overlays=overlays, detail=detail, sky_detail=sky_detail, terrain_alpha=orig_textures)
        report = classes.report(bsp)
        links = movers.links(bsp)
        ents = movers.generic(bsp)
        for e in ents:
            _t, _m, how, tier = rs.klass(e["classname"])
            e["component"] = rs.component(e["classname"])
            e["rule"] = tier if how != "fallback" else "fallback"
        every = movers.movers(bsp, scale, y0)
        # a mover the source gave no brush model (a door that is a .mdl prop) has nothing to animate
        drawn = {s.model for s in m.surfaces} | {h["model"] for h in m.hulls}
        # a prop_door_rotating is kept though it has no brush: GSMapDoorStandIn draws and swings it
        built = [r for r in every if r.get("model") in drawn or r["classname"] == "prop_door_rotating"]
        bare = [{k: r.get(k) for k in ("classname", "targetname", "entity", "model_path", "origin")}
                for r in every if r not in built]
        extra = {"movers": built, "movers_without_geometry": bare, "volumes": movers.volumes(bsp, scale, y0),
                 "destinations": movers.destinations(bsp, scale, y0), "spawns": movers.spawns(bsp, scale, y0), "pickups": movers.pickups(bsp, scale, y0), "entity_report": report,
                 "links": links, "entities": ents, "breakables": mesh.breakables(bsp, m),
                 "environment": environment.apply_overrides(environment.environment(bsp, scale, y0), rs.environment_overrides()), "sounds": environment.sounds(bsp, scale, y0),
                 "settings": mapcfg.defaults(store.commands(bsp.entities)),
                 "scripts": scripts.analyse(bsp.entities), "roles": rs.roles_for(bsp.entities)}
    cps = controlpoints.points(bsp, scale=scale, y0=y0)
    if cps:
        extra["control_points"] = cps
    bars = barriers.barriers(bsp, scale, y0)
    if bars:
        extra["barriers"] = bars
    keep = mesh.crop_keep(crop)
    if keep is not None:
        extra = _cropped(extra, keep)
    # Placed before the mesh is written: a staircase prop's ramp is a hull in the .bin (gsbsp.ramps).
    packed = standins._models_measure(bsp)
    shaped = standins.shape_matches(bsp, None, table=rs.models_view(), packed=packed)
    props = standins.placements(bsp, None, table=rs.models_view(), scale=scale, y0=y0, shaped=shaped, packed=packed,
                               built={r["entity"] for r in built})
    if keep is not None:
        props = [p for p in props if keep(p["at"])]
    outdir = os.path.dirname(os.path.abspath(out))
    orig = None
    if orig_models:
        # the map's own models in place of the stand-ins (internal `_orig` packs only); placed at their origins
        # until loose.mark has matched them, then `settle`d
        from . import origmodels, vpk
        src = origmodels.Sources(bsp.read_pak([], only=(".mdl", ".vvd", ".vtx", ".vmt", ".vtf")), orig_content, vpk.BaseGame())
        records, rows, info = origmodels.place(bsp, src, outdir, scale, y0)
        if keep is not None:
            records = [r for r in records if keep(r["at"])]
        props = origmodels.merge(props, records)
        orig = (rows, info)
    sky = mesh.skybox_of(bsp)
    if sky is not None:
        props = standins.sky_room(bsp, sky[2], props, rs.used["models"], scale, y0,
                                  moved=(m.sky["camera"], m.sky["scale"]) if m.sky and m.sky.get("scale") else None)
    stairs(props, m)
    big_models(bsp, props, m, packed, rs, scale, y0, sky, keep)
    mesh.pinned_over_card(m.surfaces, rs.pinned, rs.texture)
    doc = mesh.write(m, out, credit=credit, name=name, extra=extra)
    from . import importer
    from . import models as _models
    placed_mdl = importer.placed_models(bsp)
    skins = _models.skin_materials(bsp.read_pak([], only=(".mdl", ".vvd", ".vtx", ".vmt")), placed_mdl)
    if tier_manifest:
        skins = sorted(set(skins) | {t["material"] for t in _json(tier_manifest).get("surfaces", []) if t.get("material")})
    # a skin the map's own texture rules name is already mapped there; the nearest-photo lookup would call it flat
    skins = [k for k in skins if not any(t.textures.lookup(k) for t in rs.tiers)]
    doc["props"] = props        # the generated blocks among them are credited and shipped from here
    licence.annotate(doc, outdir, table=rs.free_table(), models=placed_mdl, skins=skins, pinned=rs.pinned,
                     free_models=rs.models_view(), free_sounds=rs.sounds_view(), shaped=shaped,
                     pbr_store=os.path.abspath(pbr_store or os.path.join(outdir, os.pardir, "pbr-library")),
                     model_store=os.path.abspath(model_store or os.path.join(outdir, os.pardir, "model-library")))
    if orig_textures:
        from . import origtex
        origtex.ship(doc, bsp, outdir, max_side=orig_max_side, content=orig_content)
    doc["props"] = props
    loose.mark(doc["props"], bsp.entities, scale, y0)
    phys.mark(doc["props"], bsp.entities, scale, y0, phys.clear_points(doc))
    # after the matching by position above, before the indexes below are written; an internal original keeps its own size
    if not orig_models:
        propfit.tile(doc["props"], standins.standin_dims)
        propfit.mark_stretch(doc["props"], standins.standin_dims)
    loose.hold(doc["breakables"], doc["props"], lambda mi: _model_box(bsp, mi), scale, y0)
    if orig is not None:
        from . import origmodels
        doc["original_models"] = orig[1]
        old = doc.get("licence", {}).get("model_store")
        origmodels.ship_licence(doc, orig[0], outdir, os.path.join(outdir, old) if old else None)
        origmodels.settle(doc["props"])
    problems = licence.check(doc)
    # The starter per-map config: every map gets one, from the commands its entities send, commented out.
    mapcfg.write_suggestion(os.path.join(outdir, "gs_map", "map"), name.lower(), store.commands(bsp.entities))
    rep = coverage.build(rs, bsp, doc, links, name, sha, cat)
    rep["prop_fit"] = dict(standins.FIT_STATS)
    doc["environment"]["climate"] = climate.detect(doc, name)
    mesh.dump_manifest(doc, out + ".json")
    store.ship_document(bsp.d, out, os.path.join(os.path.dirname(path), "doc.json"))
    with open(os.path.join(outdir, "CREDITS.md"), "w") as f:
        f.write(licence.credits_markdown(doc))
    with open(os.path.join(outdir, "credits.json"), "w") as f:
        json.dump({"map": {k: doc.get("credit", {}).get(k, "") for k in ("author", "page", "licence")}, "works": licence.credits_list(doc)}, f, indent=1)
        f.write("\n")
    gone = licence.prune_textures(outdir)
    if gone:
        print("  textures: removed %d of the converter's images nothing names any more: %s" % (len(gone), " ".join(gone)), file=sys.stderr)
    return doc, rep, problems


def stairs(props, m):
    """Ramp hulls for the staircase props (gsbsp.ramps.add_ramp_hulls), and a note in the manifest for each whose top
    meets no world brush: stairs that stop short of the wall or ledge they climb to."""
    boxes = [([min(p[i] for p in h["points"]) for i in range(3)], [max(p[i] for p in h["points"]) for i in range(3)])
             for h in m.hulls if h["kind"] == "solid" and h["model"] == 0]
    for rec, pts in ramps.add_ramp_hulls(props, m.hulls):
        gap = ramps.landing_gap(pts, boxes)
        if gap is None or gap > 0.02:
            note = "staircase %s at %s %s" % (rec.get("model", ""), [round(v, 2) for v in rec["at"]],
                                             "leads to nothing within 4 m" if gap is None else "stops %.2f m short of its landing" % gap)
            m.notes.append(note)
            print("  STAIRS: " + note, file=sys.stderr)


def big_models(bsp, props, m, packed, rs, scale, y0, sky, keep=None):
    """The solid packed models no stand-in or block fits, from their own collision (gsbsp.phy), and a note for each."""
    table = rs.textures_view()

    def surface(material, colour):
        s = mesh.Surface(0, None, "prop_static", "", reader.clean_material(material))
        hit = table.lookup(docboxes.classify_material(material))
        if hit is not None and hit[0] != "invisible":
            s.generic, s.tint = hit[0], (list(hit[1]) if hit[1] else None)
        s.colour = [round(c, 4) for c in colour[:3]] if colour else None
        return s

    def left_out(model):
        return standins.is_skybox(model) or standins.is_detail(model)

    room = None
    if sky is not None:
        lo, hi = sky[2]
        a, b = reader.to_metres(lo, scale), reader.to_metres(hi, scale)
        room = [min(a[i], b[i]) for i in range(3)], [max(a[i], b[i]) for i in range(3)]

    def stands(at):
        at_abs = (at[0], at[1] + y0, at[2])
        if room is not None and all(room[0][i] <= at_abs[i] <= room[1][i] for i in range(3)):
            return False        # the sky room is scenery (standins.sky_room)
        return keep is None or keep(at)

    for model, (count, hulls) in sorted(phy.add_lost_models(bsp, props, m, packed, surface, scale, y0,
                                                           skip=left_out, keep=stands).items()):
        m.notes.append("%s x%d has no stand-in: %s" % (model, count, "%d collision pieces drawn" % hulls if hulls else "drawn as a thin block"))


def _model_box(bsp, model):
    """A brush model's (mins, maxs) in source units where it stands: its entity's origin added (an origin brush makes the model's own bounds relative)."""
    owner = next((e for e in bsp.entities if e.get("model") == "*%d" % model), None)
    if owner is None:
        return None
    lo, hi = bsp.model_bounds(model)
    o = reader.entity_vec(owner)
    return [lo[i] + o[i] for i in range(3)], [hi[i] + o[i] for i in range(3)]


def _point(rec):
    """Where a converter record stands (metres), or None when it names no place."""
    for k in ("at", "origin", "position"):
        v = rec.get(k) if isinstance(rec, dict) else None
        if isinstance(v, (list, tuple)) and len(v) == 3:
            return v
    if isinstance(rec, dict) and rec.get("mins") and rec.get("maxs"):
        return [(a + b) / 2 for a, b in zip(rec["mins"], rec["maxs"])]
    return None


def _cropped(extra, keep):
    """`extra`'s record lists with the ones standing outside the crop removed; records that name no place stay."""
    out = dict(extra)
    for k in ("movers", "movers_without_geometry", "spawns", "pickups"):
        out[k] = [r for r in extra[k] if _point(r) is None or keep(_point(r))]
    return out


def addon_dirs(args):
    """The addon tiers: the PBR library tier first (unless --no-pbr or no library here), then the given ones."""
    out = list(args.addon_rules or ())
    if not getattr(args, "no_pbr", False) and os.path.isfile(os.path.join(pbrmap.OUT_DIR, "textures.tsv")) \
            and os.path.isfile(os.path.join(pbrmap.library_root(), "manifest.tsv")):
        out.insert(0, pbrmap.OUT_DIR)
    return out


def _crop(text):
    return [float(v) for v in text.split(",")] if text else None


def cmd(args):
    root = args.root or store.default_root()
    pbrmap.ENABLED = not getattr(args, "no_pbr", False)
    standins.PICKS_ON = not getattr(args, "no_models", False) and os.path.isfile(standins.PICKS)
    standins.set_no_omit(getattr(args, "no_omit", False))
    try:
        path, credit, name, sha = resolve(args.entry, root)
        game = getattr(args, "mappings_game", None) or mappings_db.game_of(args.out)
        rs = rules.RuleSet.build(addon=addon_dirs(args), game=args.game_rules, map_rules=args.map_rules,
                                 mappings_db=getattr(args, "mappings_db", None), mappings_game=game,
                                 mappings_maps=(args.name or name, os.path.basename(os.path.dirname(os.path.abspath(args.out)))))
    except (ValueError, OSError) as e:
        print("regen: %s" % e, file=sys.stderr)
        return 2
    if not os.path.isfile(path):
        print("regen: no source.bsp for %s" % args.entry, file=sys.stderr)
        return 2
    if not credit.get("author") or not credit.get("page"):
        print("regen: %s has no author and page in its credit.json; a map ships with both" % args.entry, file=sys.stderr)
        return 2
    out = args.out
    for flag in ("orig_textures", "orig_models"):
        if getattr(args, flag, False) and not origtex.is_orig_name(args.name or name):
            print("regen: --%s is for an internal `%s` pack only (name it <map>%s)" % (flag.replace("_", "-"), origtex.MARK, origtex.MARK), file=sys.stderr)
            return 2
    if getattr(args, "orig_content", None) and not getattr(args, "orig_models", False):
        print("regen: --orig-content needs --orig-models", file=sys.stderr)
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    cpath = args.baseline or out + ".coverage.json"
    base = None
    if args.ratchet:
        if not os.path.isfile(cpath):
            print("regen --ratchet: no baseline at %s (commit one, or pass --baseline)" % cpath, file=sys.stderr)
            return 2
        base = _json(cpath)
    try:
        doc, rep, problems = build(path, args.name or name, sha, credit, out, rs, scale=units.parse_scale(args.scale),
                                   y0=args.y0, cat=coverage.catalogue(args.catalogue), crop=_crop(args.crop),
                                   pbr_store=getattr(args, "pbr_store", None), model_store=getattr(args, "model_store", None),
                                   orig_textures=getattr(args, "orig_textures", False),
                                   orig_max_side=getattr(args, "orig_max_side", 0),
                                   overlays=getattr(args, "overlays", False) or getattr(args, "no_omit", False),
                                   detail=getattr(args, "detail", False) or getattr(args, "no_omit", False),
                                   sky_detail=not getattr(args, "no_sky_detail", False),
                                   tier_manifest=getattr(args, "tier_manifest", None),
                                   orig_models=getattr(args, "orig_models", False),
                                   orig_content=tuple(getattr(args, "orig_content", None) or ()))
    except (ValueError, OSError) as e:
        print("regen: %s" % e, file=sys.stderr)
        return 1
    mapreport.write(out + ".mappings.json", mapreport.build(doc, rep, rs, game, args.name or name, sha))
    c = doc["counts"]
    print("%s: %d surfaces, %d triangles, %d hulls -> %s.{json,bin}" % (name, c["surfaces"], c["triangles"], c["hulls"], out))
    print(coverage.text(rep))
    for p in problems:
        print("  NOT SHIPPABLE: %s" % p, file=sys.stderr)
    worse = coverage.ratchet(rep, base) if base else []
    for w in worse:
        print("  RATCHET: %s" % w, file=sys.stderr)
    if not worse:
        if os.path.isfile(cpath) and "collision" in _json(cpath):
            rep["collision"] = _json(cpath)["collision"]     # counted on the finished map (propaudit --collision)
        with open(args.coverage or out + ".coverage.json", "w") as f:
            json.dump(rep, f, indent=1)
            f.write("\n")
    return 5 if worse else (4 if problems else 0)
