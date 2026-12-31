"""Exercise release gates with a local Docker stand-in. No network or registry credentials."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


PUBLISH = Path(__file__).resolve().parents[1] / "scripts/publish_adapter.sh"
FAKE = """docker() {
echo "$*" >> "$RUNNER_TEMP/commands"
case "$1 $2" in
  'login ghcr.io') cat >/dev/null ;;
  'buildx imagetools')
    if [[ "$3" == inspect && "${5:-}" != --raw ]]; then
      if [[ "$MODE" == exists ]]; then exit 0; fi
      if [[ "$MODE" == offline ]]; then echo 'registry unavailable' >&2; exit 1; fi
      echo "ERROR: $4: not found" >&2
      exit 1
    fi
    if [[ "${5:-}" == --raw ]]; then cat "$RUNNER_TEMP/index"; fi ;;
  'image inspect') echo "linux/${5#tested:} $GITHUB_SHA" ;;
  'push '*)
    if [[ "$2" == *amd64 ]]; then hash=a; else hash=b; fi
    printf 'version: digest: sha256:%s size: 100\n' "$(printf "$hash%.0s" {1..64})" ;;
esac
}
source "$1"
"""


class Publication(unittest.TestCase):
    def publish(self, mode="", version="adapter-v2.0.0"):
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path)
            members = [{"platform": {"os": "linux", "architecture": arch}, "digest": "sha256:" + char * 64}
                       for arch, char in [("amd64", "a"), ("arm64", "b")]]
            (folder / "index").write_text(json.dumps({"manifests": members[:1] if mode == "missing" else members}))
            env = dict(PATH=os.environ["PATH"], MODE=mode, GITHUB_REF_NAME=version,
                       RUNNER_TEMP=path, GITHUB_REPOSITORY_OWNER="Example", GITHUB_ACTOR="fixture",
                       GITHUB_SHA="f" * 40, GHCR_TOKEN="fixture")
            result = subprocess.run(["bash", "-c", FAKE, "test", str(PUBLISH)], env=env, capture_output=True, timeout=10)
            return result.returncode, (folder / "commands").read_text() if (folder / "commands").exists() else ""

    def test_publish_two_tested_digests_only(self):
        code, calls = self.publish()
        self.assertEqual(code, 0, calls)
        self.assertEqual(calls.count("push "), 2)
        self.assertIn("imagetools create -t ghcr.io/example/georelay-adapter:2.0.0 ", calls)
        self.assertNotIn("latest", calls)
        self.assertNotIn("docker build ", calls)
        self.assertNotEqual(self.publish("missing")[0], 0)

    def test_no_overwrite_no_implicit_release(self):
        for mode, tag in [("exists", "adapter-v2.0.0"), ("offline", "adapter-v2.0.0"), ("", "main"),
                          ("", "adapter-vlatest"), ("", "adapter-v2.0.0-bad")]:
            code, calls = self.publish(mode, tag)
            self.assertNotEqual(code, 0)
            self.assertNotIn("push ", calls)
