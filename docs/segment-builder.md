# AI segment builder

Results → **Segment builder**. After a survey has answers, the tool suggests
**audience segments**: groups of newsletter readers who deserve a follow-up of
their own in LianaAutomation. Examples: "Unhappy: Membership fee", "Fans: Events",
"Asked to be contacted". The admin saves the ones they want and presses **Send to
LianaAutomation**. LianaAutomation then has a segment to start an automation on.

The code is in `backend/services/data-analyzer/data_analyzer/segments` (suggesting,
saving, members) and `backend/services/liana-connector` (sending).

## What a segment is

A segment is a **rule** over facts the tool already has about each response. Every
condition in the rule must match:

| Condition | Values | Comes from |
|---|---|---|
| `answer_group` | NPS: `detractors` (0–6), `passives` (7–8), `promoters` (9–10). Thumbs: `not-for-me`, `good`, `loved-it`. Rating: `low` (1–2), `neutral` (3), `high` (4–5) | The survey's main scale question |
| `reason` | One of the survey's reasons, e.g. "Membership fee" | The reasons question |
| `theme` | A comment theme, e.g. "Price" | Comment insights (the AI step that finds what people write about) |
| `contact_requested` | `true` | The "Contact me" box |

The rule is saved, not a list of people chosen by the AI. Who is in a segment is
always computed in code from the rule, so anyone can check why a reader is in it.

Only **newsletter readers** can be in a segment. Their answer carries the LianaMailer
contact id (`responses.contact_ref`), which LianaAutomation can turn into a contact.
Answers from the public link and the QR code are anonymous and never in a segment.

## How many segments: the rules

The question "how many segments does this survey need?" has no fixed answer. The
builder lets the answers decide, with limits so the result stays manageable:

1. **Candidates.** Every answer group; every answer group combined with one reason
   or one comment theme; and "asked to be contacted". A survey without a scale
   question uses the reasons and themes on their own.
2. **Big enough.** A candidate needs at least **5 readers** (`MIN_MEMBERS`, the same
   limit the Results page uses for segments). A narrower candidate, an answer group
   with a reason or theme, also needs at least **20 % of its answer group**
   (`MIN_SHARE`). Otherwise it is a side note, not an audience.
3. **Worth a follow-up.** Each candidate gets a value: readers × weight. The weights:
   - "Contact me": 4, because someone asked.
   - Unhappy (detractors, low ratings): 3, because of the churn risk.
   - Happy: 2, for referrals.
   - In between: 1.

   A narrower candidate gets ×1.25, because a targeted message works better.
4. **Not the same readers twice.** Best first. A candidate that shares **80 % or more**
   of its readers with one already picked (`MAX_OVERLAP`) is skipped: it is the same
   audience under another name.
5. **At most 6** (`MAX_SEGMENTS`). More segments are hard to keep apart and to run
   automations for.

So a survey with few newsletter answers gets no segments. A large one with clear
themes gets up to six. The page says why, for example: "We looked at 6 possible
groups: 1 had fewer than 5 readers or under 20% of their answer group, 3 were
nearly the same readers as a better one. So 2 segments are worth a follow-up of
their own."

### Example

An NPS survey has 39 answers: 20 anonymous ones (public link) and 19 from the newsletter:

| Newsletter readers | Score | Reason | Comment theme |
|---|---|---|---|
| 8 | 2 (detractor) | Membership fee | Price |
| 2 | 5 (detractor) | – | – |
| 6 | 10 (promoter) | Events | – |
| 3 | 7 (passive) | – | – |

What the builder does with these:

- **"Detractors who chose Membership fee" (8 readers).** It is kept instead of all
  10 detractors. It is 80 % of the same people and more specific, so the follow-up
  can talk about the fee.
- **"Detractors who wrote about Price".** Left out: exactly the same 8 people.
- **"Promoters who chose Events" (6 readers).** Kept instead of all promoters, for
  the same reason.
- **Passives.** Left out: 3 readers, too few.

Result: **2 segments**. This is the first test in `tests/test_segments_domain.py`.

## Where the AI is used, and where not

| Step | Who | Why |
|---|---|---|
| Finding comment themes | AI (Comment insights: grouper + theme writer) | Reading free text is what AI is good at |
| Choosing candidates, counting, ranking, the limits | Code | Repeatable and explainable; the same answers always give the same segments |
| Who is in a segment | Code, from the saved rule | It can be checked, and it never depends on a model's mood |
| Name, description and suggested automation | AI (`SegmentWriter` port), checked in code | Good wording; a missing or broken answer falls back to the rule's own label and a default action |

The segment writer reads only each segment's conditions and counts. It never sees
comments, contact ids or response ids. Like Comment insights, only a `mock` adapter
exists (`SEGMENTS_WRITER=mock`). Which LLM to use, and where it runs, is Liana's
decision (see `docs/gdpr.md`).

## Managing segments

1. **Suggest.** The tab shows the suggestions with name, rule in words, size and a
   suggested automation.
2. **Save.** This stores the rule and the first member list. Each segment gets a
   **key**, the tag LianaAutomation filters on, made from the survey title and the
   name (`member-nps-2026-unhappy-membership-fee`). The key is unique in the
   organisation and never changes, even when the segment is renamed.
3. **Send to LianaAutomation.** This first updates the member list from the latest
   answers. Then each new member is sent as a `survey_segment` event (see
   `docs/integrations.md`). Readers sent before are not sent again.
4. **In LianaAutomation,** build a segment of contacts with a `survey_segment` event
   whose `segment_key` is the key. Then start an automation for it.
5. **Later,** press Send again: only readers who joined since are sent.
   - **Update readers** refreshes the list without sending.
   - **Rename** changes the name but not the key.
   - **Delete** removes the segment here; what was sent stays in LianaAutomation
     and in the sync log.

How sending behaves:
- Each press sends at most 200 new members; the rest wait for the next press.
- A member is claimed (with its event in the sync log) before it is sent. If the
  connector stops in between, the event stays pending in the sync log and is sent
  from there with Retry, not by the next Send: nothing is lost or sent twice.
- A member that can't be sent (the contact id is not a LianaMailer id, or LianaMailer
  doesn't know the contact) gets a skipped event, as elsewhere in the sync log, and
  is not sent again. These reasons don't fix themselves; a missing address can't
  happen, since LianaMailer gives it.
- Each member takes two or three short transactions plus a LianaMailer lookup (cached
  for a day). If the real lookup is slow, 200 members could approach a gateway
  timeout: lower `SEGMENT_BATCH` or move sending to the worker.

A reader who no longer matches leaves the list if they were not sent yet. A reader
who was sent stays, because LianaAutomation already has them. The card counts them
apart ("sent earlier, no longer meet it"), so "meet the rule now" is always the
rule's real size.

The comment themes are worked out once for the same comments. They are cached per
process by a hash of every comment, score, the reasons and the AI adapters, so
opening the tab, saving and updating readers don't each run the AI again. Any new
or changed answer gives a new hash, so a cached result is never out of date.

## Try it with the demo data

The seed (`backend/db/seed/seed.sql`) has a survey made to show the builder:
**Member experience 2026**, a live NPS survey with 121 answers from 14 September to
30 November 2026.

- **80 newsletter readers** (LianaMailer contact ids 10101–10180) and 41 anonymous
  answers from the public link and the QR code. NPS +17.
- **Results → Segment builder** suggests six segments. The rules and the demo data
  are fixed, so with the mock adapters (`INSIGHTS_WRITER` and `SEGMENTS_WRITER`
  `mock`) these numbers are exact. Changing the mock theme writer's word lists, or a
  real LLM, can change the themes and so the counts. The name on the card is the mock
  writer's wording; the segment is its rule:

  | Segment (rule) | Name on the card | Readers |
  |---|---|---|
  | Detractors | Unhappy | 28 |
  | Promoters | Fans | 36 |
  | Detractors who chose "Price" | Unhappy: Price | 14 |
  | Asked to be contacted | Asked to be contacted | 9 |
  | Promoters who chose "Events" | Fans: Events | 14 |
  | Detractors who chose "Communication" | Unhappy: Communication | 8 |

  Out of 18 groups looked at, 3 were the same readers as a better one (a reason
  and the matching comment theme), and 9 were left out by the limit of six, for
  example promoters who chose "Community" (12) and the passives (16).
- **Comment insights** finds Events, Communication, Community and Price, plus Other
  (the comments about member benefits, which the mock has no words for).
- **Audiences** (link segments, the Audience filter at the top): the newsletter each
  reader came from: members 51 (NPS −6), volunteers 20 (+60), board 9 (−11). The 41
  public-link and QR answers show as "No audience" (+32), as real ones do. Audiences
  filter Overview and Responses, and don't change the segment builder.

To send a saved segment locally (`npm run dev`, which uses the fake LianaMailer
unless `LIANAMAILER_API_HOST` is set): on Integrations, connect LianaAutomation with
host `demo`, client `demo-client` and secret `demo-secret`, test it and choose a
channel. Each reader then goes to the sync log as a `survey_segment` event with
`contact.<id>@example.com`.

## Not built yet

- **A real LLM adapter** for the segment writer and the theme writer.
- **Telling LianaAutomation that a reader left a segment** (a `survey_segment_left`
  event), for answers that change after they were sent.
- **Sending new members automatically** when an answer arrives. Today the admin
  presses Send.
- **A rule editor** for segments made by hand. The API accepts them
  (`source: manual`); the page only saves suggestions.
- **Segments across several surveys**, e.g. detractors in two surveys in a row.
- **A role check.** As on the Integrations page, any signed-in member can save and
  send.
