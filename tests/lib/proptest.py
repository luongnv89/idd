"""Stdlib-only property-test harness for tests/properties/.

A property is a function taking one seeded `random.Random`; it draws its own
input and asserts something that must hold for every draw. `run()` calls each
registered property with `EXAMPLES` different seeds. Seeds derive from the
property name and the case index, so every run draws the same inputs.

Exit codes of a property file:
  0  every property held on every case
  1  a property was falsified (an AssertionError): the counterexample is printed
  2  the property could not be evaluated (any other exception)

Code under test is loaded from IDD_PROP_ROOT (default: the repository root), so
`verify_revert.py` can point the same property at a tree with a fix reverted.
"""

from __future__ import annotations

import importlib.util
import os
import random
import sys
import traceback
from pathlib import Path
from typing import Callable

# Loading a script must not leave __pycache__ beside it in the tree under test.
sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
ROOT = Path(os.environ.get("IDD_PROP_ROOT") or REPO_ROOT)
EXAMPLES = 200

_PROPS: list[tuple[str, int, Callable[[random.Random], None]]] = []


def load(rel_path: str):
    """Import the script at rel_path (under ROOT) as a module, without running main()."""
    path = ROOT / rel_path
    name = "prop_" + path.stem.replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def prop(examples: int = EXAMPLES):
    """Register a property; `examples` is the number of seeded cases to run."""

    def register(fn: Callable[[random.Random], None]):
        _PROPS.append((fn.__name__, examples, fn))
        return fn

    return register


def text(rnd: random.Random, alphabet: str, lo: int = 0, hi: int = 12) -> str:
    return "".join(rnd.choice(alphabet) for _ in range(rnd.randint(lo, hi)))


def run() -> None:
    """Run every registered property; exit 0, 1 (falsified) or 2 (error)."""
    for name, examples, fn in _PROPS:
        for case in range(examples):
            seed = f"{name}:{case}"
            try:
                fn(random.Random(seed))
            except AssertionError as exc:
                print(f"  ✗ {name}: falsified at case {case} (seed {seed!r})")
                print(f"    {exc}")
                sys.exit(1)
            except Exception:  # noqa: BLE001 - reported as "could not evaluate"
                print(f"  ✗ {name}: error at case {case} (seed {seed!r})")
                traceback.print_exc()
                sys.exit(2)
        print(f"  ✓ {name}: held on {examples} cases")
    if not _PROPS:
        print("  ✗ no property registered")
        sys.exit(2)
    sys.exit(0)
