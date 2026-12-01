# Implementation history

The following are stacked draft changes, not release or owner acceptance. The [public timeline](public-timeline.tsv) also links to coordination and UX records leading up to these revisions.

| Draft | Revision | Observed outcome |
|---|---|---|
| [#694](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/694) | `ce9c01c` | A readable UTF-8 transcript stays within its byte limit and discloses omitted entries. |
| [#695](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/695) | `c49ba21` | A synthetic provider received the chat request and dropped its reply. Same-window reconnect discovered models without sending the turn again. |
| [#696](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/696) | `635d142` | After abrupt exit the experimental store recovered the same pending key, sequence and text; identical replay added no row. The desktop does not yet use this as a relaunch policy. |
| [#697](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/697) | `8a20b66` | An uncertain-delivery notice survived reconnect in the same window and stayed outside model history. |
| [#698](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/698) | `d6f0a8b` | Expiring a chat attachment removed bytes and grants but kept the draft. Removing or replacing it still required explicit Send. |
| [#699](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/699) | `ca7f890` | A recolor request changed only the intended chart view. Two possible targets led to a clarification rather than an edit. |
| [#700](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/700) | `c29ab5d` | Each sample gained a marker; a native table showed the measured pairs and units. |
| [#701](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/701) | `a7ef838` | File selection opens a local preview. Only explicit confirmation starts analysis, with identity and permission checks. |
| [#702](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/702) | `fde521f` | The packaged desktop showed all five result rows and exported a purple SVG with five matching markers. |
| [#703](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/703) | `8600cbf` | Chart color and export format received distinct accessible names; the packaged English keyboard path reached export. |
| [#704](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/704) | `ca79fa4` | Connection details wrapped without removing keyboard access to Hard stop. The packaged minimum was 511 px at normal text and 858 px with doubled text. |
| [#705](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/705) | `5b176fb` | Compact navigation preserved the selected page and draft. Packaged keyboard round trips passed in English, Turkish and German. [Five CI checks passed.](https://github.com/Tihulu/Tihulu-Voice-Assistant/actions/runs/46565974098) |
| [#706](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/706) | `b5dc165` | At narrow widths the stop and queue moved above connection details. A packaged 320×1000 request achieved 337×1023 at normal text and 611×1555 at doubled text. [Four of five CI checks passed](https://github.com/Tihulu/Tihulu-Voice-Assistant/actions/runs/46568128257); the GTK test timed out awaiting an exact intermediate window width. |
| [#706 follow-up](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/706) | `e6506c4` | The regression test now waits for the compact header's actual allocation instead of an exact intermediate window width. It still checks header bounds, live queue text, keyboard focus and cancellation. The focused GTK test passed on a disposable profile (1/1). [Exact-head CI run](https://github.com/Tihulu/Tihulu-Voice-Assistant/actions/runs/46569078985). |

## Current handoff

- **Desktop:** Verify the #706 allocation regression against the revised head. Then reflow the composer and result controls while measuring both dimensions. Neither 320 px case has passed. Physical COSMIC/Wayland, Orca and equipment validation are pending.
- **Recovery:** Same-window and experimental-store evidence does not establish one identified provider job across desktop relaunch. Cold-launch selection and retention remain owner decisions.
- **Science and paper:** A separate owner is reviewing the normalized orbit numerical reference. For integration, select result A, finish B, then verify export and paper insertion still use A's run, data and view revision. No wrong-result export was observed; this is a proposed concurrency test. [Coordination handoff](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/79#issuecomment-7299659855).
- **Acceptance:** Historical development coverage is 27/35, historical owner acceptance is 13/35, and expanded owner acceptance is 0/11. Passing a headless fixture or CI does not change owner acceptance.
