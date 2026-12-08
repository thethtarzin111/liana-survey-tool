# Integrations with Liana products

All calls to Liana go through `backend/services/liana-connector`. The rest of the
system only publishes messages to RabbitMQ.

| Integration | How | Status |
|---|---|---|
| Survey in a LianaMailer newsletter | Copy-paste HTML snippet (R06, #40): one link per answer, with LianaMailer's `$id$` placeholder as the reader (so each reader counts once) and campaign/segment tags. Not signed, because a pasted snippet is the same for everyone, so only surveys whose snippet was made accept unsigned links; signed links through the LianaMailer API are #118. | `POST /api/v1/surveys/{id}/snippet`; needs no Liana API |
| "Contact me" → LianaAutomation | `ContactRequested` message (worker) → connector → LianaAutomation `POST /import` with `no_duplicates` | Through each organisation's connection (`LIANA_ADAPTER=lianaautomation`); the request is also on the response (Results → Responses) |
| Contact id → email address | Connector → LianaMailer `POST /api/v1/getRecipient` (HMAC) | `LIANAMAILER_API_*` on the server |
| Newsletter answers → LianaAutomation | `AnswerRecorded` message (worker) → connector → `survey_answered` event, identified by email | Through each organisation's connection; anonymous answers are listed as "Not sent" |
| Audience segments → LianaAutomation (AI segment builder) | Results → Segment builder → "Send to LianaAutomation" → connector `POST /api/v1/integrations/liana-automation/segments/{id}/send` → one `survey_segment` event per new member, identified by email | Through each organisation's connection; see `docs/segment-builder.md` |
| "New responses" emails to a survey's owner | `NewResponsesDigest` message (worker → connector) → `NotificationMail` port | Mock adapter (logs the email). No real mail adapter yet |
| Send lists without repeat surveys (LianaMailer) | A live survey's "Send through LianaMailer" → connector → LianaMailer `getMailingListMembers`, `getRecipientList`, `createMailingList`, `importJSONToMailingList` (`MailingLists` port) | `LIANAMAILER_API_*` on the server; see "Who gets which survey" below |
| Sending the newsletter itself through the API | LianaMailer v2 `deliveries/batch-send` | Not started: the marketer sends the newsletter to the send list in LianaMailer |
| Save answers to contact attributes | Through LianaAutomation or LianaMailer API | Not started |

## Audience segments (AI segment builder)

Results → Segment builder suggests groups of newsletter readers worth their own
follow-up (how it decides: `docs/segment-builder.md`). A saved segment's members are
in `audience_segment_members` (contact id only). "Send to LianaAutomation" first
updates the member list (data-analyzer), then calls the connector, which sends
every member without an event yet:

    {"identity": {"email": "<looked up in LianaMailer>"},
     "events": [{"verb": "survey_segment",
                 "items": {"segment_key": "member-nps-2026-unhappy-membership-fee",
                           "segment_name": "Unhappy: Membership fee",
                           "survey_id": "…", "survey_name": "Member NPS 2026"}}]}

- Each member gets one row in the sync log (`integration_events.segment_id`) and is
  sent once. The event is made and given to the member in one statement that locks
  the member's row, so a second press (or a double click) sends only readers who
  joined since. A failed member keeps its event and is retried from the sync log
  (Retry), like answers; the next Send does not count or resend it.
- The address is looked up as for answers and never stored. Without the LianaMailer
  API settings, or without a tested connection and a channel, nothing is sent (409),
  so no member is marked as tried.
- At most 200 members per press; the answer says how many still wait. Sending stops
  when the connection breaks.
- In LianaAutomation the customer builds a segment on it: contacts with a
  `survey_segment` event whose `segment_key` is the tag shown on the card. The key
  never changes, so renaming a segment here does not break that.
- Not built yet: telling LianaAutomation that a reader left a segment (their
  answer changed after they were sent). They stay in the member list.

## Who gets which survey (LianaMailer send lists)

Liana asked to know which contacts got which survey, and not to send surveys to the
same people again and again. LianaMailer sends the newsletters, so the survey tool
decides who is on the list and keeps the history:

1. On a live survey's page, **Send through LianaMailer**: the admin chooses one of
   the organisation's LianaMailer lists and presses **Check who gets it**.
2. The connector reads the list's contact ids (`getMailingListMembers`) and compares
   them with the survey tool's history. Left out are contacts who
   - got this survey already: put on one of its send lists, or answered it from any
     newsletter (`responses.contact_ref`), so nobody gets the same survey twice;
   - were asked, or answered, any other survey within the organisation's **rest
     period** (`survey_contact_rules.rest_days`, default 30 days; 0 = off).
3. **Make send list in LianaMailer** creates a list named "Survey tool: <survey> –
   <list> (<date>)" and puts the remaining contacts on it: their addresses are read
   with `getRecipientList` and imported with `importJSONToMailingList`, in batches of
   1000, held in memory only. The contacts are recorded as asked
   (`survey_invitations`) *before* LianaMailer is called, under a per-organisation
   lock that reads the history again, so two send lists made at once (a double
   click, two colleagues) never share contacts.
4. The marketer sends the newsletter with the survey's snippet to that list.
5. The card lists the survey's send lists: asked, answered, left out. **Not sent?
   Forget it** removes a send list that was never used, so its contacts count as not
   asked again (the list in LianaMailer stays). A list with answers was sent, so it
   can't be forgotten, and neither can one still being made.

On the Integrations page, the LianaMailer card has the rest period and **Find a
contact's surveys**: an email address (looked up with `getRecipientByEmail`, not
stored) or a contact id gives every survey the contact was asked or answered, and
until when the rest period keeps them off new send lists.

- Calls are spaced to four a second (the API's limit) by one throttle shared by
  every request in the connector process; with several connector processes the
  limit is per process. A list of more than 10000 contacts is refused for now,
  since it is read and filled in one request: about 10 s to check and as long again
  to make, so a proxy in front of the connector must allow requests of a minute.
- If LianaMailer fails while the list is being made (or anything else goes wrong),
  the send list is kept as "not finished" with the error, and nobody on it is
  counted as asked. If the connector stops half way, the list shows as not finished
  after 15 minutes but its contacts stay counted as asked, since they may be on the
  list in LianaMailer: forget it if the newsletter was not sent. If it was only slow
  and finishes after being forgotten, its contacts are recorded as asked again.
- A list that failed half way may be partly filled in LianaMailer: the error says to
  delete it there.
- Making a large list holds one connector worker thread for 20 s or more, and other
  LianaMailer calls queue behind it on the shared throttle. Fine for now; move it to
  a background job together with lists over 10000 contacts.
- Looking up an address: only a refusal from LianaMailer means "no such contact"; an
  outage or rate limit is shown as an error.
- The history only knows what went through the survey tool: a snippet pasted into a
  newsletter sent to some other list shows up once its readers answer.
- To check with Liana before production: that `importJSONToMailingList` puts existing
  contacts on the list without changing their details or consents; and how
  `getRecipientByEmail` answers an unknown address (treated as "not found").
- Not built yet: reading which contacts a delivery actually reached
  (`getDeliveryMembersConditionally` and the v3 delivery reports, whose documentation
  we have not been able to read), sending the newsletter through the API, and lists of
  more than 10000 contacts (a background job).

## "New responses" emails

When a survey's "Notify me of new responses by email" (`notify_on_response`) is
on, its owner (the app user in `surveys.created_by`) gets an email about new
responses:

- The first new response is emailed right away.
- Responses within the next interval are held. Once the interval has passed
  since the last email, they go out as one digest. No new responses, no email.
- The interval is `RESPONSE_DIGEST_INTERVAL_SECONDS` (default 3600). The worker
  checks for held responses every `RESPONSE_DIGEST_SWEEP_SECONDS` (default 60).
- The email has the survey title, the counts and a link to the results
  (`APP_BASE_URL/results?survey=<id>`). Never answers or anything about readers.

The worker tracks per survey when the last email went out and how many responses
it covered (`response_notifications`). It claims an email in the database before
it publishes `NewResponsesDigest` to `survey.liana-events`, so two workers never
send the same one. The connector turns the message into an email and sends it
through the `NotificationMail` port (`NOTIFICATION_MAIL_ADAPTER`, only `mock`).

`NewResponsesDigest` fields: `tenant_id`, `survey_id`, `survey_title`,
`new_responses` (since the last email), `total_responses`, `results_url`,
`recipient_email`, `recipient_name`, `type` = `responses.digest`.

The recipient's address is an app user's address, not a reader's. It is read from
`users` when the email is due and only travels in the queue message; it is not
stored anywhere new.

## LianaAutomation (from the API docs the team has)
- Host: `https://rest.automation.lianacloud.com/api/v1`, OAuth 2.0 Bearer token.
- HMAC-SHA256 signing is deprecated and ends 31 Dec 2026; do not implement it.
- `POST /import` with `no_duplicates`, so a retried message is not recorded twice.

## Integrations page: connecting LianaAutomation

The admin connects their own LianaAutomation account on the Integrations page, in
five steps: credentials (OAuth client ID and secret, scope `automation-api`), test
connection (`/pingpong`), channel (`/channel/list`, `/channel/create`), what to send,
and a test event (`/import` for a made-up `@example.com` contact). The connector's
HTTP API does the calls (`liana_connector/automation`), because only the connector
talks to Liana.

- The secret is encrypted with `INTEGRATION_SECRET_KEY` before it is stored; the
  page only ever shows its last 4 characters. Outside `AUTH_MODE=dev` the connector
  API refuses to start (and to save secrets) when the key is the default from the
  repo or shorter than 32 characters.
- Only `*.lianacloud.com` hosts are accepted, so a saved host cannot make the
  backend send the secret anywhere else. In dev mode the host `demo` is a built-in
  fake LianaAutomation (client `demo-client`, secret `demo-secret`). Outside dev
  mode a saved demo connection is refused when it is used, so it can never record
  "Sent" for an event that did not leave the server.
- Every event is a row in `integration_events`: the sync log, with Retry for failed
  ones. A retry sends the same data with `no_duplicates`, so Liana never counts it
  twice, and it first moves the row to `pending` in one statement, so a double
  click sends once. The checks that can refuse a send (connected, channel chosen,
  secret readable) run before that, and an unexpected error while sending puts the
  row back to `failed`, so an event is never left `pending` with no way to retry it.
- Errors: 401 gets a new token and one retry; 400 and a non-JSON answer fail
  without retry; 404 marks the connection as broken; 5xx, timeouts and failed
  connections (DNS, outage) fail so they can be retried, without marking a correct
  connection as broken.
- Not built yet: a role check. Any signed-in member of the organisation can
  connect, disconnect or retry; with real authentication only admins should.
- Not built yet: an outbox (the worker writes the event in the answer's
  transaction instead of publishing it afterwards) and sending in batches. Today
  a message lost between the worker and the connector leaves no sync log row.

## Answers from newsletter links: the follow-up page

An answer link (`/r/<token>?r=<contact id>&c=<campaign>&seg=<segment>&a=<answer>`)
opens the follow-up page. Opening it saves nothing, because email security
scanners open every link in a newsletter; the page saves the tapped answer itself
with a POST as soon as it shows (without JavaScript the reader presses Submit).
Below it are the survey's other questions (all optional there), the "Tell us
more" box (`comment_field`, when the survey has no text question; stored in
`responses.comment`) and the "Contact me" box (`contact_opt_in`). Submit updates
the same response: the reader still counts once.

An answer from a newsletter link is identified: the contact id from `r=` is stored
with it (`responses.contact_ref`) whether or not the reader ticks "Contact me", and
the page tells the reader. The follow-up form never takes the contact (or an earlier
"Contact me") away. The public link and the QR code have no contact: their answers
are anonymous, and their page asks for an email address when "Contact me" is ticked.

`AnswerSubmitted` also carries `comment`, `contact_me`, `contact_email` (public page
only, with "Contact me") and `campaign` (the link's `c`, a lowercase tag; an invalid
one is left out).

The worker saves "Contact me" on the response (`contact_requested`,
`contact_requested_at`; the typed address in `contact_email`) in the answer's
transaction, so a request is never lost, whatever happens with LianaAutomation.
Results → Responses lists them under the filter "Asked to be contacted" (`?group=contact`),
with a "Contact me" badge and the contact's email address; every other row stays
anonymised. The old `/contact-requests` link opens that filter.

After saving, the worker publishes to `survey.liana-events`:

- `AnswerRecorded` for every saved or changed answer: `tenant_id`, `survey_id`,
  `response_id`, `survey_title`, `main_kind`, `score`, `campaign`, `contact_ref`
  (null when anonymous), `type` = `answer.recorded`. Never the answers' texts.
- `ContactRequested` when the reader ticked "Contact me": `contact_ref` (newsletter)
  or `contact_email` (public page), and `response_id`. A contact request row is made
  in the same transaction, once per response.

### The contact's email address (LianaMailer API)

LianaAutomation matches contacts by email (the wizard's test event, which arrives,
uses `{"identity": {"email": …}}`). A newsletter link only has the LianaMailer
contact id, so right before an event is sent the connector looks the address up:

    POST https://{LIANAMAILER_API_HOST}/api/v1/getRecipient
    body: [<contact id>, {"include_consents": false, ...}]
    answer: {"succeed": true, "result": {"recipient": {"email": "…"}}}

signed with HMAC-SHA256 as in https://rest.lianamailer.com/docs/ ("Using HMAC
signature"): headers `Content-MD5`, `Date` and
`Authorization: {realm} {user id}:{signature}`, where the signature is the hex HMAC
of `method, content MD5, content type, date, body, path`, one per line. The code is
`liana_connector/adapters/lianamailer/directory.py`, behind the `ContactDirectory` port.

Server settings, never in the front end or the repo:

| Variable | What |
|---|---|
| `LIANAMAILER_API_HOST` | e.g. `rest.lianamailer.com`; `demo` = a fake for local development (`AUTH_MODE=dev` only) |
| `LIANAMAILER_API_USER` | The API user id from Liana |
| `LIANAMAILER_API_SECRET` | The API secret |
| `LIANAMAILER_API_REALM` | Default `EUR` |

The Integrations page's LianaMailer card says whether the lookup is set up, and
**Test lookup** makes one read-only call (getMailingLists) to show whether LianaMailer
accepts the settings ("Lookup works" or "Lookup failing" with the reason).

- An address is kept for a day (`lianamailer_contacts`), so a second tap does not
  call the API again (the API allows 4 requests a second).
- For a "Contact me" request it is also stored on the response, for Results.
- LianaMailer does not know the id (or it is not a number): the row is "Not sent"
  (`skipped`), "Not sent: contact not found in LianaMailer (r=…)."
- Not set up, refused credentials, or LianaMailer down: the row is failed with the
  reason, and Retry looks the address up again.
- Not documented by Liana: what getRecipient answers for an unknown id. A 404, a
  `"succeed": false` or a recipient without an email all count as not found.
- An answer that is not JSON names the HTTP status and, when it is short and holds
  no address or markup, its text. "Invalid customer" (seen in December 2026, as text or
  as a JSON `message`) means LianaMailer does not accept the API account: the row is
  failed with "LianaMailer does not accept the API account …" and the settings to
  check. Logs keep only the status and content type, never the body.

To see what LianaMailer answers on the server itself (read-only; prints no secret and
no whole address), as the `liana` user, with the app's settings (`app.env`, then the
release's `.env`, as the service reads them):

    cd /opt/lianasurvey/current
    set -a; . /etc/lianasurvey/app.env; set +a
    .venv/bin/python -m backend.scripts.check_lianamailer 4084400 4084409 10106

#### Demo readers with real test contacts

The showcase survey's readers have made-up contact ids (10101-10180), which
LianaMailer doesn't know, so they are "Not sent". `backend/scripts/link_demo_readers.py`
gives the "Unhappy: Price" readers the ids of existing LianaMailer contacts whose
address is `test.*@example.com`, from one list, and updates their unsent segment
events for Retry. Without `--list` it lists the lists; without `--apply` it only shows
what it would change. It stops, writing nothing, when the list has too few test
contacts, and a second run changes nothing.

### Sending

With `LIANA_ADAPTER=lianaautomation` and the organisation's "Survey answers" switch
on, the connector turns `AnswerRecorded` into one sync log row per response, the
same shape as the wizard's test event without its test-only items:

```json
{"identity": {"email": "test.anna@example.com"},
 "events": [{"verb": "survey_answered",
             "items": {"survey_id": "…", "survey_name": "…", "score": "9",
                       "nps_group": "promoter", "campaign": "november"}}]}
```

- No `contact_me` item: "Contact me" is its own event (`survey_contact_request`),
  so ticking it does not send the answer again. Mikko's detractor answer with
  "Contact me" gives exactly two events on his timeline.
- Anonymous answer: "Not sent: anonymous answer." (`skipped`, no Retry).
- The same answer again (the follow-up form, a second tap) is not sent again. A
  changed answer updates the row and is sent again.
- Not tested yet, or no channel: failed with the reason, and Retry.

**The address is not kept in the sync log.** A row keeps its payload with the contact
id (`lianamailer_id`), or for a public-page request a reference to the response that
holds the typed address (`survey_response_id`). The address is put in only for the
call to LianaAutomation. The Contact column shows a shortened form (`contact_hint`,
"te…@example.com").

**"Sent" means LianaAutomation accepted it.** The connector logs LianaAutomation's
whole answer (HTTP status and body, email addresses replaced by `[email]`) and keeps
it on the row (`liana_response`, the sync log's Details). The API docs the team has do not describe the answer of
`/import`, so a 200 is checked too: a false `succeed`/`success`/`ok`, an `error` or
`errors` field, a count of `failed`/`rejected`/`invalid` items, or a per-item result
with an error makes the row failed, with Retry.

The demo server runs `LIANA_ADAPTER=lianaautomation` (set by `deploy.sh` in the
release's `.env`), so the sync log there shows real answers.

## "Contact me" requests to LianaAutomation (#72)

With `LIANA_ADAPTER=lianaautomation`, each `ContactRequested` message becomes a
`survey_contact_request` event on the contact's timeline, sent through the
organisation's own connection from the Integrations page:

```json
{"identity": {"email": "<from LianaMailer, or typed on the public page>"},
 "events": [{"verb": "survey_contact_request",
             "items": {"survey_id": "…", "contact_request_id": "…", "requested_at": "…"}}]}
```

- Skipped when the organisation has not connected LianaAutomation or switched
  "Contact me" requests off. The request stays in Results → Responses either way.
- Every request is a row in the sync log (`integration_events`). A redelivered
  message reuses its row and is not sent again once it was sent.
- Not tested yet, or no channel: the row is failed with the reason, and the admin
  presses Retry after fixing it.
- 5xx and timeouts: the row is `retrying` and the port's `TemporaryError` is raised,
  so the connector retries with back-off (#58, see "Retries" below). Bad data, a
  wrong host or wrong credentials: the row is failed, the connection shows the
  error, and the message goes to the dead-letter queue (`DeliveryFailed`).
- In LianaAutomation (no code): an automation on `survey_contact_request` that
  emails the account owner, so they hear about a request without opening the
  survey tool.

## Retries (#58)

When a port raises `TemporaryError` (LianaAutomation answered 5xx or timed out,
or the mail server is down), the connector publishes the message to
`survey.liana-events` again after `retry.backoff_seconds(attempt)`: 2, 4, 8, ...
seconds, at most 300. The attempt number travels in the `x-attempt` header. The
original message is acknowledged only after the copy is published, so a crash in
between redelivers it instead of losing it. The sync log row stays `retrying`
and is reused by each attempt.

After `retry.MAX_ATTEMPTS` (8) the message goes to `survey.dead-letter`, and the
port's `give_up()` turns the `retrying` row into `failed` ("Gave up after several
tries. Last error: …"), so the admin sees Retry instead of a row that waits
forever. Any other error is not retried: the message goes to the dead-letter
queue at once. The local gateway without RabbitMQ does not retry.

## Switching adapters
`LIANA_ADAPTER=mock` (default) or `LIANA_ADAPTER=lianaautomation` in `.env`. The
LianaAutomation credentials are not in `.env`: each organisation saves its own on the
Integrations page, encrypted with `INTEGRATION_SECRET_KEY`.

## Test environments Liana gave the team
LianaCloud account (staging), LianaMailer (testing) and LianaMonitor (staging).
Logins are kept in the team's password manager, not here.

## Email link scanners

Some mail systems (e.g. company security gateways) open every link in an email
before the reader sees it, and one-tap links answer on open. So the latest tap
per reader counts (#126): the worker replaces a reader's answer with a newer one
and moves the totals with it. Scanners open links on delivery and people tap
later, so the person's answer wins. Messages are ordered by their `created_at`,
so an older answer delivered late (e.g. after a retry) does not replace a newer one.

## Distribution channel

`AnswerSubmitted` carries `channel`: `email`, `link` or `qr` (default `link`).
The respondent service takes it from the link's `ch` parameter. Without one, an
answer link (`a=`) counts as `email` and a plain visit as `link`. The worker
stores it on the response, and survey performance (#12) groups by it.

`AnswerSubmitted` also carries `segment` (default `all`), from the link's `seg`
parameter: a newsletter segment tag such as `members`. `none` and `other` are
reserved (they are the Results filter values). An invalid or reserved `seg` shows
the incomplete-link page (400), and the snippet endpoint refuses them too. The worker stores it on the
response, and the Results page (#15) filters by it.
