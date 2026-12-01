"""Exercise the shell staging failure path without SSH, package installs or downloads."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from benchmarks.mathcraft.common import ROOT


class StagingTests(unittest.TestCase):
    def test_missing_binary_stops_before_compilation_downloads_or_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            commands = base / "bin"
            commands.mkdir()
            stubs = {
                "module": "#!/bin/bash\nexit 0\n",
                "virtualenv": '#!/bin/bash\nmkdir -p "$2/bin"\ntouch "$2/bin/activate"\n',
                "python": r"""#!/bin/bash
printf '%s\n' "$*" >> "$TRACE"
if [[ "$*" == *"pip install"* ]]; then
  if [[ "$*" != *"--only-binary=:all:"* ]]; then
    printf 'SOURCE_BUILD\n' >> "$TRACE"
    exit 0
  fi
  if [[ "$*" == *" -r "* ]]; then
    printf 'MISSING_BINARY\n' >> "$TRACE"
    exit 1
  fi
fi
exit 0
""",
            }
            for name, text in stubs.items():
                path = commands / name
                path.write_text(text)
                path.chmod(0o755)
            trace = base / "trace"
            result = subprocess.run(
                ["/bin/bash", str(ROOT / "narval/stage.sh"), str(base / "work")],
                env=dict(
                    os.environ,
                    PATH=str(commands) + os.pathsep + os.environ["PATH"],
                    TRACE=str(trace),
                ),
                text=True,
                capture_output=True,
                timeout=20,
            )
            recorded = trace.read_text()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("MISSING_BINARY", recorded)
            self.assertNotIn("SOURCE_BUILD", recorded)
            self.assertNotIn("benchmarks.mathcraft stage", recorded)
            self.assertNotIn("benchmarks.mathcraft validate", recorded)
            self.assertNotIn("benchmarks.mathcraft preflight", recorded)


if __name__ == "__main__":
    unittest.main()
