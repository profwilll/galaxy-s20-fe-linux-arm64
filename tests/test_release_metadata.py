"""Release metadata is tested offline, without keys or accounts."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import verify_releases as releases


class ReleaseData(unittest.TestCase):
    def test_key_status_uses_one_pinned_primary_identity(self):
        fpr = releases.NODE_KEY
        good = f"[GNUPG:] VALIDSIG {fpr} 2026-01-01 1 0 4 0 22 8 00 {fpr}\n"
        releases.signer(good)
        for bad in (good + good, "", good.replace(fpr, "0" * 40, 1),
                    good.replace("VALIDSIG", "GOODSIG"), good[:-4], good + "[GNUPG:] BADSIG 1\n"):
            with self.subTest(status=bad), self.assertRaises(ValueError):
                releases.signer(bad)

    def test_require_exact_release_and_asset(self):
        name = "file.tar.gz"
        sha = "a" * 64
        asset = {"name": name, "state": "uploaded", "digest": "sha256:" + sha}
        release = {"tag_name": "v1", "draft": False, "prerelease": False, "assets": [asset]}
        self.assertEqual(releases.asset(release, "v1", name), sha)
        for change in ({"tag_name": "v2"}, {"draft": True}, {"prerelease": True},
                       {"assets": []}, {"assets": [asset, asset]},
                       {"assets": [{**asset, "state": "starter"}]},
                       {"assets": [{**asset, "digest": None}]},
                       {"assets": [{**asset, "digest": "sha256:" + sha[:-1]}]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                releases.asset({**release, **change}, "v1", name)

    def test_node_requires_unambiguous_filename(self):
        sample = "b" * 64 + "  " + releases.NODE + "\n"
        self.assertEqual(releases.checksum(sample, releases.NODE), "b" * 64)
        for bad in (sample + sample, sample[:-2], sample.replace("  ", " ../../"), ""):
            with self.assertRaises(ValueError):
                releases.checksum(bad, releases.NODE)
