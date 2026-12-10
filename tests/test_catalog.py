"""Catalog generator regression checks."""
import copy
import importlib.util
import json
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("project_catalog", Path(__file__).resolve().parents[1] / "tools/build-catalog.py")
catalog = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(catalog)

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(catalog.DATA.read_text(encoding="utf-8"))

    def test_published_pages_match(self):
        data = catalog.validate(self.data)
        for path, heading, records, compact in (("index.html", "h3", [p for p in data if p["featured"]], True),
                                                ("projects/index.html", "h2", data, False)):
            original = (catalog.SITE / path).read_text(encoding="utf-8")
            self.assertEqual(original, catalog.replace_block(original, records, heading, compact=compact))

    def test_featured_card_links_to_project_and_keeps_real_screenshot(self):
        project = self.data[0]
        rendered = catalog.render_card(project, "h3", compact=True)
        self.assertIn(f'href="{project["product"]}">О проекте</a>', rendered)
        self.assertIn(f'src="{project["image"]}"', rendered)
        self.assertNotIn("work-features", rendered)
        self.assertNotIn("demo-note", rendered)

    def test_escape(self):
        item = copy.deepcopy(self.data[0])
        item["name"] = '<script>alert("test")</script>'
        rendered = catalog.render_card(item, "h2")
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)

    def test_reject_external_and_duplicate(self):
        for url in ("https://example.test/", "//example.test/", "/../secret", "/missing/"):
            items = copy.deepcopy(self.data)
            items[0]["demo"] = url
            with self.assertRaises(ValueError):
                catalog.validate(items)
        with self.assertRaises(ValueError):
            catalog.validate(self.data + self.data)

    def test_product_evidence_matches_all_pages(self):
        item = catalog.validate(self.data)[0]
        fragments = catalog.reviewed_fragments(item)
        self.assertEqual(len(fragments), 8)
        for path, keys in catalog.REVIEW_PAGES.items():
            original = (catalog.SITE / path).read_text(encoding="utf-8")
            self.assertEqual(original, catalog.replace_review_blocks(original, keys, fragments))
        self.assertNotIn("github.com", "".join(fragments.values()))
        self.assertNotIn(".apk", "".join(fragments.values()))
        self.assertIn("не подтверждение физической приёмки", fragments["releases-evidence"])

    def test_availability_is_fail_closed(self):
        for field in ("physical_acceptance", "distribution", "cloud_backup", "book_sync"):
            items = copy.deepcopy(self.data)
            items[0]["review"][field] = "available"
            with self.assertRaises(ValueError):
                catalog.validate(items)

    def test_bad_evidence_rejected(self):
        for field, value in (("docs_tag", "raschet-v9.9.9-beta.1-rc.1"), ("api_min", 25), ("screenshot_date", "2026-02-31")):
            items = copy.deepcopy(self.data)
            items[0]["review"][field] = value
            with self.assertRaises(ValueError):
                catalog.validate(items)
        items = copy.deepcopy(self.data)
        items[0]["review"]["signed_candidate"]["version"] = '<script>alert(1)</script>'
        with self.assertRaises(ValueError):
            catalog.validate(items)

    def test_candidate_remains_separate_from_public_release_history(self):
        item = self.data[0]
        candidate = item["review"]["signed_candidate"]
        fragments = catalog.reviewed_fragments(item)
        self.assertIn(candidate["version"], fragments["product-gallery"])
        self.assertIn("Архивные снимки", fragments["product-gallery"])
        self.assertIn('id="signed-candidate"', fragments["releases-evidence"])
        self.assertNotIn('class="release-entry"', fragments["releases-evidence"])
        for change in candidate["changes"]:
            self.assertIn(change, fragments["releases-evidence"])
        item["review"]["signed_candidate"]["changes"] = ["<script>alert(1)</script>"]
        self.assertIn("&lt;script&gt;", catalog.reviewed_fragments(item)["releases-evidence"])
        item["review"]["signed_candidate"]["changes"] = []
        with self.assertRaises(ValueError):
            catalog.validate_review(item["review"])

    def test_approved_monogram_svg(self):
        import xml.etree.ElementTree as ET
        tree = ET.parse(catalog.SITE / "images/raschet-icon.svg")
        ns = {"s": "http://www.w3.org/2000/svg"}
        root = tree.getroot()
        self.assertEqual(root.get("viewBox"), "0 0 108 108")
        self.assertEqual(len(root.findall(".//s:linearGradient", ns)), 4)
        self.assertEqual(len(root.findall(".//s:g/s:path", ns)), 4)
        self.assertEqual(root.find("s:path", ns).get("fill"), "#000000")
        self.assertEqual(root.find("s:g", ns).get("transform"), "translate(54 54) scale(1.36) translate(-54 -54)")

    def test_review_marker_integrity(self):
        fragments = catalog.reviewed_fragments(self.data[0])
        with self.assertRaises(ValueError):
            catalog.replace_review_blocks("<p>missing markers</p>", ("docs-compat",), fragments)
