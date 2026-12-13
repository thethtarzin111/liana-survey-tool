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

## Send through LianaMailer

LianaSurvey can make the LianaMailer list you send the newsletter to, without the
contacts who already got this survey or were surveyed recently.

1. On the published survey, find **Send through LianaMailer**.
2. Choose one of your LianaMailer lists and select **Check who gets it**. The card says
   how many contacts are left out and why, for example because they got this survey
   already.
3. Select **Make send list in LianaMailer**. A new list with the remaining contacts
   appears in LianaMailer.
4. In LianaMailer, send the newsletter with the survey snippet to that list.

The card lists the survey's send lists with how many contacts were asked and how many
answered. **Not sent? Forget it** removes a list you never used, so its contacts count
as not asked again.

- The **rest period** (30 days by default) keeps a contact off new send lists for that
  many days after any survey. Change it under **Integrations** › **LianaMailer**.
- **Find a contact's surveys** on the same card shows which surveys one contact was
  asked.
- Sending the newsletter itself still happens in LianaMailer.

## Public link and QR code

Use these to reach people outside your newsletter: social media, printed material,
events or a link on your own website.

1. Open the published survey and find **Share outside email**.
2. Select **Copy link** for the **Public link**, or **Download QR code**.

Answers from these channels are anonymous unless the reader ticks **Contact me** and
leaves an email address.

A website embed (the survey inside your own page) is planned but not built yet. Until
then, link to the public link from your site.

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
