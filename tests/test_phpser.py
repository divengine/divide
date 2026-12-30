"""PHP's serialize() format in Python (divide.run.phpser), checked against PHP itself when php is there."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from divide.run import phpser

PHP = shutil.which("php")


def test_scalars_lists_and_maps_round_trip():
    value = {"name": "Peter", "age": 25, "ratio": 0.5, "ok": True, "none": None, "tags": ["a", "b"],
             "7": "seven", "nested": {"x": [1, {"y": "ñandú"}]}}
    data = phpser.dumps(value)
    assert data.startswith(b'a:8:{s:4:"name";s:5:"Peter";')
    assert b'i:7;s:5:"seven";' in data  # PHP's own key for "7"
    assert b's:7:"\xc3\xb1and\xc3\xba"' in data  # lengths in bytes
    assert phpser.loads(data) == value


def test_objects_and_opaque_values_are_read_not_written():
    data = b'O:7:"Contact":2:{s:4:"name";s:5:"Peter";s:8:"\x00*\x00email";s:3:"p@x";}'
    found = phpser.loads(data)
    assert found == phpser.PhpObject("Contact", {"name": "Peter", "\0*\0email": "p@x"})
    assert not phpser.writable(found)
    assert phpser.to_json_value(found) == {"@class": "Contact", "name": "Peter", "#email": "p@x"}
    assert phpser.loads(b"a:1:{i:0;E:11:\"Suit:Hearts\";}") == [phpser.PhpOpaque("E", 'E:11:"Suit:Hearts";')]
    with pytest.raises(ValueError):
        phpser.dumps(found)


def test_broken_data_says_so():
    with pytest.raises(phpser.PhpSerializeError):
        phpser.loads(b's:10:"short";')
    with pytest.raises(phpser.PhpSerializeError):
        phpser.loads(b"i:1;extra")


@pytest.mark.skipif(PHP is None, reason="php not in PATH")
def test_the_same_bytes_as_php():
    value = {"name": "Peter", "age": 25, "ratio": 0.1, "big": 12345678901, "ok": False, "none": None,
             "list": [1, 2.5, "x"], "10": "ten", "-3": "minus", "07": "zero-led", "ñ": "ü"}
    script = "echo serialize(json_decode(stream_get_contents(STDIN), true));"
    php = subprocess.run([PHP, "-r", script], input=json.dumps(value).encode(), capture_output=True, check=True).stdout
    assert phpser.dumps(value) == php
    back = subprocess.run([PHP, "-r", "echo json_encode(unserialize(stream_get_contents(STDIN)));"],
                          input=phpser.dumps(value), capture_output=True, check=True).stdout
    assert json.loads(back) == value
