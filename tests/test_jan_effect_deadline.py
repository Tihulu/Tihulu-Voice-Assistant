# SPDX-License-Identifier: AGPL-3.0-only
"""Reject new Jan effects after an observable monotonic operation deadline."""
import asyncio
import builtins
import json
import unittest
from unittest.mock import Mock, patch
from tihulu_jarvis.voice.jan import AcceptedWithoutReply, Jan, StreamNotWritten, UnconfirmedReply
from tihulu_jarvis.voice.m1 import Hold, Message


class JanEffectDeadlineTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, mode, late=None, *, revoke=False):
        # Move the event-loop clock forward at a controlled boundary instead
        # of depending on a scheduler race or a millisecond wall-clock sleep.
        loop = asyncio.get_running_loop()
        original_time = loop.time
        offset = 0
        allowed = True
        writes, deltas, closed, connects = [], [], [], []
        def expire():
            nonlocal offset, allowed
            offset += 20
            if revoke:
                allowed = False
        def checkpoint():
            if not allowed:
                raise Hold("fixture_revoked")
        if mode == "stream":
            payload = b"".join(b"data: " + json.dumps(
                {"choices": [{"delta": {"content": piece}}]}).encode() + b"\n\n"
                for piece in ("First", " second")) + b"data: [DONE]\n\n"
        elif mode == "models":
            payload = json.dumps({"data": [{"id": "fixture"}]}).encode()
        else:
            payload = json.dumps({"choices": [{"message": {
                "role": "assistant", "content": "First second"}}]}).encode()
        class Reader(asyncio.StreamReader):
            async def read(self, n=-1):
                if late == "read":
                    expire()
                return await super().read(n)
        class Writer:
            def write(self, data):
                writes.append(data)
            async def drain(self):
                if late == "drain":
                    expire()
            def close(self):
                closed.append(True)
        async def connect():
            connects.append(True)
            reader = Reader()
            reader.feed_data(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n"
                             % len(payload) + payload)
            reader.feed_eof()
            if late == "connect":
                expire()
            return reader, Writer()
        def publish(piece):
            deltas.append(piece)
            if late == "callback" or (late == "last_delta" and piece == " second"):
                expire()
        client = Jan("http://127.0.0.1:1", "fixture", timeout=10,
                     checkpoint=checkpoint)
        async def request():
            if mode == "models":
                return await client.models()
            return await client.chat((Message("user", "synthetic"),),
                                     on_delta=publish if mode == "stream" else None)
        with patch.object(loop, "time", side_effect=lambda: original_time() + offset), \
             patch.object(client, "_connect", side_effect=connect):
            if late:
                with self.assertRaisesRegex(Hold, "fixture_revoked" if revoke else "jan_timeout") as failure:
                    await request()
                expected = Hold
                if mode == "stream" and not revoke:
                    expected = StreamNotWritten if late == "connect" else UnconfirmedReply
                self.assertIs(type(failure.exception), expected)
            else:
                result = await request()
                self.assertEqual(result, ("fixture",) if mode == "models" else "First second")
        self.assertEqual(connects, [True])
        self.assertEqual(closed, [True])
        self.assertEqual(client._slots._value, 2)
        self.assertEqual(len(writes), 0 if late == "connect" else 1)
        expected = [] if mode != "stream" or late in ("connect", "drain", "read") else (
            ["First"] if late == "callback" else ["First", " second"])
        self.assertEqual(deltas, expected)

    async def test_full_late_connect_no_write(self):
        await self.exercise("full", "connect")

    async def test_stream_late_connect_no_write_or_delta(self):
        await self.exercise("stream", "connect")

    async def test_discovery_late_connect_no_write(self):
        await self.exercise("models", "connect")

    async def test_stream_late_drain_no_delta(self):
        await self.exercise("stream", "drain")

    async def test_concurrent_timeouts_in_drain_and_connect_are_distinct(self):
        draining = asyncio.Event()
        writer = Mock(spec=asyncio.StreamWriter)

        async def drain():
            draining.set()
            await asyncio.Future()

        async def connect():
            if draining.is_set():
                await asyncio.Future()
            return asyncio.StreamReader(), writer

        writer.drain.side_effect = drain
        client = Jan("http://127.0.0.1:1", "fixture", timeout=.25)
        messages = (Message("user", "synthetic"),)
        with patch.object(client, "_connect", side_effect=connect) as opens:
            written = asyncio.create_task(client.chat(messages, on_delta=self.fail))
            await asyncio.wait_for(draining.wait(), 1)
            after, before = await asyncio.gather(written, client.chat(messages, on_delta=self.fail),
                                                 return_exceptions=True)
        self.assertIs(type(after), UnconfirmedReply)
        self.assertIs(type(before), StreamNotWritten)
        self.assertFalse(before.disconnected)
        self.assertEqual((str(after), str(before)), ("jan_timeout", "jan_timeout"))
        self.assertEqual(opens.await_count, 2)
        writer.write.assert_called_once()
        writer.close.assert_called_once()

    async def test_reset_during_drain_is_unconfirmed_but_http_refusal_is_specific(self):
        client = Jan("http://127.0.0.1:1", "fixture")
        for reset, kind, reason in ((True, UnconfirmedReply, "jan_unavailable"),
                                    (False, Hold, "jan_http_403")):
            with self.subTest(reason=reason):
                writer = Mock(spec=asyncio.StreamWriter)
                reader = asyncio.StreamReader()
                if reset:
                    writer.drain.side_effect = ConnectionResetError
                else:
                    reader.feed_data(b"HTTP/1.1 403 Forbidden\r\n\r\n")
                    reader.feed_eof()
                with patch.object(client, "_connect", return_value=(reader, writer)):
                    with self.assertRaisesRegex(Hold, reason) as failure:
                        await client.chat((Message("user", "synthetic"),), on_delta=self.fail)
                self.assertIs(type(failure.exception), kind)
                writer.write.assert_called_once()
                writer.close.assert_called_once()

    async def test_refusal_at_connect_and_at_write_have_different_delivery_evidence(self):
        client = Jan("http://127.0.0.1:1", "fixture")
        for at_write, kind in ((False, StreamNotWritten), (True, UnconfirmedReply)):
            with self.subTest(at_write=at_write):
                writer = Mock(spec=asyncio.StreamWriter)
                refusal = ConnectionRefusedError("private connection details")
                writer.write.side_effect = refusal
                async def connect():
                    if not at_write:
                        raise refusal
                    return asyncio.StreamReader(), writer
                with patch.object(client, "_connect", side_effect=connect) as opens:
                    with self.assertRaises(kind) as failure:
                        await client.chat((Message("user", "synthetic"),), on_delta=self.fail)
                self.assertEqual(failure.exception.args, ("jan_unavailable",))
                self.assertIsNone(failure.exception.__context__)
                self.assertIsNone(failure.exception.__cause__)
                if not at_write:
                    self.assertTrue(failure.exception.disconnected)
                self.assertEqual(writer.write.call_count, int(at_write))
                self.assertEqual(writer.close.call_count, int(at_write))
                writer.drain.assert_not_awaited()
                opens.assert_awaited_once()

    async def test_plain_drain_oserror_is_uncertain(self):
        client = Jan("http://127.0.0.1:1", "fixture")
        writer = Mock(spec=asyncio.StreamWriter)
        writer.drain.side_effect = OSError("private drain details")
        with patch.object(client, "_connect", return_value=(asyncio.StreamReader(), writer)):
            with self.assertRaisesRegex(UnconfirmedReply, "^jan_unavailable$") as caught:
                await client.chat((Message("user", "fixture"),), on_delta=self.fail)
        self.assertIsNone(caught.exception.__context__)
        writer.write.assert_called_once()

    async def test_close_oserror_never_replaces_observed_head_or_cancellation(self):
        client = Jan("http://127.0.0.1:1", "fixture")
        for head, kind, reason in ((b"HTTP/1.1 202 Accepted\r\n\r\n", AcceptedWithoutReply, "jan_http_202"),
                                   (b"HTTP/1.1 202 Accepted\r\nLocation: /private", UnconfirmedReply, "jan_invalid_http"),
                                   (None, asyncio.CancelledError, None)):
            with self.subTest(kind=kind):
                reader, writer = asyncio.StreamReader(), Mock(spec=asyncio.StreamWriter)
                writing = asyncio.Event()
                writer.write.side_effect = lambda _: writing.set()
                writer.close.side_effect = OSError("private cleanup details")
                if head is not None:
                    reader.feed_data(head)
                    reader.feed_eof()
                with patch.object(client, "_connect", return_value=(reader, writer)):
                    task = asyncio.create_task(client.chat((Message("user", "fixture"),), on_delta=self.fail))
                    await writing.wait()
                    if head is None:
                        task.cancel()
                    with self.assertRaises(kind) as caught:
                        await task
                if reason:
                    self.assertEqual(caught.exception.args, (reason,))
                    self.assertIsNone(caught.exception.__context__)
                writer.close.assert_called_once()

    async def test_only_the_observing_post_owns_a_complete_or_interrupted_202(self):
        client = Jan("http://127.0.0.1:1", "fixture")
        for end, kind in ((b"\r\n", AcceptedWithoutReply), (b"Location: /fixture", UnconfirmedReply)):
            with self.subTest(kind=kind):
                reader, writer = asyncio.StreamReader(), Mock(spec=asyncio.StreamWriter)
                reader.feed_data(b"HTTP/1.1 202 Accepted\r\n" + end)
                reader.feed_eof()
                key = object()
                with patch.object(client, "_connect", return_value=(reader, writer)):
                    with self.assertRaises(kind) as observed:
                        await client.chat((Message("user", "fixture"),), on_delta=self.fail, _attempt_key=key)
                self.assertTrue(observed.exception.belongs_to(key))
                self.assertFalse(observed.exception.belongs_to(object()))
                writer.write.assert_called_once()

    async def test_observer_errors_leave_a_200_stream_with_their_original_identity(self):
        client = Jan("http://127.0.0.1:1", "fixture")
        errors = [OSError("observer failed")]
        if hasattr(builtins, "ExceptionGroup"):
            errors.append(builtins.ExceptionGroup("observer failed", [RuntimeError("child")]))
        for error in errors:
            with self.subTest(kind=type(error)):
                reader, writer = asyncio.StreamReader(), Mock(spec=asyncio.StreamWriter)
                reader.feed_data(b'HTTP/1.1 200 OK\r\n\r\ndata: {"choices":[{"delta":{"content":"Hello"}}]}\n\n')
                with patch.object(client, "_connect", return_value=(reader, writer)):
                    with self.assertRaises(type(error)) as observed:
                        await client.chat((Message("user", "fixture"),), on_delta=Mock(side_effect=error))
                self.assertIs(observed.exception, error)
                writer.write.assert_called_once()
                writer.close.assert_called_once()

    async def test_only_a_complete_valid_202_head_acknowledges_the_streaming_post(self):
        status = b"HTTP/1.1 202 Accepted\r\n"
        client = Jan("http://127.0.0.1:1", "fixture", timeout=1)
        messages = (Message("user", "synthetic"),)
        for case, head, acknowledged in (
                ("held body", status + b"Location: /fixture\r\nContent-Length: 42\r\n\r\n", True),
                ("empty headers", b"HTTP/1.0 202 \r\n\r\n", True),
                ("extension header", status + b"X_Queue: \tready\r\n\r\n", True),
                ("encoded held body", status + b"Content-Encoding: gzip\r\n"
                 b'Transfer-Encoding: fixture; note="x,y", chunked\r\n\r\n', True),
                ("split coding lists", status + b"Content-Encoding: gzip\r\nContent-Encoding: br\r\n"
                 b'Transfer-Encoding: fixture; note="x,\\"y"\r\nTransfer-Encoding: CHUNKED\r\n\r\n', True),
                ("joined coding lists", status + b"Content-Encoding: gzip, br\r\n"
                 b'Transfer-Encoding: fixture; note="x,\\"y", CHUNKED\r\n\r\n', True),
                ("empty list members", status + b"Content-Encoding: , gzip, , br,\r\n"
                 b"Transfer-Encoding: , gzip, , chunked, ,\r\n\r\n", True),
                ("no real coding", status + b"Content-Encoding: , ,\r\n\r\n", False),
                ("coding after chunked and empty members", status + b"Transfer-Encoding: chunked, , gzip\r\n\r\n", False),
                ("HTTP/1.0 transfer coding", b"HTTP/1.0 202 Accepted\r\nTransfer-Encoding: chunked\r\n\r\n", False),
                ("large unread body", status + b"Content-Length: 98765432109\r\n\r\n", True),
                ("partial status", b"HTTP/1.1 202 Accept", False),
                ("status only", status, False),
                ("missing status separator", b"HTTP/1.1 202\r\n\r\n", False),
                ("invalid reason", b"HTTP/1.1 202 Accepted\x7f\r\n\r\n", False),
                ("partial field", status + b"Location: /fixture\r", False),
                ("missing terminator", status + b"Location: /fixture\r\n", False),
                ("bad field name", status + b"Bad field: value\r\n\r\n", False),
                ("control in field", status + b"Location: /fixture\x00\r\n\r\n", False),
                ("bad length", status + b"Content-Length: -1\r\n\r\n", False),
                ("duplicate length", status + b"Content-Length: 3\r\n" * 2 + b"\r\n", False),
                ("ambiguous framing", status + b"Content-Length: 3\r\nTransfer-Encoding: chunked\r\n\r\n", False),
                ("invalid transfer coding", status + b"Transfer-Encoding: ?\r\n\r\n", False),
                ("repeated chunked coding", status + b"Transfer-Encoding: chunked, chunked\r\n\r\n", False),
                ("split nonfinal chunked", status + b"Transfer-Encoding: chunked\r\nTransfer-Encoding: gzip\r\n\r\n", False),
                ("parameterized chunked", status + b"Transfer-Encoding: chunked; x=y\r\n\r\n", False),
                ("unfinished quoted parameter", status + b'Transfer-Encoding: gzip; x="a,b\r\n\r\n', False),
                ("over header count", status + b"X: y\r\n" * 129 + b"\r\n", False),
                ("over header budget", status + (b"X:" + b"y" * 4090 + b"\r\n") * 5 + b"\r\n", False)):
            with self.subTest(case=case):
                reader, writer = asyncio.StreamReader(), Mock(spec=asyncio.StreamWriter)
                reader.feed_data(head)
                if not acknowledged:
                    reader.feed_eof()
                with patch.object(client, "_connect", return_value=(reader, writer)) as connect:
                    # assertRaises discards the traceback before the test can inspect it.
                    try:
                        await client.chat(messages, on_delta=self.fail)
                    except Hold as exc:
                        self.assertIs(type(exc), AcceptedWithoutReply if acknowledged else UnconfirmedReply)
                        self.assertEqual(str(exc), "jan_http_202" if acknowledged else "jan_invalid_http")
                        self.assertIsNone(exc.__context__)
                        self.assertIsNone(exc.__cause__)
                        trace = exc.__traceback__
                        while trace is not None:
                            frame = trace.tb_frame
                            if frame.f_globals.get("__name__") == "tihulu_jarvis.voice.jan":
                                self.assertEqual(frame.f_code.co_name, "chat")
                                self.assertEqual(frame.f_locals["attempt"].outcome, (type(exc), str(exc)))
                            trace = trace.tb_next
                    else:
                        self.fail("An incomplete chat turn returned a reply")
                connect.assert_awaited_once()
                writer.write.assert_called_once()
                writer.close.assert_called_once()

    async def test_stream_preserves_a_custom_live_authority_hold_from_delta(self):
        class PermissionEnded(Hold):
            def __init__(self, reason, scope):
                super().__init__(reason)
                self.scope = scope

        denial = PermissionEnded("jan_invalid_response", object())
        def denied(_piece):
            raise denial

        reader, writer = asyncio.StreamReader(), Mock(spec=asyncio.StreamWriter)
        reader.feed_data(b'HTTP/1.1 200 OK\r\n\r\ndata: {"choices":[{"delta":{"content":"Ready"}}]}\n\n')
        client = Jan("http://127.0.0.1:1", "fixture")
        with patch.object(client, "_connect", return_value=(reader, writer)):
            with self.assertRaises(PermissionEnded) as failure:
                await client.chat((Message("user", "synthetic"),), on_delta=denied)
        self.assertIs(failure.exception, denial)
        writer.close.assert_called_once()

    async def test_202_header_completed_after_deadline_is_still_unconfirmed(self):
        loop = asyncio.get_running_loop()
        clock = loop.time
        offset = 0

        class Reader(asyncio.StreamReader):
            async def readline(self):
                nonlocal offset
                field = await super().readline()
                if field == b"\r\n":
                    offset = 20
                return field

        client = Jan("http://127.0.0.1:1", "fixture", timeout=10)
        reader, writer = Reader(), Mock(spec=asyncio.StreamWriter)
        reader.feed_data(b"HTTP/1.1 202 Accepted\r\nLocation: /fixture\r\n\r\n")
        with patch.object(loop, "time", side_effect=lambda: clock() + offset), \
                patch.object(client, "_connect", return_value=(reader, writer)):
            with self.assertRaisesRegex(UnconfirmedReply, "jan_timeout"):
                await client.chat((Message("user", "synthetic"),), on_delta=self.fail)
        writer.write.assert_called_once()
        writer.close.assert_called_once()

    async def test_status_only_202_keeps_ordinary_http_handling_outside_streaming_chat(self):
        client = Jan("http://127.0.0.1:1", "fixture", timeout=1)
        for operation in (client.models, lambda: client.chat((Message("user", "synthetic"),))):
            reader, writer = asyncio.StreamReader(), Mock(spec=asyncio.StreamWriter)
            reader.feed_data(b"HTTP/1.1 202 Accepted\r\n")
            with patch.object(client, "_connect", return_value=(reader, writer)):
                with self.assertRaisesRegex(Hold, "jan_http_202") as failure:
                    await operation()
            self.assertIs(type(failure.exception), Hold)
            writer.close.assert_called_once()

    async def test_stream_late_read_no_delta(self):
        await self.exercise("stream", "read")

    async def test_stream_callback_crosses_deadline_no_next_delta(self):
        await self.exercise("stream", "callback")

    async def test_deadline_after_last_delta_rejects_late_completion(self):
        await self.exercise("stream", "last_delta")

    async def delayed_handoff(self, *, status=200, revoke=False, cancel=False):
        loop = asyncio.get_running_loop()
        original_time = loop.time
        late = False

        def after_close():
            nonlocal late
            late = True
            if cancel:
                task.cancel()

        def checkpoint():
            if late and revoke:
                raise Hold("fixture_revoked")

        reader = asyncio.StreamReader()
        reader.feed_data({
            200: b'HTTP/1.1 200 OK\r\n\r\ndata: {"choices":[{"delta":{"content":"Ready"}}]}\n\ndata: [DONE]\n\n',
            202: b"HTTP/1.1 202 Accepted\r\n\r\n",
            403: b"HTTP/1.1 403 Forbidden\r\n\r\n",
        }[status])
        reader.feed_eof()
        writer = Mock(spec=asyncio.StreamWriter)
        writer.close.side_effect = lambda: loop.call_soon(after_close)
        client = Jan("http://127.0.0.1:1", "fixture", timeout=10, checkpoint=checkpoint)
        deltas = []
        with patch.object(loop, "time", side_effect=lambda: original_time() + (20 if late else 0)), \
             patch.object(client, "_connect", return_value=(reader, writer)):
            task = asyncio.create_task(client.chat((Message("user", "synthetic"),), on_delta=deltas.append))
            try:
                return await task
            finally:
                self.assertTrue(late)
                self.assertEqual(deltas, ["Ready"] if status == 200 else [])

    async def test_late_waiter_preserves_on_time_reply_and_http_refusal(self):
        self.assertEqual(await self.delayed_handoff(), "Ready")
        with self.assertRaisesRegex(Hold, "jan_http_403") as failure:
            await self.delayed_handoff(status=403)
        self.assertIs(type(failure.exception), Hold)
        with self.assertRaisesRegex(AcceptedWithoutReply, "jan_http_202"):
            await self.delayed_handoff(status=202)

    async def test_revocation_and_cancellation_override_on_time_outcome(self):
        for status in (200, 202, 403):
            with self.subTest(status=status):
                with self.assertRaisesRegex(Hold, "fixture_revoked") as failure:
                    await self.delayed_handoff(status=status, revoke=True)
                self.assertIs(type(failure.exception), Hold)
                with self.assertRaises(asyncio.CancelledError):
                    await self.delayed_handoff(status=status, cancel=True)

    async def test_revocation_priority_no_write(self):
        await self.exercise("full", "connect", revoke=True)

    async def test_revocation_priority_no_delta(self):
        await self.exercise("stream", "read", revoke=True)

    async def test_full_authorized_before_deadline(self):
        await self.exercise("full")

    async def test_stream_authorized_before_deadline(self):
        await self.exercise("stream")

    async def test_discovery_authorized_before_deadline(self):
        await self.exercise("models")
