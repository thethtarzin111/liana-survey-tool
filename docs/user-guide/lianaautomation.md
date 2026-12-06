# LianaAutomation

Connect your organisation's LianaAutomation account to send survey answers and "Contact
me" requests to it. LianaSurvey sends them as events on the contact's timeline, through
LianaAutomation's import API ([LianaAutomation API documentation](https://developers.lianatech.com/automation/guide/introduction)).

## Before you start

- In LianaAccount, create API credentials for LianaAutomation: a client ID and a client
  secret. They need permission to import data.
- In LianaAutomation, decide which channel the survey data goes to. A channel tells
  LianaAutomation where imported data comes from. You can also create a new one while
  connecting.

## Connect

Go to **Integrations** › **LianaAutomation** and select **Connect LianaAutomation**. The
wizard has five steps:

1. **Credentials**: enter the **Client ID** and **Client secret**, and choose the host.
   **Demo (no Liana account needed)** lets you try the steps without an account.
2. **Test connection**: LianaSurvey gets a token and calls LianaAutomation to check the
   credentials.
3. **Channel**: choose the channel that survey events go to, or create a new one.
4. **What to send**: choose which events to send.
5. **Test event**: send a test answer. It goes only to a made-up `@example.com` contact,
   so no real customer is affected.

## What is sent

| In LianaSurvey | Event in LianaAutomation | Event data |
|---|---|---|
| A newsletter reader answers | `survey_answered` | Survey ID and name, score, NPS group (`promoter`, `passive` or `detractor`) and campaign |
| A reader asks to be contacted | `survey_contact_request` | Survey ID, request ID and time |
| An anonymous answer (public link, QR code) | Nothing | The sync log lists it as not sent |

- Written comments are never sent, only the score and its group.
- Each event is sent once: if the same event is sent again, LianaAutomation skips it.
- The sync log on the Integrations page lists every event and its status. Temporary
  errors are retried automatically.
- To stop sending, select **Disconnect LianaAutomation**.

## Example: alert the team about unhappy readers

The Integrations page suggests three ideas: a **Detractor alert**, a **Promoter
thank-you** and a **Contact request** automation.

1. In LianaSurvey, connect LianaAutomation and turn on **Contact me** in the survey's
   reader options.
2. In LianaAutomation, create a segment of contacts with a `survey_answered` event whose
   NPS group is `detractor`, for example "Survey detractors".
3. Create an automation for that segment that notifies the account owner, or sends the
   reader a personal follow-up.
4. Create a second automation for `survey_contact_request` events, so every contact
   request reaches someone.

How segments and automations are set up depends on your LianaAutomation account. The
event names and data above are what LianaSurvey sends.

Technical details for developers: [docs/integrations.md](../integrations.md).

Next: [Privacy and data](privacy.md).
