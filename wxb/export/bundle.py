"""Portable project bundles: the `.wxb` file (plan section 11).

A `.wxb` is a plain zip (stdlib `zipfile`), so `unzip` works on it and a bundle
can be emailed, committed or dropped in a cloud folder:

    manifest.json   {"format":"wxb","format_version":1,"model_version":2,
                     "name":..., "created":..., "generator":...,
                     "files":{"project.json":"sha256:...","assets/a.png":"..."}}
    project.json    the model (v2)
    assets/<name>   every file in model.assets
    README.txt      "this is a zip; unzipping is safe"

Import is the dangerous half, so it is written defensively: never
`extractall`, every member name is normalised and rejected if it escapes, sizes
are capped BEFORE decompressing (and the decompression itself is bounded),
checksums are verified, the model is validated, and only then is the swap made
-- atomically, keeping one previous generation so a bad import is recoverable.
"""

import hashlib
import io
import json
import os
import re
import shutil
import time
import zipfile
from pathlib import Path

from .. import MODEL_VERSION, __version__, const, migrate, paths, store
from ..registry import validate

FORMAT = "wxb"
FORMAT_VERSION = 1
GENERATOR = "wxb " + __version__

# Declared limits. A hostile bundle must not be able to fill the disk or the
# heap before we are done reading it, so both are enforced up front AND during
# decompression (a member's declared size is a claim, not a fact).
MAX_UNCOMPRESSED = 200 * 1024 * 1024
MAX_MEMBERS = 2000
MAX_BUNDLE = 64 * 1024 * 1024          # the .wxb body itself, compressed

README = ("This is a website-builder project bundle (.wxb).\n"
          "\n"
          "It is an ordinary zip file: unzipping it is safe and shows\n"
          "project.json (the whole site) plus assets/.\n"
          "\n"
          "To open it, point the builder at the unzipped folder:\n"
          "\n"
          "    python3 builder.py --site <folder>\n"
          "\n"
          "manifest.json lists a sha256 for every payload file.\n")

_SHA_PREFIX = "sha256:"
_SAFE_MEMBER_RE = re.compile(r"\A[A-Za-z0-9._/-]+\Z")
_CHUNK = 65536


class BundleError(Exception):
    """A bundle we refuse to import. The route turns this into a 400."""


def slug_for(name):
    """meta.name -> a filename-safe slug: lowercase [a-z0-9-], max 40 chars."""
    s = re.sub(r"[^a-z0-9]+", "-", str(name or "").strip().lower()).strip("-")
    return s[:40] or "site"


def _sha256(data):
    return _SHA_PREFIX + hashlib.sha256(data).hexdigest()


def _safe_member(name):
    """Normalise one zip member name, or raise BundleError.

    Refuses absolute paths, ".." segments, backslashes, spaces and control
    characters -- this is the whole reason we never call extractall. The
    normpath-then-recheck in _extract_checked is the second half of the guard.
    """
    if not isinstance(name, str) or not name:
        raise BundleError("bundle member has an empty name")
    if name.startswith("/") or "\\" in name or any(ord(c) < 32 for c in name):
        raise BundleError("unsafe bundle member name: %r" % name)
    if not _SAFE_MEMBER_RE.match(name):
        raise BundleError("unsafe bundle member name: %r" % name)
    norm = os.path.normpath(name)
    if norm.startswith("..") or os.path.isabs(norm):
        raise BundleError("unsafe bundle member name: %r" % name)
    return norm


def build_bundle(model, assets_dir=None):
    """The .wxb bytes for `model`.

    assets_dir defaults to paths.ASSETS_DIR. Assets listed in the model but
    missing on disk are skipped (a bundle is a portable backup, not an error
    report). Deterministic: members are written in sorted order and the only
    timestamp lives in the manifest, so the same model zips the same way."""
    assets_dir = Path(assets_dir) if assets_dir else paths.ASSETS_DIR
    model = model if isinstance(model, dict) else {}
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}

    payloads = [("project.json",
                 json.dumps(model, indent=2, ensure_ascii=False).encode("utf-8"))]
    listed = model.get("assets")
    for name in sorted(listed) if isinstance(listed, dict) else []:
        if not isinstance(name, str) or not const.ASSET_NAME_RE.match(name):
            continue
        f = assets_dir / name
        if f.is_file():
            payloads.append(("assets/" + name, f.read_bytes()))

    manifest = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "model_version": MODEL_VERSION,
        "name": str(meta.get("name") or "Site"),
        "created": store.iso_now(),
        "generator": GENERATOR,
        "files": {rel: _sha256(data) for rel, data in payloads},
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        for rel, data in sorted(payloads):
            zf.writestr(rel, data)
        zf.writestr("README.txt", README)
    return buf.getvalue()


def read_bundle(blob):
    """(manifest, ZipFile) for a bundle, WITHOUT importing anything. Raises
    BundleError when the zip or the manifest is unusable. The caller owns the
    ZipFile and must close it."""
    if not isinstance(blob, (bytes, bytearray)) or not blob:
        raise BundleError("empty bundle")
    try:
        zf = zipfile.ZipFile(io.BytesIO(bytes(blob)))
    except (zipfile.BadZipFile, ValueError) as e:
        raise BundleError("not a zip bundle: %s" % e)
    try:
        if "manifest.json" not in zf.namelist():
            raise BundleError("no manifest.json in the bundle")
        try:
            # _read_bounded, not zf.read: a 39KB bundle can carry a manifest
            # that expands to gigabytes (extraction caps don't cover this read)
            manifest = json.loads(
                _read_bounded(zf, zf.getinfo("manifest.json")).decode("utf-8"))
        except (UnicodeError, ValueError) as e:
            raise BundleError("manifest.json is not valid JSON: %s" % e)
    except BaseException:
        zf.close()
        raise
    if not isinstance(manifest, dict):
        zf.close()
        raise BundleError("manifest.json must be a JSON object")
    if manifest.get("format") != FORMAT:
        zf.close()
        raise BundleError("not a %s bundle (format=%r)" % (FORMAT, manifest.get("format")))
    try:
        fv = int(manifest.get("format_version"))
    except (TypeError, ValueError):
        fv = -1
    if fv != FORMAT_VERSION:
        zf.close()
        raise BundleError("unsupported bundle format_version %r (this build reads %d)"
                          % (manifest.get("format_version"), FORMAT_VERSION))
    return manifest, zf


def bundle_info(blob):
    """The confirmation-dialog payload: what is in the bundle and whether this
    build would accept it. Never touches site/, never imports."""
    manifest, zf = read_bundle(blob)
    try:
        try:
            mv = int(manifest.get("model_version"))
        except (TypeError, ValueError):
            mv = None
        project = None
        if "project.json" in zf.namelist():
            try:
                project = json.loads(
                    _read_bounded(zf, zf.getinfo("project.json")).decode("utf-8"))
            except (UnicodeError, ValueError, BundleError):
                project = None
    finally:
        zf.close()
    files = manifest.get("files")
    files = files if isinstance(files, dict) else {}
    warnings = []
    if mv is None:
        warnings.append("manifest has no usable model_version")
    elif mv > MODEL_VERSION:
        warnings.append("written by a NEWER builder (model v%s; this one reads v%s)"
                        % (mv, MODEL_VERSION))
    return {
        "ok": True,
        "format": manifest.get("format"),
        "format_version": manifest.get("format_version"),
        "model_version": mv,
        "name": manifest.get("name"),
        "created": manifest.get("created"),
        "generator": manifest.get("generator"),
        "current_model_version": MODEL_VERSION,
        "files": len(files),
        "assets": sum(1 for k in files if str(k).startswith("assets/")),
        "pages": len([p for p in (project or {}).get("pages", []) if isinstance(p, dict)])
                 if isinstance(project, dict) else 0,
        "warnings": warnings,
    }


def _read_bounded(zf, info):
    """Decompress one member with a hard cap on the bytes produced."""
    out = []
    total = 0
    with zf.open(info) as fh:
        while True:
            chunk = fh.read(_CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_UNCOMPRESSED:
                raise BundleError("bundle unpacks past %d bytes" % MAX_UNCOMPRESSED)
            out.append(chunk)
    return b"".join(out)


def _extract_checked(blob, dest):
    """Unzip `blob` into `dest` (created here; any existing folder is replaced).
    Returns {relative name: bytes}. Raises BundleError and leaves `dest` in
    place for the caller to clean up."""
    dest = Path(dest)
    if dest.exists():
        shutil.rmtree(str(dest))
    dest.mkdir(parents=True)
    root = dest.resolve()
    out = {}
    try:
        zf = zipfile.ZipFile(io.BytesIO(bytes(blob)))
    except (zipfile.BadZipFile, ValueError) as e:
        raise BundleError("not a zip bundle: %s" % e)
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_MEMBERS:
            raise BundleError("bundle has %d members (max %d)" % (len(infos), MAX_MEMBERS))
        declared = sum(i.file_size for i in infos)
        if declared > MAX_UNCOMPRESSED:
            raise BundleError("bundle declares %d uncompressed bytes (max %d)"
                              % (declared, MAX_UNCOMPRESSED))
        for info in infos:
            rel = _safe_member(info.filename)
            target = dest / rel
            # normpath-then-join is not enough on its own: re-check that the
            # resolved path is still under dest before a single byte is written.
            if root not in target.resolve().parents:
                raise BundleError("bundle member escapes the target folder: %r"
                                  % info.filename)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            data = _read_bounded(zf, info)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            out[rel] = data
    return out


def _verify_checksums(files, manifest):
    """Every payload file the manifest lists must be present and match."""
    listed = manifest.get("files")
    if not isinstance(listed, dict) or not listed:
        raise BundleError("manifest lists no files")
    for rel, want in sorted(listed.items()):
        key = _safe_member(str(rel))
        data = files.get(key)
        if data is None:
            raise BundleError("bundle is missing %s (the manifest lists it)" % key)
        if not (isinstance(want, str) and want.startswith(_SHA_PREFIX)):
            raise BundleError("manifest checksum for %s is malformed" % key)
        if _sha256(data) != want:
            raise BundleError("checksum mismatch for %s -- the bundle is corrupt" % key)


def _check_model_version(manifest):
    try:
        mv = int(manifest.get("model_version"))
    except (TypeError, ValueError):
        raise BundleError("manifest has no usable model_version")
    if mv > MODEL_VERSION:
        raise BundleError("bundle was written by a NEWER builder (model v%d; this "
                          "one reads v%d) -- update the builder first" % (mv, MODEL_VERSION))
    return mv


def import_bundle(blob, mode="replace"):
    """Import a .wxb. Returns {ok, rev, pages, assets, warnings, mode, name}.

    mode "replace": the bundle becomes the whole site. site/ is moved aside to
      <name>.prev.<ts>/ (exactly one generation is kept) and the unpacked
      folder is renamed into its place, so a bad import is recoverable by hand.
    mode "merge":   the site's existing asset files are kept, the bundle's
      assets are appended, and a name collision is prefixed rather than
      overwriting the file that is already there.

    Raises BundleError for everything refused: bad zip, over the caps, bad
    checksum, too-new model_version, or an invalid project."""
    if mode not in ("replace", "merge"):
        raise BundleError("unknown bundle mode %r (want replace|merge)" % mode)
    if len(blob) > MAX_BUNDLE:
        raise BundleError("bundle is too large (%d bytes; max %d)" % (len(blob), MAX_BUNDLE))

    manifest, zf = read_bundle(blob)
    zf.close()
    _check_model_version(manifest)

    site = Path(paths.SITE)
    incoming = site.parent / ("%s.incoming.%d" % (site.name, os.getpid()))
    try:
        files = _extract_checked(blob, incoming)
        _verify_checksums(files, manifest)
        # manifest.json / README.txt describe the bundle; they are not site
        # content, so they must not land inside site/ after the swap.
        for junk in ("manifest.json", "README.txt"):
            f = incoming / junk
            if f.is_file():
                f.unlink()
                files.pop(junk, None)
        raw = files.get("project.json")
        if raw is None:
            raise BundleError("bundle has no project.json")
        try:
            model = migrate.migrate_model(json.loads(raw.decode("utf-8")))
        except UnicodeError as e:
            raise BundleError("project.json is not valid UTF-8: %s" % e)
        except ValueError as e:
            raise BundleError("project.json is not valid JSON: %s" % e)
        errors = validate.validate_model(model)
        if errors:
            raise BundleError("imported project is invalid: " + "; ".join(errors[:5]))

        if mode == "merge":
            rev, warnings = _merge_assets(incoming, model)
        else:
            rev = _swap_in(site, incoming)
            store.invalidate_cache()
            model = store.load_model() or model
            warnings = []
        assets = model.get("assets")
        return {"ok": True, "rev": rev, "mode": mode, "warnings": warnings,
                "pages": len([p for p in model.get("pages", []) if isinstance(p, dict)]),
                "assets": len(assets) if isinstance(assets, dict) else 0,
                "name": manifest.get("name")}
    finally:
        shutil.rmtree(str(incoming), ignore_errors=True)


def _swap_in(site, incoming):
    """site/ -> <name>.prev.<ts>/, incoming/ -> site/. The rename is atomic
    (same parent directory); the move-aside is not, but it happens first and
    the previous generation is still on disk if it is interrupted."""
    if site.exists():
        prev = _prev_path(site)
        shutil.move(str(site), str(prev))
        for old in paths.site_prev_dirs()[1:]:      # newest first
            shutil.rmtree(str(old), ignore_errors=True)
    os.rename(str(incoming), str(site))
    return store.read_rev()


def _prev_path(site):
    """A unique <name>.prev.<ts> sibling of `site`."""
    base = "%s.prev.%d" % (site.name, int(time.time()))
    prev = site.parent / base
    n = 1
    while prev.exists():
        prev = site.parent / ("%s.%d" % (base, n))
        n += 1
    return prev


def _merge_assets(incoming, model):
    """Merge mode: keep every asset file already on disk, append the bundle's,
    prefixing collisions. Returns (rev, warnings)."""
    assets_dir = Path(paths.ASSETS_DIR)
    assets_dir.mkdir(parents=True, exist_ok=True)
    existing = {p.name for p in assets_dir.iterdir() if p.is_file()}
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    slug = slug_for(meta.get("name"))
    warnings = []

    src = incoming / "assets"
    for f in sorted(src.iterdir()) if src.is_dir() else []:
        if not f.is_file():
            continue
        name = f.name
        if not const.ASSET_NAME_RE.match(name):
            warnings.append("skipped asset with an unusable name: %r" % name)
            continue
        if name in existing:
            new_name, n = "%s-%s" % (slug, name), 1
            while new_name in existing:
                new_name = "%s-%s-%d" % (slug, name, n)
                n += 1
            warnings.append("asset %r already existed; imported as %r" % (name, new_name))
            shutil.copy2(str(f), str(assets_dir / new_name))
            existing.add(new_name)
            _rename_asset_refs(model, name, new_name)
        else:
            shutil.copy2(str(f), str(assets_dir / name))
            existing.add(name)

    assets = model.get("assets")
    if not isinstance(assets, dict):
        assets = {}
        model["assets"] = assets
    # keep current assets in the model too, or the next orphan sweep deletes them
    for name in sorted(existing):
        if const.ASSET_NAME_RE.match(name):
            assets.setdefault(name, {})
    return store.save_model(model), warnings


def _rename_asset_refs(model, old, new):
    """Point every reference at a renamed asset (merge mode only; the file that
    was already there is never touched)."""
    def walk(blocks):
        for b in blocks if isinstance(blocks, list) else []:
            if not isinstance(b, dict):
                continue
            p = b.get("props") if isinstance(b.get("props"), dict) else b
            if p.get("asset") == old:
                p["asset"] = new
            if isinstance(p.get("assets"), list):
                p["assets"] = [new if n == old else n for n in p["assets"]]
            walk(b.get("children"))

    for p in model.get("pages", []) if isinstance(model.get("pages"), list) else []:
        if not isinstance(p, dict):
            continue
        walk(p.get("blocks"))
        for field in ("header_override", "footer_override"):
            ov = p.get(field)
            if isinstance(ov, dict) and ov.get("logo_asset") == old:
                ov["logo_asset"] = new
    for top in (model.get("header"), model.get("footer")):
        if isinstance(top, dict) and top.get("logo_asset") == old:
            top["logo_asset"] = new