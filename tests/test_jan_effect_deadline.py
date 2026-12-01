# SPDX-License-Identifier: AGPL-3.0-only
"""Reject new Jan effects after an observable monotonic operation deadline."""
import asyncio
import json
import unittest
from unittest.mock import Mock, patch
from tihulu_jarvis.voice.jan import Jan, UnconfirmedReply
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
                uncertain = mode == "stream" and late != "connect" and not revoke
                self.assertIs(type(failure.exception), UnconfirmedReply if uncertain else Hold)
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
        self.assertIs(type(before), Hold)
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

    async def test_stream_late_read_no_delta(self):
        await self.exercise("stream", "read")

    async def test_stream_callback_crosses_deadline_no_next_delta(self):
        await self.exercise("stream", "callback")

    async def test_deadline_after_last_delta_rejects_late_completion(self):
        await self.exercise("stream", "last_delta")

    async def delayed_handoff(self, *, refused=False, revoke=False, cancel=False):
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
        reader.feed_data(b"HTTP/1.1 403 Forbidden\r\n\r\n" if refused else
                         b'HTTP/1.1 200 OK\r\n\r\ndata: {"choices":[{"delta":{"content":"Ready"}}]}\n\n'
                         b'data: [DONE]\n\n')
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
                self.assertEqual(deltas, [] if refused else ["Ready"])

    async def test_late_waiter_preserves_on_time_reply_and_http_refusal(self):
        self.assertEqual(await self.delayed_handoff(), "Ready")
        with self.assertRaisesRegex(Hold, "jan_http_403") as failure:
            await self.delayed_handoff(refused=True)
        self.assertIs(type(failure.exception), Hold)

    async def test_revocation_and_cancellation_override_on_time_outcome(self):
        for refused in (False, True):
            with self.subTest(refused=refused):
                with self.assertRaisesRegex(Hold, "fixture_revoked") as failure:
                    await self.delayed_handoff(refused=refused, revoke=True)
                self.assertIs(type(failure.exception), Hold)
                with self.assertRaises(asyncio.CancelledError):
                    await self.delayed_handoff(refused=refused, cancel=True)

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
