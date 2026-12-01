# Earlier design and review history

The local review covered 28 conversations and 472 ordered turns. The entries below summarize their project implications; numbers indicate review order, not original timestamps. See [the roadmap discussion](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/79) and [the UX evidence thread](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/667) for public follow-up.

Of the 472 turns, 444 had an assistant answer and 28 had none. All 444 answered turns had a record of what was displayed; 421 also had the authored presentation source. The other 23 had the displayed structure only. These counts describe the selected conversation paths. They do not establish that every attachment, external preview or original file was collected. The later [OpenCode conversation](opencode-handoff.md) is a separate source.

| No. | What must carry forward |
|---:|---|
| 1 | Voice and text must accomplish real work. The user can edit app and engine settings and change routes and modes. |
| 2 | Refusal preserves the draft and attachment state. Grants are scoped and expire; independent review matters. |
| 3 | Replaying a conversation into a model requires the trusted profile, endpoint and model. Ending the active binding is distinct from deleting history. |
| 4 | Cloning a profile must not renew an expired permission. |
| 5 | Reconstructing a source tree, running tests and passing physical acceptance are three separate claims. |
| 6 | Assigning work to an agent does not mean the task ran or finished. |
| 7 | A previous CI percentage does not certify a new revision or a broader scope. |
| 8 | The first-use control panel was rejected. Start in conversation; show results, data, export and Stop where the work happens. |
| 9 | Record quality, security and hardware holds against the exact revision reviewed. |
| 10 | The session manager connects typed research, agents and the Market without automatically activating them. |
| 11 | Use one timeline for the work, plan locally, scope transfers for cloud advice and preserve rollback. |
| 12 | Keep the verdicts for #128, #136 and frozen #138 distinct. |
| 13 | Report local and overall progress separately, with denominators, percentage-point changes and open items. |
| 14 | Discover and select actual models. A failed settings save must leave the working route intact. |
| 15 | Large-model verification must be interruptible and identify the model actually reviewed. |
| 16 | Exercise both everyday and professional journeys with real settings and connection state. |
| 17 | OCR, PDF tools, installed applications and the browser require specific integrations and appropriate consent. |
| 18 | Reasoning alone needs neither screen capture nor cursor control. |
| 19 | Preserve image attachments, named cursors, human takeover and language correction. |
| 20 | Multiple chats, detachable tabs and paired devices are views; expose missing engines and adapters honestly. |
| 21 | A single runtime owns attempts and resources. Verify stop behavior and migrate native components incrementally. |
| 22 | Keep companion-specific orchestration separate from the main runtime. |
| 23 | Standalone products come first. Reciprocal integrations need review; there is no automatic merger. |
| 24 | Distinguish compute-only remote access from desktop control. Preserve placement choices, portability, optional Auto 1 and native paper editing. |
| 25 | Prefer open mathematical tools. Track optional licensed alternatives, missing adapters and reviewed forks separately. |
| 26 | Carry both science and everyday UX studies forward; evaluate scientific tools against concrete tasks and preserve context across handoffs. |
| 27 | A development handoff needs decisions, exact revisions and open questions. A private conversation link alone does not transfer context. |
| 28 | Preserve history by stable identity. Keep the original private archive separate from a sanitized share. |

**Decisions that affect current work:** Build the general workspace before resuming Binary Hunter. Scientific agreement does not authorize execution, transfer, editing or publication. Native Paper Studio must remain usable without a model or Overleaf. Conversation history belongs to a stable conversation in a project. No historical decision established which conversation opens on a cold launch or when typed-turn disk retention begins.
