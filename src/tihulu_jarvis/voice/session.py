# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""One local session, with epoch checks across every asynchronous turn."""
import asyncio
import re
import json

from .. import attachments
from .jan import LIMIT, Jan, StreamDelivery, StreamNotWritten

from .m1 import Hold, LANGUAGES, LanguageContext, Message, complete_turn, lexical_identifier, route_language, valid_response


class UnsentTurn(StreamNotWritten):
    """The first streaming request for this typed turn never entered write()."""


class Session:
    def __init__(self):
        self.epoch, self.history, self.context = 0, (), LanguageContext()
        self.active = None
        self._history_route = None
        self.has_attachment_history = False
        self._invalidated = False

    def invalidate(self, clear=False):
        """Return the task that received a new cancellation request, if any."""
        requested = None
        if not self._invalidated:
            self._invalidated = True
            self.epoch += 1
            if self.active is not None and self.active.cancel():
                requested = self.active
        if clear:
            self.history, self.context = (), LanguageContext()
            self._history_route = None
            self.has_attachment_history = False
        return requested

    def own(self, run, *, loop=None):
        if self.active is not None and not self.active.done():
            raise Hold("operation_busy")
        self.epoch += 1
        self._invalidated = False
        self.active = (loop or asyncio.get_running_loop()).create_task(run(self.epoch))
        return self.active

    def check(self, epoch):
        if epoch != self.epoch:
            raise Hold("turn_cancelled")

    def require_route(self, route):
        """A prior conversation may not silently cross a changed trust route.

        The trusted caller supplies an immutable route identity; it is not
        taken from model output. Unbound standalone sessions retain their
        existing contract. Desktop turns must supply a route on every reply.
        """
        if self.history and route != self._history_route:
            raise Hold("conversation_route_changed_end_conversation")

    def prepare_text(self, user, *, attachment=None, model=None):
        """Validate the trusted composer independently from untrusted file data.

        Bound the complete UTF-8 wire request including history and both retry
        instructions before the UI consumes a draft. A standalone caller with
        no model ID reserves the worst-case space for a valid 256-char ID.
        """
        decision = route_language(user, self.context)
        content = user
        if attachment is not None:
            if not isinstance(attachment, attachments.Attachment):
                raise Hold("attachment_not_text")
            content += "\n\n" + attachments.prompt_block(attachment.checked())
        message = Message("user", content)
        for attempt in range(2):
            system = self._text_instruction(decision, attempt)
            request = (Message("system", system), *self.history, message)
            # Same serialization as the Jan transport; false is one byte
            # longer than true, so this covers both streaming and full replies.
            payload = {"model": model if isinstance(model, str) else "\U0001f600" * 256,
                       "stream": False,
                       "messages": [{"role": m.role, "content": m.content} for m in request]}
            try:
                size = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
            except (UnicodeError, ValueError, TypeError):
                raise Hold("invalid_input") from None
            if size > LIMIT:
                raise Hold("jan_request_too_large")
        return decision, message

    @staticmethod
    def _text_instruction(decision, attempt):
        system = "Answer naturally in " + LANGUAGES[decision.response_language] + ". Preserve conversation facts. Return only your final answer."
        if attempt:
            system += " Correct the response language and omit internal analysis."
        return system

    async def reply(self, user, jan, epoch, voices=None, on_delta=None, *, route=None,
                    attachment=None, model=None, authorize=lambda: True, _turn_key=None):
        self.check(epoch)
        self.require_route(route)
        history = self.history
        refused = False

        def checkpoint():
            nonlocal refused
            self.check(epoch)
            # A denial observed during this turn is terminal, even if a
            # backend catches the callback exception or permission changes.
            if refused or authorize() is not True:
                refused = True
                raise Hold("attachment_context_changed")
            self.check(epoch)

        def guarded_delta(piece):
            checkpoint()
            on_delta(piece)

        if voices is not None:
            if attachment is not None:
                raise Hold("attachment_voice_unsupported")
            async def guarded_chat(messages):
                checkpoint()
                result = await jan(messages)
                checkpoint()
                return result
            done = await complete_turn(user,self.context,history,guarded_chat,voices,cancelled=lambda: epoch!=self.epoch)
            checkpoint()
            self.history, self.context = done.history, done.context
            self._history_route = route
            return done.display_text, done.speech
        decision, message = self.prepare_text(user, attachment=attachment, model=model)
        # A client that can stream is asked to stream: the same reply, shown as
        # the server sends it. A client without that capability still answers.
        chat = getattr(jan, "chat", None) if on_delta is not None else None
        streaming = callable(chat)
        # Backends with the ordinary chat(messages, on_delta) API retain that
        # contract. Only the native method can attest its physical write boundary.
        native_stream = streaming and getattr(chat, "__func__", None) is Jan.chat
        for attempt in range(2):
            checkpoint()
            system = self._text_instruction(decision, attempt)
            request = (Message("system", system), *history, message)
            key = object() if native_stream else None
            try:
                if native_stream:
                    result = await chat(request, on_delta=guarded_delta, _attempt_key=key)
                elif streaming:
                    result = await chat(request, on_delta=guarded_delta)
                else:
                    result = await jan(request)
            except StreamDelivery as exc:
                if not exc.belongs_to(key):
                    raise  # A callback may propagate another operation's exact exception.
                if isinstance(exc, StreamNotWritten):
                    kind = StreamNotWritten if attempt else UnsentTurn
                    failure = kind(str(exc), disconnected=exc.disconnected, _origin=_turn_key)
                else:
                    failure = type(exc)(str(exc), _origin=_turn_key)
                break
            checkpoint()
            if (isinstance(result,str) and result.strip() and len(result)<=32000
                    and not re.search(r"</?(?:think|analysis)\b",result,re.I)
                    and valid_response(result,decision.response_language,lexical_identifier)):
                self.history, self.context = (*history,message,Message("assistant",result)),decision.next_context
                self._history_route = route
                self.has_attachment_history = self.has_attachment_history or attachment is not None
                return result, None
            del result  # A corrective connection failure need not retain the rejected reply.
        else:
            raise Hold("response_rejected_after_one_retry")
        checkpoint()
        raise failure
