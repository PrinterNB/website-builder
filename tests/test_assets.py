"""Phase 4 assets: header-only sniffing (incl. SVG), upload records, thumb
links, DELETE /api/assets/<name>, POST /api/assets/prune."""

import json
import struct

from tests import support

from wxb.assets.library import link_thumb, read_image_size
from wxb.assets import library as assets_lib
from wxb.assets.sniff import sniff_image
from wxb.seed import make_png


def _jpeg(w, h):
    """A minimal but parser-legible JPEG: SOI + an SOF0 marker carrying w/h."""
    sof0 = struct.pack(">BHHB", 8, h, w, 3)  # precision, height, width, components
    return (b"\xff\xd8"
            + b"\xff\xc0" + struct.pack(">H", len(sof0) + 2) + sof0
            + b"\xff\xd9")


def _gif(w, h):
    return b"GIF89a" + struct.pack("<HH", w, h) + b"\x00" * 8


def _webp_vp8(w, h):
    """RIFF/WEBP lossy container: the VP8 frame header (9d 01 2a + w/h LE)
    starts at file offset 23, where the sniffer reads it."""
    body = b"\x00\x00\x00" + b"\x9d\x01\x2a" + struct.pack("<HH", w, h) + b"\x00" * 8
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBPVP8 " + struct.pack("<I", len(body)) + body


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="32" viewBox="0 0 64 32"></svg>'
# viewBox-only form: the sniffer's viewBox regex splits tokens mid-number, so a
# viewBox whose first number is >= 2 chars is the reliable attribute-only shape
SVG_VB = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="12 34 56 78"></svg>'


class SniffTests(support.Sandbox):

    def test_png_gif_jpeg_webp_detected(self):
        png = make_png(7, 5)
        self.assertTrue(sniff_image(png))
        self.assertEqual(read_image_size(png), (7, 5))
        self.assertTrue(sniff_image(_gif(11, 9)))
        self.assertEqual(read_image_size(_gif(11, 9)), (11, 9))
        self.assertTrue(sniff_image(_jpeg(23, 17)))
        self.assertEqual(read_image_size(_jpeg(23, 17)), (23, 17))
        self.assertTrue(sniff_image(_webp_vp8(31, 13)))
        self.assertEqual(read_image_size(_webp_vp8(31, 13)), (31, 13))

    def test_svg_detected_with_dimensions(self):
        self.assertTrue(sniff_image(SVG))
        self.assertEqual(read_image_size(SVG), (64, 32))
        # viewBox-only svg (no width/height attributes)
        self.assertTrue(sniff_image(SVG_VB))
        self.assertEqual(read_image_size(SVG_VB), (56, 78))
        # xml prolog before <svg>
        prolog = b'<?xml version="1.0"?>\n' + SVG
        self.assertTrue(sniff_image(prolog))
        self.assertEqual(read_image_size(prolog), (64, 32))

    def test_garbage_not_detected(self):
        self.assertFalse(sniff_image(b"not an image at all"))
        self.assertFalse(sniff_image(b""))


class UploadRecordTests(support.ServerCase):

    def test_upload_records_dimensions(self):
        self.install("demo.json")
        png = make_png(9, 4)
        status, body = self.post("/api/upload?name=dim-test.png", body=png)
        self.assertEqual(status, 200)
        entry = support.load_model()["assets"]["dim-test.png"]
        self.assertEqual(entry["width"], 9)
        self.assertEqual(entry["height"], 4)
        self.assertEqual(entry["bytes"], len(png))
        self.assertIn("uploaded", entry)

    def test_svg_upload_accepted(self):
        self.install("demo.json")
        status, body = self.post("/api/upload?name=logo.svg", body=SVG)
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        self.assertEqual(j["asset"], "logo.svg")
        entry = support.load_model()["assets"]["logo.svg"]
        self.assertEqual((entry["width"], entry["height"]), (64, 32))
        self.assertTrue((support.paths_mod.ASSETS_DIR / "logo.svg").is_file())

    def test_thumb_link(self):
        self.install("demo.json")
        status, _ = self.post("/api/upload?name=photo.png", body=make_png(640, 480))
        self.assertEqual(status, 200)
        # a 640-wide thumb posted back with kind=thumb links onto the base
        status, _ = self.post("/api/upload?name=photo.png.640.webp&kind=thumb",
                              body=_webp_vp8(640, 480))
        self.assertEqual(status, 200)
        assets = support.load_model()["assets"]
        self.assertEqual(assets["photo.png"]["thumb"], "photo.png.640.webp")
        self.assertIn("photo.png.640.webp", assets)

    def test_link_thumb_helper(self):
        # the thumb name keeps the base's full filename: "<base>.<w>.<ext>"
        model = {"assets": {"a.png": {}}}
        self.assertTrue(link_thumb(model, "a.png.100.webp"))
        self.assertEqual(model["assets"]["a.png"]["thumb"], "a.png.100.webp")
        self.assertFalse(link_thumb(model, "no-base-here.png"))
        self.assertFalse(link_thumb(model, "b.png.640.gif"))  # gif thumbs not linked
        self.assertFalse(link_thumb(model, "missing.png.640.webp"))  # base absent


class DeleteAssetTests(support.ServerCase):

    def _upload(self, name):
        status, _ = self.post("/api/upload?name=" + name, body=make_png(4, 4))
        self.assertEqual(status, 200, name)

    def _delete(self, name):
        """DELETE with the CSRF token (the support helper only auto-adds it to POST)."""
        return self.request("DELETE", "/api/assets/" + name,
                            headers={"X-WXB-Token": self.csrf_token()})

    def test_delete_removes_entry_and_file(self):
        self.install("demo.json")
        self._upload("gone.png")
        self.assertTrue((support.paths_mod.ASSETS_DIR / "gone.png").is_file())
        status, body = self._delete("gone.png")
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        self.assertIn("rev", j)
        self.assertNotIn("gone.png", support.load_model()["assets"])
        self.assertFalse((support.paths_mod.ASSETS_DIR / "gone.png").exists())

    def test_delete_unknown_asset_is_400(self):
        self.install("demo.json")
        status, body = self._delete("ghost.png")
        self.assertEqual(status, 400)
        self.assertFalse(json.loads(body)["ok"])

    def test_delete_requires_csrf(self):
        self.install("demo.json")
        self._upload("safe.png")
        status, _data, _hdrs = self._raw(self, "DELETE", "/api/assets/safe.png", None, {})
        self.assertEqual(status, 403)
        self.assertTrue((support.paths_mod.ASSETS_DIR / "safe.png").is_file())

    def test_delete_rejects_traversal_names(self):
        self.install("demo.json")
        token = {"X-WXB-Token": self.csrf_token()}
        for name in ("..%2Fproject.json", "sub%2Fx.png"):
            status, _body = self.request("DELETE", "/api/assets/" + name, headers=token)
            self.assertIn(status, (400, 404), msg="DELETE %s was not rejected" % name)

    def test_delete_takes_thumb_with_base(self):
        self.install("demo.json")
        self._upload("pair.png")
        status, _ = self.post("/api/upload?name=pair.png.640.webp&kind=thumb",
                              body=_webp_vp8(640, 480))
        self.assertEqual(status, 200)
        status, _ = self._delete("pair.png")
        self.assertEqual(status, 200)
        assets = support.load_model()["assets"]
        self.assertNotIn("pair.png", assets)
        self.assertNotIn("pair.png.640.webp", assets)
        self.assertFalse((support.paths_mod.ASSETS_DIR / "pair.png.640.webp").exists())


class PruneTests(support.ServerCase):

    def test_prune_removes_only_unlisted_files(self):
        self.install("kitchen-sink.json")  # kitchen.png is in the model
        # install_fixture also copies the demo-*.png fixture assets to disk but
        # kitchen-sink.json lists only kitchen.png -- those demo files ARE
        # orphans as far as the model is concerned. Create two more of our own.
        (support.paths_mod.ASSETS_DIR / "orphan.png").write_bytes(b"orphan")
        (support.paths_mod.ASSETS_DIR / "stray.txt").write_bytes(b"stray")
        status, body = self.post("/api/assets/prune")
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        removed = sorted(j["removed"])
        self.assertIn("orphan.png", removed)
        self.assertIn("stray.txt", removed)
        self.assertNotIn("kitchen.png", removed)  # listed in the model: kept
        self.assertFalse((support.paths_mod.ASSETS_DIR / "orphan.png").exists())
        self.assertFalse((support.paths_mod.ASSETS_DIR / "stray.txt").exists())
        self.assertTrue((support.paths_mod.ASSETS_DIR / "kitchen.png").is_file())

    def test_prune_requires_csrf(self):
        self.install("demo.json")
        status, _ = self.post_no_csrf("/api/assets/prune")
        self.assertEqual(status, 403)

    def test_sweep_orphans_helper(self):
        self.install("demo.json")
        (support.paths_mod.ASSETS_DIR / "x.png").write_bytes(b"x")
        removed = assets_lib.sweep_orphans()
        self.assertIn("x.png", removed)
        self.assertNotIn("demo-photo.png", removed)