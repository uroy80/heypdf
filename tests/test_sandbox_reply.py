"""The sandbox child's reply is untrusted: it can carry data, never code, and it can't hold the parent up."""
from __future__ import annotations

import os
import pickle
import struct
import sys
import time

import numpy as np
import pytest

from app.core import errors, limits, sandbox


class _Call:
    def __init__(self, fn, *args):
        self.fn, self.args = fn, args

    def __reduce__(self):
        return self.fn, self.args


@pytest.mark.parametrize("value", [
    None, 1, "x", b"y", [1, (2.5, True)], {"a": {1, 2}}, frozenset({3}), bytearray(b"z"),
    limits.ClientInfo("k")])
def test_data_survives(value):
    assert sandbox._loads(pickle.dumps(value)) == value


def test_arrays_and_errors_survive():
    for array in (np.arange(12, dtype=np.uint8).reshape(3, 4), np.float32(2.5), np.zeros((2, 0))):
        assert np.array_equal(sandbox._loads(pickle.dumps(array)), array)
    err = sandbox._loads(pickle.dumps(errors.ToolError(422, "bad", hint=1)))
    assert (type(err), err.status, err.detail, err.extra) == (errors.ToolError, 422, "bad", {"hint": 1})
    assert isinstance(sandbox._loads(pickle.dumps(ValueError("v"))), ValueError)


@pytest.mark.parametrize("payload", [
    _Call(os.system, "true"), _Call(eval, "1+1"), _Call(getattr, "x", "upper"), _Call(__import__, "this"),
    _Call(sandbox.run_isolated, os.getpid), _Call(os.unlink, "/nonexistent")])
def test_code_is_refused(payload):
    with pytest.raises(pickle.UnpicklingError):
        sandbox._loads(pickle.dumps(payload))


def test_dotted_names_and_unloaded_modules_are_refused():
    sys.modules.pop("antigravity", None)
    for blob in (b"\x80\x04\x8c\x10app.core.sandbox\x8c\x09os.system\x93.", b"cantigravity\nfly\n."):
        with pytest.raises(pickle.UnpicklingError):
            sandbox._loads(blob)
    assert "antigravity" not in sys.modules


def _reply_with_code():
    return _Call(os.system, "true")


def _half_a_reply():
    import gc
    from multiprocessing.connection import Connection

    for conn in [o for o in gc.get_objects() if isinstance(o, Connection) and not o.closed and o.writable]:
        os.write(conn.fileno(), struct.pack("!i", 1000) + b"only the start")
    time.sleep(60)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="runs in the Linux image")
def test_a_hijacked_child_cannot_run_code_or_hang_the_parent():
    with pytest.raises(errors.ToolError):
        sandbox.run_isolated(_reply_with_code, timeout_s=20)
    started = time.monotonic()
    with pytest.raises(errors.ToolError):
        sandbox.run_isolated(_half_a_reply, timeout_s=2)
    assert time.monotonic() - started < 15


def test_ipv6_clients_are_limited_per_network():
    unit = limits.limit_unit
    assert unit("2001:db8:1:2::1") == unit("2001:db8:1:2:ffff::9") != unit("2001:db8:1:3::1")
    assert unit("203.0.113.7") == "203.0.113.7" and unit("::ffff:203.0.113.7") != unit("::ffff:203.0.113.8")
    assert unit("unknown") == "unknown"
