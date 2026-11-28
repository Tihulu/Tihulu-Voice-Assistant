# SPDX-License-Identifier: AGPL-3.0-only
"""Actual bounded pipes to a fixed disposable child; NOT a production runner.

No arbitrary executable/arguments, provider, shell, credentials or descendant
process claim. Only the direct synthetic child is killed/reaped on failure.
"""
import os
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import dataclass

from acp_cancel import Conversation, line
from acp_json import MAX_LINE, Refused

MODES = frozenset(("normal", "fragment", "permission", "bad_cancel", "partial",
                   "timeout", "eof_alive", "flood", "stderr_flood", "trailing", "nonzero",
                   "terminal_alive", "message_flood", "total_flood"))
MAX_STDOUT = 512 * 1024
MAX_STDERR = 16 * 1024
MAX_MESSAGES = 128
MAX_PENDING_WRITE = 64 * 1024


@dataclass(frozen=True)
class Outcome:
    status: str
    diagnostic: str | None
    returncode: int
    reaped: bool


class Fault(Exception):
    pass


def request(ident, method, params):
    return line({"jsonrpc": "2.0", "id": ident, "method": method, "params": params})


def run_fixture(mode, seconds=5.0):
    if mode not in MODES or not 0 < seconds <= 10:
        raise ValueError("fixture parameters")
    script = Path(__file__).resolve().with_name("stdio_peer_fixture.py")
    source = object()
    conversation = Conversation(source)
    diagnostic = None
    status = "fault"
    with tempfile.TemporaryDirectory(prefix="jarvis-acp-stdio-") as directory:
        child = subprocess.Popen(
            [sys.executable, "-I", "-S", "-u", str(script), mode],
            cwd=directory, env={"LC_ALL": "C"}, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            close_fds=True,
        )
        try:
            with selectors.DefaultSelector() as sel:
                pending = bytearray()
                outbound = bytearray()
                stdout_count = stderr_count = messages = 0
                deadline = time.monotonic() + seconds
                for stream in (child.stdin, child.stdout, child.stderr):
                    os.set_blocking(stream.fileno(), False)
                sel.register(child.stdout, selectors.EVENT_READ, "stdout")
                sel.register(child.stderr, selectors.EVENT_READ, "stderr")

                def queue(data):
                    if len(outbound) + len(data) > MAX_PENDING_WRITE:
                        raise Fault("write_limit")
                    if not outbound:
                        sel.register(child.stdin, selectors.EVENT_WRITE, "stdin")
                    outbound.extend(data)

                queue(request(0, "initialize", {"protocolVersion": 1, "clientCapabilities": {}}))
                while sel.get_map():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise Fault("timeout")
                    events = sel.select(remaining)
                    if not events:
                        raise Fault("timeout")
                    for key, _ in events:
                        if key.data == "stdin":
                            try:
                                sent = os.write(key.fd, outbound)
                            except BlockingIOError:
                                continue
                            if sent <= 0:
                                raise Fault("write")
                            del outbound[:sent]
                            if not outbound:
                                sel.unregister(child.stdin)
                                if diagnostic is not None:
                                    child.stdin.close()
                            continue
                        try:
                            data = os.read(key.fd, 4096)
                        except BlockingIOError:
                            continue
                        if not data:
                            sel.unregister(key.fileobj)
                            if key.data == "stdout":
                                if pending:
                                    raise Fault("partial")
                                if diagnostic is None:
                                    raise Fault("early_eof")
                            continue
                        if key.data == "stderr":
                            stderr_count += len(data)
                            if stderr_count > MAX_STDERR:
                                raise Fault("stderr_limit")
                            continue
                        stdout_count += len(data)
                        if stdout_count > MAX_STDOUT:
                            raise Fault("stdout_limit")
                        pending.extend(data)
                        while b"\n" in pending:
                            payload, _, tail = pending.partition(b"\n")
                            pending = bytearray(tail)
                            messages += 1
                            if messages > MAX_MESSAGES:
                                raise Fault("message_limit")
                            if len(payload) > MAX_LINE:
                                raise Fault("line_limit")
                            if outbound:
                                # Responses before the prior request/reply was
                                # fully written are not accepted in this fixture.
                                raise Fault("early_response")
                            decision = conversation.receive(source, bytes(payload))
                            if decision.event == "initialized":
                                conversation.expect_new_session(source)
                                queue(request(1, "session/new", {"cwd": directory, "mcpServers": []}))
                            elif decision.event == "ready":
                                conversation.prompt_sent(source)
                                queue(request(2, "session/prompt", {
                                    "sessionId": "fixture_1",
                                    "prompt": [{"type": "text", "text": "fixture"}]}))
                            elif decision.event in ("reported_done", "reported_failure"):
                                diagnostic = decision.event
                                if not child.stdin.closed:
                                    child.stdin.close()
                            for reply in decision.outbound:
                                queue(reply)
                        if len(pending) > MAX_LINE:
                            raise Fault("line_limit")
                if diagnostic is None or outbound:
                    raise Fault("incomplete")
                try:
                    code = child.wait(timeout=max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    raise Fault("timeout") from None
                status = "reported_and_reaped" if code == 0 else "nonzero"
        except Fault as exc:
            status = str(exc)
        except (Refused, OSError, ValueError):
            status = "protocol_or_io"
        finally:
            # A protocol result or EOF is not process exit. Reap the exact
            # directly spawned fixture even on parser error/timeout.
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
            for stream in (child.stdin, child.stdout, child.stderr):
                stream.close()
            conversation.eof(source)
        return Outcome(status, diagnostic, child.returncode, child.poll() is not None)


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux pipe fixture")
class StdioReference(unittest.TestCase):
    def check(self, mode, status, diagnostic=None, seconds=5.0):
        result = run_fixture(mode, seconds)
        self.assertEqual(result.status, status)
        self.assertEqual(result.diagnostic, diagnostic)
        self.assertTrue(result.reaped)
        if status == "reported_and_reaped":
            self.assertEqual(result.returncode, 0)
        return result

    def test_normal_and_fragmented_pipe(self):
        for mode in ("normal", "fragment"):
            self.check(mode, "reported_and_reaped", "reported_done")

    def test_permission_round_trip_never_selects_option(self):
        self.check("permission", "reported_and_reaped", "reported_failure")

    def test_success_after_cancel_refused(self):
        self.check("bad_cancel", "protocol_or_io")

    def test_partial_line_refused_and_child_reaped(self):
        self.check("partial", "partial")

    def test_timeout_kills_exact_child(self):
        result = self.check("timeout", "timeout", seconds=1.0)
        self.assertLess(result.returncode, 0)

    def test_eof_does_not_prove_exit(self):
        result = self.check("eof_alive", "early_eof")
        self.assertLess(result.returncode, 0)

    def test_stdout_line_and_stderr_flood_bounded(self):
        self.check("flood", "line_limit")
        self.check("stderr_flood", "stderr_limit")

    def test_terminal_report_is_not_success_on_nonzero_exit_or_trailing_data(self):
        self.check("nonzero", "nonzero", "reported_done")
        self.check("trailing", "protocol_or_io", "reported_done")

    def test_terminal_report_and_both_closed_pipes_do_not_prove_exit(self):
        result = self.check("terminal_alive", "timeout", "reported_done", seconds=2.0)
        self.assertLess(result.returncode, 0)

    def test_valid_message_flood_has_count_limit(self):
        self.check("message_flood", "message_limit")

    def test_valid_large_message_flood_has_total_byte_limit(self):
        self.check("total_flood", "stdout_limit")

    def test_no_arbitrary_fixture_commands(self):
        with self.assertRaises(ValueError):
            run_fixture("arbitrary")


if __name__ == "__main__":
    unittest.main()
