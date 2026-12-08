# Results

1. Go to **Results** and choose a survey.
2. Use **Audience** to see all answers or the answers from one newsletter audience
   (the `seg` tag on the newsletter links).
3. The **Segment builder** tab is something else: AI segments of readers to follow up in
   LianaAutomation (see `docs/segment-builder.md`).
4. Switch between **Overview**, **Responses** and **Comment insights**.

Answers are counted as soon as they arrive, but the Results page shows them after you
reload it.

## Overview

- The headline score: NPS or CSAT, calculated automatically.
- A chart for each question.
- The trend over time and the split by audience.

## Responses and CSV export

**Responses** lists every answer, newest first.

- Filter by group (for example promoters or detractors) and search the comments.
- Select an answer to see all of it, including the comment.
- Select **Export CSV** to download the answers that match your current filters.

Answers from readers who asked to be contacted are marked **Asked to be contacted** and
show their email address. On every other answer, personal details are hidden.

### Following up "Contact me" requests

1. Select **Asked to be contacted** to list the readers who want a reply.
2. Each request has a status: **New** when it arrives, then **Contacted** and **Done**.
   Change it in the drop-down on the request's row; it is saved at once.
3. Use the status chips (**All requests**, **New**, **Contacted**, **Done**) to see, for
   example, only the requests nobody has answered yet.

Any status can be set at any time, also back to **New**. The response's side panel shows
the status too, and **Export CSV** follows the status filter.

## Comment insights

Comment insights groups open comments into themes, so you can see what readers talk
about without reading every comment.

- Each theme shows its share of comments, its sentiment and example quotes.
- Email addresses and phone numbers are hidden before any analysis.
- The tab needs at least 5 comments, and the survey must ask for comments.

In the prototype, theme names come from a keyword list. An AI model will name the themes
once Liana has chosen one and where it is hosted.

Next: [LianaAutomation](lianaautomation.md).
