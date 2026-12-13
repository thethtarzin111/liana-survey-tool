# Data model

Defined in the SQL migrations in `backend/db/migrations/` (the first is `20261115000000_initial_schema.sql`). Every table has
`tenant_id` with row-level security; built-in templates have `tenant_id = null`
and are visible to everyone.

| Table | What | Notes |
|---|---|---|
| `tenants` | A Liana customer organisation | |
| `users` | Marketers in a tenant | Dev stub: one demo user |
| `surveys` | One survey | required title (1–80 characters, checked by the API); optional description (up to 1000 characters); optional thank-you message (up to 500); reader options `comment_field`, `show_results`, `contact_opt_in` (all default true); branding `accent_color` (default `#0F6A5E`), `background_color` (default `#FFFFFF`), `logo_updated_at`; `link_token` (random public token set on first publish, kept after unpublishing) and `published_at`; `newsletter_links` (default false; set when a newsletter snippet is made, only then are unsigned snippet links accepted); type `thumbs/nps/csat/custom` (custom = start from scratch); status `draft/scheduled/live/closed`; `anonymous` defaults to true; language `fi/sv/en`; optional open/close dates and response limit (no answers tapped from `closes_at` on, no new readers once `response_limit` readers have answered, #47); `notify_on_response` (default false, "Notify me of new responses by email"; the emails are #128) |
| `questions` | Questions of a survey, ordered by `position` | kind `single_choice/multiple_choice/dropdown/text/long_text/rating/nps/reasons` (rules in `survey_manager/questions/domain.py`); `options` is a JSON list of texts, only for the four choice kinds |
| `responses` | One submitted response | `link_token_hash` stops double counting; `contact_ref` (the LianaMailer contact id of a newsletter answer; null for the public link and QR code); `contact_requested`, `contact_requested_at` (the reader ticked "Contact me"; Results → Responses, "Asked to be contacted"); `contact_email` (only for those readers: looked up in LianaMailer, or typed on the public page); `comment` (the "Tell us more" box, up to 5000 characters, for surveys without a text question); `channel` (email/link/qr); `segment` (newsletter segment tag from the link's `seg`, default `all`, 1–40 characters of lowercase letters, digits and hyphens) |
| `answers` | One answer to one question | number, text or choices |
| `contact_requests` | "Contact me" requests | status `new/contacted/done`; one per response (unique `response_id`), made by the worker when a reader ticks "Contact me"; `contact_ref` is null for a request from the public page (the address is on the response) |
| `lianamailer_send_lists` | A LianaMailer list the survey tool made for one survey ("Send through LianaMailer") | Source list, the new list's id and name; counts: `members`, `this_survey` and `recently` (left out), `no_email`, `invited`; `rest_days` used; `status` (filling/ready/failed), `last_error` |
| `survey_invitations` | Who was asked which survey | One row per survey and LianaMailer contact id (`contact_ref`), with `invited_at` and the send list; no email address. Answers are not copied: they are in `responses` |
| `survey_contact_rules` | The organisation's rest period | `rest_days` (default 30, 0 = off): a contact asked or answering within it is left out of new send lists |
| `lianamailer_contacts` | LianaMailer contact id → email address | Looked up by the connector before it sends an event to LianaAutomation; kept one day, then deleted |
| `audience_segments` | A saved segment of a survey's newsletter readers (Results → Segment builder) | `key` (the tag LianaAutomation filters on, unique per organisation, never changes); `name`, `description`, `suggested_action`; `rule` (`answer_group`, `reason`, `theme`, `contact_requested`: all given must match); `source` (ai/manual); `members_updated_at`, `last_sent_at`. See `docs/segment-builder.md` |
| `audience_segment_members` | Who is in a segment | `response_id`, `contact_ref` (LianaMailer contact id; never an email address); `event_id` (its `survey_segment` event in the sync log, once sent: a member is sent once). Members not sent yet leave when they no longer match; sent ones stay with `matches` false (counted as "sent earlier") |
| `survey_aggregates` | Totals kept by the worker | response count, score distribution |
| `survey_links` | Public link token → survey and organisation | Lets the respondent service find a survey's tenant without a login, then read it with row-level security; anyone may look a token up, only the survey's own organisation may add one |
| `survey_logos` | One survey's logo | PNG/JPEG/SVG/WebP up to 1 MB as `bytea` (no file storage needed for the demo); checked in `surveys/branding.py` |
| `templates` | Ready-made surveys | `tenant_id` null = built-in (from migration `20261117090000`); `questions` JSON list, `thank_you`, `sort_order`, `featured` (Templates page card); `{organisation}` in text becomes the organisation's name. Organisations save their own (`tenant_id` set) from a survey; only they see, rename or delete them, and built-in ones are read-only (policies from migration `20261118220000`) |
| `survey_channel_views` | How often each channel's link was opened | One row per survey and channel (`email`/`link`/`qr`): `view_count`, `updated_at`. Written by the respondent service; survey performance uses it for the response rate |
| `response_notifications` | "New responses" emails already sent | One row per survey: `last_sent_at`, `notified_count`. The worker's sweep (`due_response_digests`) uses it to send at most one summary an hour |
| `integrations` | An organisation's connection to LianaAutomation | One per organisation and `provider` (`liana_automation`): `host`, `client_id`, the secret encrypted (`secret_encrypted`, with `secret_hint`, its last 4 characters, for display), `channel_id`/`channel_name`, `settings` (what to send), `status` (`disconnected`/`connected`/`error`), `last_error` |
| `integration_events` | The sync log: every event sent or to be sent to LianaAutomation | `verb`, `payload` (with the LianaMailer contact id, never an email address: the address is added only when it is sent), `status` (`pending`/`sent`/`retrying`/`failed`/`skipped`), `attempts`, `last_error`, `liana_response` (addresses hidden), `contact_hint` ("te…@example.com"), `test`, `sent_at` |

## Open questions
- Response rate needs the number of recipients. Does that come from LianaMailer
  (API) or does the marketer type it in?
- Data retention period for answers (see `gdpr.md`).
