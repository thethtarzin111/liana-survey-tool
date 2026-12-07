# Privacy and GDPR

Rules the code follows (R05):

- **The public link and the QR code are anonymous.** Their answers keep only a
  random visit key, so they cannot be traced to a person.
- **Newsletter answers are identified.** A newsletter link carries the reader's
  LianaMailer contact id (`r=`). It is stored with the answer
  (`responses.contact_ref`), the answer is sent to LianaAutomation as a
  `survey_answered` event, and the answer page tells the reader: "Your answer is
  linked to your contact details with the sender."
- **E-mail addresses only where they are needed.**
  - LianaAutomation matches contacts by e-mail, so the connector looks the
    contact id up in LianaMailer (API) right before it sends an event. The
    address is kept for one day in `lianamailer_contacts`, so a second tap does
    not call the API again; older rows are deleted.
  - An address is stored with an answer (`responses.contact_email`) only when the
    reader asked to be contacted: looked up in LianaMailer for a newsletter
    reader, or typed by the reader on the public page (required there once they
    tick "Contact me"). Results → Responses shows it only on those rows, under
    "Asked to be contacted"; every other row stays anonymised.
  - The sync log (`integration_events`) never keeps a full address: its rows hold
    the contact id (or a reference to the response), and the address is added only
    for the call to LianaAutomation. For display a row keeps a shortened form
    (`contact_hint`, "te…@example.com"): still personal data, but not an address
    anyone can write to. It goes with the row (the sync log is per organisation).
  - Everything kept or logged from LianaAutomation (error messages in `last_error`,
    the answer in `liana_response`) has its email addresses replaced by `[email]`
    (`automation.domain.hide_emails`, applied in `LianaError` and to every answer).
    It is a best-effort safety net: an unusual address could slip through.
  - The connector logs only the status of a LianaMailer lookup, never its body.
- **Mail scanners do not answer.** Opening an answer link saves nothing; the page
  saves the answer itself, so an email security scanner that opens every link
  never gives an answer, or sends one to LianaAutomation, in someone's name.
- **Who gets which survey** (LianaMailer send lists): the survey tool records which
  contact ids were asked which survey (`survey_invitations`), so nobody gets the same
  survey twice or surveys too often. No email addresses: the addresses LianaMailer
  gives to fill a send list are held in memory for that request only, never stored,
  logged or returned. "Find a contact's surveys" looks a typed address up in
  LianaMailer and does not keep it; the answer shows it shortened.
- **Server settings stay on the server.** The LianaMailer API user and secret are
  environment variables (`LIANAMAILER_API_*`), never in the repo or the front end.
- **Tenant isolation** with `tenant_id` and row-level security on every table,
  checked in CI (`backend/db/tests/rls_check.sql`).
- **EU hosting** for every deployment, including demos.
- **Demo data only** in this repo and in demos.
- **Comment insights** (Results tab): emails and phone numbers are hidden before
  the grouper or the theme writer reads a comment, and they only get the text and
  a short id ("C1"), never a response id, contact reference or score. Both steps
  run as `mock` by default, so no comment leaves the service.
- **AI segment builder** (Results → Segment builder, `docs/segment-builder.md`):
  a segment holds newsletter readers only, by their contact id
  (`audience_segment_members.contact_ref`), never an e-mail address. Anonymous
  answers are never in a segment. Membership comes from a rule computed in code
  (answer group, reason, comment theme, "Contact me"), not from the AI, so it can
  be checked and explained. The AI that words a segment reads only its conditions
  and counts: no comments, contact ids or response ids. LianaAutomation gets a
  `survey_segment` event with the segment's tag and name and the survey, never
  the answers or comments that put the reader there. Segment names are written by
  the organisation's own staff (or the AI) and are sent as they are: they should
  describe a group, never a person.

## To decide with Liana
- Whether identifying newsletter answers needs more than the notice on the answer
  page (for example a line in the newsletter itself, or a consent in LianaMailer).
- How long the e-mail addresses of contact requests are kept.
- How long the survey history (`survey_invitations`) is kept. It is needed for the
  rest period and to avoid repeat surveys; a year would cover the longest rest period.
- How long answers are kept, and whether they are deleted or anonymised after that.
- How a respondent's request to delete their answer reaches us.
- Whether Liana's existing data processing agreement covers the survey tool.
- Whether sending segment membership (for example "Unhappy: Membership fee") to
  LianaAutomation is covered by the notice on the answer page, as the answer itself is.
- Which LLM writes the comment themes, and that it is hosted in the EU. Names in
  comments are not hidden yet; that needs a name finder before a real LLM is used.
