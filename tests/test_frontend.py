"""Static integrity tests for the frontend HTML and ES modules."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(ROOT, "docs")


class FrontendIntegrityTests(unittest.TestCase):
    def test_html_has_module_script_favicon_and_api_meta(self):
        with open(os.path.join(DOCS_DIR, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('<script type="module" src="app.js"></script>', html)
        self.assertIn('<link rel="icon" type="image/svg+xml" href="favicon.svg">', html)
        self.assertTrue(os.path.isfile(os.path.join(DOCS_DIR, "favicon.svg")))
        self.assertIn('name="pothole-api"', html)
        self.assertIn('name="pothole-api-origins"', html)

    def test_all_dom_ids_used_in_js_exist_in_html(self):
        with open(os.path.join(DOCS_DIR, "index.html"), encoding="utf-8") as f:
            html = f.read()
        html_ids = set(re.findall(r'id="([^"]+)"', html))

        js_files = [os.path.join(DOCS_DIR, "app.js")]
        js_dir = os.path.join(DOCS_DIR, "js")
        for name in os.listdir(js_dir):
            if name.endswith(".js"):
                js_files.append(os.path.join(js_dir, name))

        referenced_ids = set()
        for path in js_files:
            with open(path, encoding="utf-8") as f:
                referenced_ids.update(re.findall(r'\$\("([^"]+)"\)', f.read()))

        missing = referenced_ids - html_ids
        self.assertEqual(missing, set(), f"DOM IDs missing from index.html: {missing}")

    def test_es_module_imports_match_exports(self):
        with open(os.path.join(DOCS_DIR, "app.js"), encoding="utf-8") as f:
            app_js = f.read()

        import_blocks = re.findall(
            r'import\s*\{([^}]+)\}\s*from\s*"(\./js/[^"]+)";',
            app_js,
            flags=re.MULTILINE,
        )
        self.assertTrue(import_blocks)

        for names_raw, rel_path in import_blocks:
            mod_path = os.path.join(DOCS_DIR, rel_path)
            self.assertTrue(os.path.isfile(mod_path), f"Missing module {rel_path}")
            with open(mod_path, encoding="utf-8") as f:
                src = f.read()
            exports = set(
                re.findall(
                    r"export\s+(?:async\s+)?(?:function|const|let)\s+([A-Za-z_$][\w$]*)",
                    src,
                )
            )
            imported = {n.strip() for n in names_raw.split(",") if n.strip()}
            self.assertTrue(
                imported.issubset(exports),
                f"{rel_path} missing exports: {imported - exports}",
            )

    def test_clear_file_revokes_blob_url_and_clears_preview_src(self):
        with open(os.path.join(DOCS_DIR, "app.js"), encoding="utf-8") as f:
            app_js = f.read()
        with open(os.path.join(DOCS_DIR, "js", "ui.js"), encoding="utf-8") as f:
            ui_js = f.read()
        with open(os.path.join(DOCS_DIR, "js", "config.js"), encoding="utf-8") as f:
            config_js = f.read()

        self.assertGreaterEqual(app_js.count("URL.revokeObjectURL(previewUrl)"), 2)
        self.assertIn('removeAttribute("src")', ui_js)
        self.assertIn("pothole-api-origins", config_js)


if __name__ == "__main__":
    unittest.main()
