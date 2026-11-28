# SPDX-License-Identifier: AGPL-3.0-only
"""Fixed synthetic child for Linux stdio tests only. No provider, tools or spawn."""
import json
import os
import sys
import time


def expect(value):
    if json.loads(sys.stdin.buffer.readline()) != value:
        raise SystemExit(3)


def emit(value, fragmented=False):
    data = json.dumps(value, separators=(",", ":")).encode() + b"\n"
    if fragmented:
        for i in range(0, len(data), 7):
            sys.stdout.buffer.write(data[i:i + 7])
            sys.stdout.buffer.flush()
    else:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()


def response(ident, result):
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def main(mode):
    expect({"jsonrpc": "2.0", "id": 0, "method": "initialize",
            "params": {"protocolVersion": 1, "clientCapabilities": {}}})
    if mode == "early_eof":
        return
    if mode == "bad_init":
        emit(response(0, {"protocolVersion": 2}))
        return
    if mode == "init_alive":
        time.sleep(60)
        return
    emit(response(0, {"protocolVersion": 1}), mode == "fragment")
    expect({"jsonrpc": "2.0", "id": 1, "method": "session/new",
            "params": {"cwd": os.getcwd(), "mcpServers": []}})
    if mode == "bad_session":
        emit(response(1, {"sessionId": "foreign_fixture"}))
        return
    if mode == "session_alive":
        os.close(1)
        time.sleep(60)
        return
    emit(response(1, {"sessionId": "fixture_1"}), mode == "fragment")
    expect({"jsonrpc": "2.0", "id": 2, "method": "session/prompt",
            "params": {"sessionId": "fixture_1", "prompt": [{"type": "text", "text": "fixture"}]}})
    if mode == "timeout":
        time.sleep(60)
        return
    if mode == "eof_alive":
        os.close(1)
        time.sleep(60)
        return
    if mode == "partial":
        os.write(1, b'{"jsonrpc":"2.0"')
        return
    if mode == "flood":
        while True:
            os.write(1, b"x" * 4096)
    if mode == "stderr_flood":
        while True:
            os.write(2, b"x" * 4096)
    if mode in ("message_flood", "total_flood"):
        size = 0 if mode == "message_flood" else 16384
        for _ in range(200):
            emit({"jsonrpc": "2.0", "method": "session/update",
                  "params": {"sessionId": "fixture_1", "update": {
                      "sessionUpdate": "agent_message_chunk",
                      "content": {"type": "text", "text": "x" * size}}}})
        return
    if mode in ("permission", "bad_cancel", "cancel_count_exact", "cancel_count_excess",
                "cancel_bytes_exact", "cancel_bytes_excess"):
        emit({"jsonrpc": "2.0", "id": 7, "method": "session/request_permission",
              "params": {"sessionId": "fixture_1", "toolCall": {"toolCallId": "fixture_call"},
                         "options": [{"optionId": "allow", "name": "Allow", "kind": "allow_once"}]}})
        expect({"jsonrpc": "2.0", "method": "session/cancel",
                "params": {"sessionId": "fixture_1"}})
        expect(response(7, {"outcome": {"outcome": "cancelled"}}))
        cases = {"cancel_count_exact": (0, 64), "cancel_count_excess": (0, 65),
                 "cancel_bytes_exact": (16384, 16), "cancel_bytes_excess": (16384, 17)}
        size, count = cases.get(mode, (0, 0))
        for _ in range(count):
            emit({"jsonrpc": "2.0", "method": "session/update",
                  "params": {"sessionId": "fixture_1", "update": {
                      "sessionUpdate": "agent_message_chunk",
                      "content": {"type": "text", "text": "x" * size}}}})
        emit(response(2, {"stopReason": "end_turn" if mode == "bad_cancel" else "cancelled"}))
        return
    emit({"jsonrpc": "2.0", "method": "session/update",
          "params": {"sessionId": "fixture_1", "update": {"sessionUpdate": "agent_message_chunk",
                     "content": {"type": "text", "text": "fixture"}}}}, mode == "fragment")
    emit(response(2, {"stopReason": "end_turn"}), mode == "fragment")
    if mode == "trailing":
        emit(response(2, {"stopReason": "end_turn"}))
    if mode == "nonzero":
        raise SystemExit(4)
    if mode == "terminal_alive":
        os.close(1)
        os.close(2)
        time.sleep(60)


if __name__ == "__main__":
    main(sys.argv[1])
