"""Every page a person can open carries Sertius' page icon. Run: python site/test_icon.py"""
import pathlib, subprocess, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))
import icon  # noqa: E402


class IconTest(unittest.TestCase):
    def test_pages_up_to_date(self):
        r = subprocess.run([sys.executable, str(ROOT / "site" / "icon.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_built_site_has_icon(self):
        self.assertIn(icon.block(), (ROOT / "index.html").read_text("utf-8"))

    def test_icons_are_small_pngs(self):
        for name, size in (("sertius-16.png", 16), ("sertius-32.png", 32), ("sertius-180.png", 180)):
            b = (ROOT / "site" / "icons" / name).read_bytes()
            self.assertEqual(b[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(int.from_bytes(b[16:20], "big"), size, name)
            self.assertLess(len(b), 8000, name)

    def test_sign_in_pages_have_icon(self):
        sys.path.insert(0, str(ROOT))
        try:
            from server import auth
        except ImportError as e:   # server dependencies not installed here
            self.skipTest(str(e))
        for page in (auth.PAGE, auth.PAGE_LOGOUT, auth.PAGE_EMERGENCY, auth.PAGE_DEV):
            self.assertIn('rel="apple-touch-icon"', page)
        auth.PAGE_LOGOUT.format(lang="en", title="t", button="b")   # still a valid format string


if __name__ == "__main__":
    unittest.main()
