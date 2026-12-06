# Sharing surveys

After you publish, the survey's page shows every way to share it. Use **Try it as a
reader** on that page to answer your own survey before you send it.

## In a LianaMailer newsletter

The **Newsletter snippet** puts the first question inside your email. Readers answer
with one tap.

1. On the published survey, find **Newsletter snippet**.
2. Enter a **Campaign tag** and, if you want, a **Segment tag**. Results can then be
   split by them.
3. Select **Copy snippet**.
4. Open your newsletter in LianaMailer. Add an HTML block where you want the question,
   usually at the bottom, and paste the snippet.
5. Send a test email to yourself and tap an answer to check that the thank-you page opens.

How newsletter answers are counted:

- The snippet uses LianaMailer's `$id$` placeholder, so each reader counts once. Tapping
  again changes the reader's earlier answer.
- Opening the link alone saves nothing; the answer page saves the answer. Email security
  scanners that open every link therefore do not create answers.
- Newsletter answers are linked to the reader's contact, and the answer page tells the
  reader so. See [Privacy and data](privacy.md).
- The snippet is plain table-based HTML with no JavaScript, made for email clients.

## Public link, QR code and website embed

Use these to reach people outside your newsletter: social media, printed material,
events or your own website.

1. Open the published survey, or go to **Integrations** › **Share outside email**.
2. Select **Copy link** for the **Public link**, use the QR code, or copy the
   **Website embed** code.

Answers from these channels are anonymous unless the reader ticks **Contact me** and
leaves an email address.

## Survey settings

On the published survey, **Survey settings** has:

- **Closes on**: the survey stops taking answers after this day. Pick today or a later
  day.
- **Response limit**: the survey closes after this many answers.
- **Notify me of new responses by email**: you get an email about the first new answer,
  then at most one summary an hour.
- **Survey language**: the language of the answer pages.

On the demo server, notification emails are written to the server log instead of being
sent.

Next: [Results](results.md).
