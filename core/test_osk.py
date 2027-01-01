import platform
import shutil
import subprocess
import unittest
from pathlib import Path

RUN = Path(__file__).resolve().parent.parent / "patches/system/macos12/rootfs/osk/test/run.sh"


@unittest.skipUnless(platform.system() == "Darwin" and shutil.which("xcrun"), "the on-screen keyboard test must be Mac compile on")
class OSKTests(unittest.TestCase):
    def test_visibility_and_motion(self):
        r = subprocess.run(["sh", str(RUN)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
