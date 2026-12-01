"""Bug #539 (fix 229d424): the secret scan flagged kebab-case identifiers containing "sk-".

Property: the `sk-` key rule fires exactly when the prefix starts a token. A
key glued to an identifier character is not a key; the same key after a
delimiter, a %XX byte or an escaped \\n, \\r, \\t is always found.
"""

import re
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import load, prop, run, text  # noqa: E402

FIX = "229d424"
FILES = ["src/shared/scripts/gi-secscan.py"]

secscan = load("src/shared/scripts/gi-secscan.py")
PATTERN = re.compile(secscan.SECRET_VALUE_PATTERN)
IDENT = string.ascii_letters + string.digits + "_-"
KEY_BODY = string.ascii_letters + string.digits


def key(rnd):
    return "sk-" + rnd.choice(["", "proj-"]) + text(rnd, KEY_BODY, 20, 40)


@prop()
def sk_inside_an_identifier_is_not_a_key(rnd):
    # Lowercase words only, so no other key prefix (AKIA…, ghp_…) can appear.
    word = text(rnd, string.ascii_lowercase, 1, 8) + key(rnd).lower()
    assert not PATTERN.search(word), f"identifier flagged as a secret: {word!r}"


@prop()
def sk_key_after_a_delimiter_is_found(rnd):
    delimiter = rnd.choice(["", " ", "=", ": ", '"', "'", "\t", "%20", "%3D", "\\n", "\\r", "\\t", "(", ","])
    secret = key(rnd)
    line = text(rnd, string.ascii_lowercase, 0, 6) + delimiter + secret if delimiter else secret
    found = PATTERN.search(line)
    assert found and found.group(0) == secret, f"key missed in {line!r}"


run()
