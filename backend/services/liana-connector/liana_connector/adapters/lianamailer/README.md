# LianaMailer adapters

LianaMailer REST API v1 (https://rest.lianamailer.com/docs/), signed with HMAC-SHA256,
with the server's `LIANAMAILER_API_*` settings. `demo` as the host is a fake for local
development (`AUTH_MODE=dev` only).

- `directory.py`: `ContactDirectory` port: a contact id's email address
  (`getRecipient`), before an event goes to LianaAutomation.
- `lists.py`: `MailingLists` port: the organisation's lists, their contact ids and
  addresses, and making a survey's send list (`getMailingLists`,
  `getMailingListMembers`, `getRecipientList`, `getRecipientByEmail`,
  `createMailingList`, `importJSONToMailingList`). See docs/integrations.md, "Who gets
  which survey".

Not built: sending the newsletter itself through the API (v2 `deliveries/batch-send`).
