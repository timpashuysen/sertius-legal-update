"""Offline checks of db/backup.py: the operations light and the retention of dumps. No database needed.

    python db/test_backup.py
"""
import datetime as dt, pathlib, sys, tempfile, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import backup  # noqa: E402

NOW = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)


def ago(hours):
    return (NOW - dt.timedelta(hours=hours)).isoformat()


def m(backup_h=None, test_d=None, test_ok=True):
    return {"backups": [] if backup_h is None else [{"at": ago(backup_h), "file": "a.dump", "ok": True, "bytes": 1}],
            "restore_tests": [] if test_d is None else [{"at": ago(test_d * 24), "ok": test_ok}]}


class Light(unittest.TestCase):
    def light(self, *a, **k):
        return backup.assess(m(*a, **k), NOW)[0]

    def test_lights(self):
        self.assertEqual(self.light(), "red")                       # nothing yet
        self.assertEqual(self.light(2, None), "red")                # never tested
        self.assertEqual(self.light(2, 3), "green")
        self.assertEqual(self.light(30, 3), "amber")                # backup late
        self.assertEqual(self.light(40, 3), "red")                  # backup too old
        self.assertEqual(self.light(2, 35), "amber")                # restore test late
        self.assertEqual(self.light(2, 41), "red")                  # restore test too old
        self.assertEqual(self.light(2, 3, test_ok=False), "red")    # restore test failed

    def test_failed_backup_does_not_count(self):
        x = m(50, 3)
        x["backups"].append({"at": ago(1), "file": "b.dump", "ok": False})
        self.assertEqual(backup.assess(x, NOW)[0], "red")

    def test_texts_in_three_languages_and_an_action_unless_green(self):
        for args in ((), (2, None), (30, 3), (2, 3)):
            light, text, action, _ = backup.assess(m(*args), NOW)
            self.assertEqual(set(text), {"en", "nl", "fr"})
            self.assertEqual(action is None, light == "green")


class Retention(unittest.TestCase):
    def test_keeps_recent_and_one_per_month(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = backup.Folder(tmp)
            man = {"backups": [], "restore_tests": []}
            day = dt.datetime(2025, 6, 1, 3, tzinfo=dt.timezone.utc)
            for n in range(560):                              # daily for about 18 months
                at = day + dt.timedelta(days=n)
                name = "d%03d.dump" % n
                (pathlib.Path(tmp) / name).write_text("x")
                man["backups"].append({"at": at.isoformat(), "file": name, "ok": True})
            backup.prune(st, man)
            left = sorted(p.name for p in pathlib.Path(tmp).glob("*.dump"))
            self.assertIn("d559.dump", left)                  # newest
            self.assertEqual(len([b for b in man["backups"] if not b.get("pruned")]), len(left))
            self.assertLessEqual(len(left), backup.KEEP_RECENT + backup.KEEP_MONTHS)
            self.assertGreaterEqual(len(left), backup.KEEP_RECENT + backup.KEEP_MONTHS - 2)
            self.assertNotIn("d000.dump", left)               # older than a year


if __name__ == "__main__":
    unittest.main()
