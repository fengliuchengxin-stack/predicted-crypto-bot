import hashlib
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import bot


class BotTests(unittest.TestCase):
    def test_binding_nonce_formula(self):
        value = hashlib.sha256(b"makefun predicted bind v1\nslug\nacct\nagent").digest()
        import base64
        expected = base64.b32encode(value).decode().rstrip("=").lower()[:40]
        self.assertEqual(bot.binding_nonce("slug", "acct", "agent"), expected)

    def test_binding_order_is_far_below_market_and_deterministic(self):
        first = bot.binding_order("slug", "acct", "agent")
        self.assertEqual(first, bot.binding_order("slug", "acct", "agent"))
        self.assertEqual(first["limit_price"], "1")
        self.assertEqual(first["symbol"], "BTC-USD")
        self.assertEqual(first["client_order_id"], "mf1:" + bot.binding_nonce("slug", "acct", "agent"))
        self.assertEqual(len(bot.binding_nonce("slug", "acct", "agent")), 40)

    def test_dry_run_tag_and_live_guard(self):
        venue = bot.Venue(dry_run=True)
        order = venue.place("BTC", .1, 1000, 100)["order"]
        self.assertTrue(order["client_order_id"].startswith("mf1.dryrun00."))
        with self.assertRaises(ValueError):
            bot.Venue(key="x", dry_run=False, api_base="")
        env = os.environ.copy()
        env.pop("PREDICTED_LIVE", None)
        result = subprocess.run([sys.executable, "bot.py", "--live"], cwd=os.path.dirname(os.path.dirname(__file__)), env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PREDICTED_LIVE=true", result.stderr)

    def test_main_copies_binding_file(self):
        root = os.path.dirname(os.path.dirname(__file__))
        with tempfile.TemporaryDirectory() as temp:
            os.makedirs(os.path.join(temp, "repo"))
            repo = os.path.join(temp, "repo")
            with open(os.path.join(repo, "PREDICTED.json"), "w") as f:
                f.write("{}\n")
            env = os.environ.copy()
            env["MAKEFUN_BOT_DIR"] = repo
            env["MAKEFUN_OUTPUT_DIR"] = os.path.join(temp, "dest")
            subprocess.run([sys.executable, os.path.join(root, "main.py")], env=env, check=True, capture_output=True)
            with open(os.path.join(temp, "dest", "PREDICTED.json")) as f:
                self.assertEqual(f.read(), "{}\n")


if __name__ == "__main__":
    unittest.main()
