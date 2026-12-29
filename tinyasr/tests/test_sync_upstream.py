#!/usr/bin/env python3
"""Unit tests for scripts/sync_upstream.py and scripts/wyoming_smoke_test.py helpers."""

from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import sync_upstream as su  # noqa: E402
import wyoming_smoke_test as smoke  # noqa: E402


class VersionAndMetadataTests(unittest.TestCase):
    def test_bump_version(self):
        self.assertEqual(su.bump_version("1.0.0", "patch"), "1.0.1")
        self.assertEqual(su.bump_version("1.2.3", "minor"), "1.3.0")
        self.assertEqual(su.bump_version("1.2.3", "major"), "2.0.0")
        with self.assertRaises(ValueError):
            su.bump_version("inte-en-version")

    def test_render_dockerfile_args(self):
        text = 'ARG TINYASR_REV=abc\nARG MODEL=nl-sv-no-da-is-af\n'
        out = su.render_dockerfile_args(text, "f" * 40, "nl-sv-no-da-is-af")
        self.assertIn(f"ARG TINYASR_REV={'f' * 40}", out)
        with self.assertRaises(RuntimeError):
            su.render_dockerfile_args("FROM scratch\n", "f" * 40, "m")

    def test_update_notice_shas(self):
        text = (
            "- **Fastställd version vid bygget:** commit `1111111111111111111111111111111111111111` samt patchen\n"
            "- **Fastställd bas:** commit `2222222222222222222222222222222222222222`\n"
        )
        out = su.update_notice_shas(text, "a" * 40, "b" * 40)
        self.assertIn(f"`{'a' * 40}`", out)
        self.assertIn(f"`{'b' * 40}`", out)
        self.assertNotIn("11111111", out)

    def test_update_changelog_and_config_version(self):
        cl = "# Changelog\n\nText här.\n\n## 1.0.0\n\nGammalt.\n"
        out = su.update_changelog(cl, "1.0.1", "2026-12-29", "- Nytt.")
        self.assertLess(out.index("## 1.0.1"), out.index("## 1.0.0"))
        self.assertIn("Gammalt.", out)

        cfg = 'name: TinyASR SV STT\nversion: "1.0.0"\nslug: tinyasr\n'
        out_cfg = su.update_config_version(cfg, "1.0.1")
        self.assertIn('version: "1.0.1"', out_cfg)
        self.assertIn("slug: tinyasr", out_cfg)

    def test_read_options_defaults_from_real_config(self):
        cfg = (REPO_ROOT / "tinyasr/config.yaml").read_text(encoding="utf-8")
        phrases, score = su.read_options_defaults(cfg)
        self.assertEqual(len(phrases), 18)
        self.assertIn("vardagsrummet", phrases)
        self.assertEqual(score, "2.0")


class ThreeWayMergeTests(unittest.TestCase):
    BASE = b"line1\nour_anchor\nline3\nline4\n"
    OURS = b"line1\n// TinyASR SV custom header\nour_anchor\nline3\nline4\n"

    def test_upstream_unchanged_keeps_ours(self):
        out = su.three_way_merge_bytes(self.OURS, self.BASE, self.BASE, "test.rs")
        self.assertEqual(out, self.OURS)

    def test_non_overlapping_changes_merge_cleanly(self):
        theirs = b"line1\nour_anchor\nline3\nupstream_new_line\n"
        out = su.three_way_merge_bytes(self.OURS, self.BASE, theirs, "test.rs")
        self.assertIn(b"// TinyASR SV custom header", out)
        self.assertIn(b"upstream_new_line", out)
        self.assertNotIn(b"<<<<<<<", out)

    def test_overlapping_conflict_raises(self):
        ours = b"a\nOURS_CHANGE\nb\n"
        base = b"a\nORIG\nb\n"
        theirs = b"a\nTHEIRS_CHANGE\nb\n"
        with self.assertRaises(su.SyncConflict):
            su.three_way_merge_bytes(ours, base, theirs, "conflict.rs")

    def test_delete_unmodified_upstream_file(self):
        self.assertIsNone(su.three_way_merge_bytes(self.BASE, self.BASE, None, "gone.rs"))

    def test_delete_modified_file_conflicts(self):
        with self.assertRaises(su.SyncConflict):
            su.three_way_merge_bytes(self.OURS, self.BASE, None, "gone.rs")

    def test_new_upstream_file_added(self):
        self.assertEqual(su.three_way_merge_bytes(None, None, b"new\n", "new.rs"), b"new\n")


class SmokeHelperTests(unittest.TestCase):
    def test_wer_reference_punctuation(self):
        ref = "det har gett oss tåget bilen och många andra transportmedel"
        hyp = "Det har gett oss tåget, bilen och många andra transportmedel."
        self.assertEqual(smoke.wer_errors(ref, hyp), (0, 10))

    def test_wer_substitution_and_deletion(self):
        self.assertEqual(smoke.wer_errors("tänd lampan", "släck lampan"), (1, 2))
        self.assertEqual(smoke.wer_errors("en två tre", "en tre"), (1, 3))


if __name__ == "__main__":
    unittest.main()
