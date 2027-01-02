"""CI only. Separate today's index response from the exact retained 4K bytes."""
import json
from pathlib import Path
import re
import unittest

import application_source_trust as source
from proposal import digest
from provenance import need

# Verified against all seven raw responses in Core #108 Actions artifact 18468075809.
# The historical serial and digest permit exact byte recovery without vendoring PyPI descriptions.
PINS = json.loads(Path(__file__).with_name("profile9-index-pins.json").read_bytes())
SERIAL = re.compile(rb'"last_serial":([0-9]{1,16})(?=[,}])')


def retained(raw, serial, pin):
    need(type(raw) is bytes and 0 < len(raw) <= source.MAX_INDEX, "INDEX_SIZE")
    matches = list(SERIAL.finditer(raw))
    need(len(matches) == 1, "INDEX_SERIAL_FIELD")
    match = matches[0]
    value = json.loads(raw)["last_serial"]
    need(type(value) is int and value >= serial and str(value).encode() == match[1], "INDEX_SERIAL")
    original = raw[:match.start(1)] + str(serial).encode() + raw[match.end(1):]
    need(digest(original) == pin, "INDEX_CHANGED_OUTSIDE_SERIAL")
    return original


def observations(rows, repositories, wheelhouse):
    need(set(PINS) == {row["filename"] for row in rows}, "INDEX_SELECTION")
    result = {}
    for row in rows:
        name = row["filename"]
        current = (repositories / name / "index.json").read_bytes()
        # Validate current wheel identity, type, size, SHA and non-yanked status
        # before deriving historical bytes. Never overwrite the live response.
        source.observe_index(current, row, (wheelhouse / name).stat().st_size)
        original = retained(current, *PINS[name])
        if original != current:
            print("APPLICATION_INDEX_SERIAL_ONLY", name, "live", digest(current), "retained", digest(original))
        result[name] = original
    return result


class IndexReplay(unittest.TestCase):
    def test_exact_or_newer_counter_only(self):
        old = b'{"last_serial":123,"info":{"name":"fixture"}}'
        for raw in (old, old.replace(b"123", b"4567")):
            self.assertEqual(retained(raw, 123, digest(old)), old)

    def test_reject_other_changes_ambiguous_or_older_counter(self):
        old = b'{"last_serial":123,"yanked":false}'
        for raw in (old.replace(b"123", b"122"), old.replace(b"123", b"1.23"),
                    old.replace(b"false", b"true"), old + b" ", old.replace(b"123", b'123,"last_serial":456')):
            with self.assertRaises(ValueError):
                retained(raw, 123, digest(old))


if __name__ == "__main__":
    unittest.main(verbosity=2)
