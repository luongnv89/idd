#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): policy_source "file:<path>" means that file was read,
and an explicit --config naming a file that does not exist is exit 3 ("config
file not found").

Enforced at: src/shared/scripts/gi-secscan.py find_config, which returns an
explicit path only when it is a file, so load_overrides raises InvalidInput;
and read_security_config, where a found file that cannot be read is exit 4,
never an empty policy.

This test runs --config good.yml (pattern applies) and --config nope.yml, and
checks that the missing file is not reported as policy_source "file:nope.yml"
over a clean scan.  Exit 0 = the rule holds; exit 1 = regression.
"""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (hyphenated file name) as a module."""
    path = os.path.join(SCRIPTS, name + ".py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(name, args, stdin=b"", cwd=None, env=None):
    """Run the real script as a subprocess; return (exit, stdout, stderr)."""
    e = dict(os.environ)
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.pop("IDD_AUTO_MODE", None)
    if env:
        e.update(env)
    p = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, env=e,
    )
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def scratch():
    """A temp dir outside any git work tree (honours TMPDIR); callers remove it."""
    return tempfile.mkdtemp(prefix="idd-inv-")

def main():
    tmp = scratch()
    try:
        with open(os.path.join(tmp, "good.yml"), "w") as fh:
            fh.write('security:\n  extra_secret_value_pattern: "acme_live_[A-Za-z0-9]{24,}"\n')
        with open(os.path.join(tmp, "t.txt"), "wb") as fh:
            fh.write(b"acme_live_" + b"A" * 24 + b"\n")
        rc_ok, out_ok, _ = cli("gi-secscan", ["--config", "good.yml", "--quiet", "t.txt"], cwd=tmp)
        rc, out, err = cli("gi-secscan", ["--config", "nope.yml", "--quiet", "t.txt"], cwd=tmp)
        print("--config good.yml : exit %d %s" % (rc_ok, out_ok.strip()))
        print("--config nope.yml : exit %d %s %s" % (rc, out.strip(), last_line(err)))
        if rc != 3 or (out.strip() and json.loads(out)["policy_source"] == "file:nope.yml"):
            print("REGRESSION: a config file that does not exist is reported as the policy "
                  "source, the scan is clean, and the extension pattern never ran (expected exit 3)")
            return 1
        print("FIXED: a missing --config file is exit %d, never a policy source" % rc)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
