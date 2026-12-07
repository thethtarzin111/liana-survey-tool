-- Demo data only. No real people. Safe to run more than once.
-- Runs as the schema owner, so it sets app.tenant_id to pass row-level security.

begin;

select set_config('app.tenant_id', '00000000-0000-4000-8000-000000000001', true);

insert into tenants (id, name) values
  ('00000000-0000-4000-8000-000000000001', 'Example Members Association')
on conflict (id) do nothing;

insert into users (id, tenant_id, name, email) values
  ('00000000-0000-4000-8000-000000000101', '00000000-0000-4000-8000-000000000001',
   'Anna Virtanen', 'anna.virtanen@example.org')
on conflict (id) do nothing;

insert into surveys (id, tenant_id, title, type, status, created_by) values
  ('00000000-0000-4000-8000-000000000201', '00000000-0000-4000-8000-000000000001',
   'Member satisfaction 2026', 'nps', 'draft', '00000000-0000-4000-8000-000000000101')
on conflict (id) do nothing;

insert into questions (tenant_id, survey_id, position, kind, prompt) values
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000201', 1, 'nps',
   'How likely are you to recommend Example Members Association to a friend?'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000201', 2, 'text',
   'What is the main reason for your score?')
on conflict (survey_id, position) do nothing;

-- ---------------------------------------------------------------------------
-- Results redesign demo data: four surveys with responses from
-- September to November 2026. Everything is derived from fixed keys with
-- generate_series, so a second run inserts nothing new.
-- Segments: Member NPS 2026 has members, volunteers and untagged answers of 5
-- or more, plus 4 'partners' and 3 'board' answers. Both are under 5, so they
-- are grouped as Other (7 answers, shown). Student services moves its untagged
-- answers into 'members', so every group has 5 or more. Segments are therefore
-- on for both surveys.
-- ---------------------------------------------------------------------------

insert into surveys (id, tenant_id, title, type, status, created_by, created_at, opens_at,
                     closes_at, published_at, link_token) values
  ('00000000-0000-4000-8000-000000000211', '00000000-0000-4000-8000-000000000001',
   'May newsletter', 'thumbs', 'live', '00000000-0000-4000-8000-000000000101',
   '2026-08-25 09:00+03', '2026-09-01 09:00+03', null, '2026-09-01 09:00+03',
   'demo-may-newsletter-0211'),
  ('00000000-0000-4000-8000-000000000212', '00000000-0000-4000-8000-000000000001',
   'Member NPS 2026', 'nps', 'live', '00000000-0000-4000-8000-000000000101',
   '2026-08-25 09:30+03', '2026-09-01 09:00+03', null, '2026-09-01 09:00+03',
   'demo-member-nps-2026-0212'),
  ('00000000-0000-4000-8000-000000000213', '00000000-0000-4000-8000-000000000001',
   'Spring course feedback', 'csat', 'closed', '00000000-0000-4000-8000-000000000101',
   '2026-08-25 10:00+03', '2026-09-01 09:00+03', '2026-11-17 18:00+02', '2026-09-01 09:00+03',
   'demo-spring-course-0213'),
  ('00000000-0000-4000-8000-000000000214', '00000000-0000-4000-8000-000000000001',
   'Student services survey', 'custom', 'live', '00000000-0000-4000-8000-000000000101',
   '2026-08-25 10:30+03', '2026-09-01 09:00+03', null, '2026-09-01 09:00+03',
   'demo-student-services-0214')
on conflict (id) do nothing;

insert into survey_links (link_token, survey_id, tenant_id)
select link_token, id, tenant_id from surveys
where id in ('00000000-0000-4000-8000-000000000211', '00000000-0000-4000-8000-000000000212',
             '00000000-0000-4000-8000-000000000213', '00000000-0000-4000-8000-000000000214')
on conflict do nothing;

insert into questions (tenant_id, survey_id, position, kind, prompt, options) values
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000211', 1, 'thumbs',
   'How was this newsletter?', '[]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000211', 2, 'reasons',
   'What stood out?',
   '["Clear writing","Useful news","Too long","Good pictures","Not relevant to me"]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000211', 3, 'text',
   'Anything you would change?', '[]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000212', 1, 'nps',
   'How likely are you to recommend Example Members Association to a friend?', '[]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000212', 2, 'reasons',
   'What shaped your score?',
   '["Events","Member benefits","Communication","Price","Community"]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000212', 3, 'text',
   'Anything else you want to tell us?', '[]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000213', 1, 'rating',
   'How satisfied were you with the course?', '[]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000213', 2, 'reasons',
   'What did you value most?',
   '["Teacher","Content","Schedule","Materials","Group size"]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000213', 3, 'text',
   'Any other comments?', '[]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000214', 1,
   'multiple_choice', 'Which services have you used?',
   '["Counselling","Housing help","Career services","Study groups","IT support"]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000214', 2, 'rating',
   'How easy was it to get help?', '[]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000214', 3, 'dropdown',
   'Which campus are you on?', '["Central","North","Online"]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000214', 4, 'long_text',
   'How could we improve student services?', '[]')
on conflict (survey_id, position) do nothing;

-- Plan: how many responses each survey gets and its pool of comments.
create temp table seed_surveys on commit drop as
select * from (values
  ('00000000-0000-4000-8000-000000000211'::uuid, 'newsletter', 1, 40, false, array[
    'Short and to the point, thanks.',
    'I liked the photos from the autumn fair.',
    'The member stories are my favourite part.',
    'A bit too long for a phone screen.',
    'Please add the event dates near the top.',
    'More news about the volunteer evenings, please.',
    'Nothing to change, keep it up.',
    'The layout was hard to read on my phone.']),
  ('00000000-0000-4000-8000-000000000212'::uuid, 'nps', 2, 40, true, array[
    'The autumn events were well organised.',
    'Membership price went up and I am not sure it is worth it.',
    'Friendly community, easy to get involved.',
    'I would like clearer news about benefits.',
    'The volunteer coordinator was very helpful.',
    'Hard to find information on the website.',
    'Great atmosphere at the meetups.',
    'Fewer emails, please, but keep the monthly summary.']),
  ('00000000-0000-4000-8000-000000000213'::uuid, 'course', 3, 40, false, array[
    'The teacher explained everything clearly.',
    'Course materials arrived late.',
    'Good pace and a nice small group.',
    'I wanted more practical exercises.',
    'The evening schedule suited me well.',
    'The room was too warm.',
    'Would join a follow-up course.',
    'Content was good but the slides were dense.']),
  ('00000000-0000-4000-8000-000000000214'::uuid, 'services', 4, 30, false, array[
    'Counselling appointments are hard to book in the evening.',
    'IT support fixed my login problem in a day.',
    'More study group spaces on the north campus, please.',
    'The housing guide was very useful.',
    'Online services work well, in-person queues are long.',
    'Career services helped me with my CV.'])
) as t(survey_id, slug, idx, n, has_partners, comments);

create temp table seed_resp on commit drop as
select b.*,
  case b.slug
    when 'newsletter' then case when b.q < 20 then 0 when b.q < 65 then 1 else 2 end
    when 'nps' then (array[0,3,5,6,6,7,7,8,8,9,9,9,10,10,10,10])[1 + least(15, b.q * 16 / 125)]
    else case when b.q < 10 then 1 when b.q < 25 then 2 when b.q < 45 then 3
              when b.q < 75 then 4 else 5 end
  end as score
from (
  select s.survey_id, s.slug, s.idx, s.n, s.comments, g as i,
    md5('resp-' || s.slug || '-' || g)::uuid as id,
    md5('link-' || s.slug || '-' || g) as link_token_hash,
    r.submitted_at,
    case when s.has_partners and g > s.n + 4 then 'board'
         when s.has_partners and g > s.n then 'partners'
         when s.slug = 'services' and g % 8 = 7 then 'members'
         else (array['members','members','members','members','members',
                     'volunteers','volunteers','all'])[1 + g % 8] end as segment,
    (array['email','link','qr','email','link','email'])[1 + g % 6] as channel,
    ((g * 47 + s.idx * 13) % 100)
      + 8 * (extract(month from r.submitted_at at time zone 'Europe/Helsinki')::int - 9)
      + case when g % 8 in (5, 6) then 6 else 0 end as q,
    case when g in (3, 9, 15) or (s.slug = 'nps' and g in (21, 27, 33))
         then 'C-' || (1000 + s.idx * 100 + g) end as contact_ref
  from seed_surveys s
  cross join lateral generate_series(1, s.n + case when s.has_partners then 7 else 0 end) g
  cross join lateral (
    select (('2026-09-02 09:00'::timestamp
             + floor((g - 1) * 76.0 / (s.n + case when s.has_partners then 7 else 0 end))
               * interval '1 day'
             + ((g * 37) % 9) * interval '1 hour') at time zone 'Europe/Helsinki') as submitted_at
  ) r
) b;

insert into responses (id, tenant_id, survey_id, submitted_at, link_token_hash, contact_ref,
                       channel, segment)
select id, '00000000-0000-4000-8000-000000000001', survey_id, submitted_at, link_token_hash,
       contact_ref, channel::distribution_channel, segment
from seed_resp
on conflict (survey_id, link_token_hash) do update set segment = excluded.segment;

-- Question 1 (score) of the three standard surveys and the rating of the custom one.
insert into answers (tenant_id, response_id, question_id, value_number)
select '00000000-0000-4000-8000-000000000001', r.id, q.id, r.score
from seed_resp r
join questions q on q.survey_id = r.survey_id
  and q.position = case when r.slug = 'services' then 2 else 1 end
where not exists (select 1 from answers a where a.response_id = r.id and a.question_id = q.id);

-- Reasons (standard surveys): one or two options.
insert into answers (tenant_id, response_id, question_id, value_choices)
select '00000000-0000-4000-8000-000000000001', r.id, q.id,
  case when r.i % 3 = 0
       then jsonb_build_array(q.options ->> ((r.i * 3) % 5), q.options ->> ((r.i * 3 + 2) % 5))
       else jsonb_build_array(q.options ->> ((r.i * 3) % 5)) end
from seed_resp r
join questions q on q.survey_id = r.survey_id and q.position = 2
where r.slug <> 'services'
  and not exists (select 1 from answers a where a.response_id = r.id and a.question_id = q.id);

-- Comments (standard surveys, long text for the custom one). Two demo comments carry an
-- e-mail address and a phone number so the Responses tab can show masking.
insert into answers (tenant_id, response_id, question_id, value_text)
select '00000000-0000-4000-8000-000000000001', r.id, q.id, r.comment
from (
  select r.*,
    case
      when r.slug = 'nps' and r.i = 7
        then 'Please write to anna.virtanen@example.org about the membership fee.'
      when r.slug = 'nps' and r.i = 19
        then 'Call me on +358 40 123 4567 about the volunteer evenings.'
      when r.slug = 'services' and r.i % 2 = 0
        then r.comments[1 + (r.i * 5) % array_length(r.comments, 1)]
      when r.slug <> 'services' and r.i % 3 <> 0
        then r.comments[1 + (r.i * 5) % array_length(r.comments, 1)]
    end as comment
  from seed_resp r
) r
join questions q on q.survey_id = r.survey_id
  and q.position = case when r.slug = 'services' then 4 else 3 end
where r.comment is not null
  and not exists (select 1 from answers a where a.response_id = r.id and a.question_id = q.id);

-- Student services: services used (one to three options) and campus (dropdown).
insert into answers (tenant_id, response_id, question_id, value_choices)
select '00000000-0000-4000-8000-000000000001', r.id, q.id,
  case q.position
    when 1 then (
      select jsonb_agg(q.options ->> k order by n)
      from unnest(case r.i % 3
                    when 0 then array[(r.i * 2) % 5]
                    when 1 then array[(r.i * 2) % 5, (r.i * 2 + 1) % 5]
                    else array[(r.i * 2) % 5, (r.i * 2 + 2) % 5, (r.i * 2 + 4) % 5] end)
           with ordinality as u(k, n))
    else jsonb_build_array(q.options ->> ((r.i * 7) % 3))
  end
from seed_resp r
join questions q on q.survey_id = r.survey_id and q.position in (1, 3)
where r.slug = 'services'
  and not exists (select 1 from answers a where a.response_id = r.id and a.question_id = q.id);

-- Totals, computed from the seeded answers. Uses "do update" on purpose so a re-run keeps
-- them equal to the answers. Like the worker, only a scale first question (thumbs, nps,
-- rating) gets a distribution; other kinds store {}.
insert into survey_aggregates (survey_id, tenant_id, response_count, distribution)
select s.survey_id, '00000000-0000-4000-8000-000000000001',
  (select count(*) from responses r where r.survey_id = s.survey_id),
  coalesce((
    select jsonb_object_agg(d.k, d.c)
    from (
      select a.value_number::int::text as k, count(*) as c
      from answers a
      join questions q on q.id = a.question_id and q.position = 1
        and q.kind in ('thumbs', 'nps', 'rating')
      where q.survey_id = s.survey_id and a.value_number is not null
      group by 1
    ) d), '{}'::jsonb)
from seed_surveys s
on conflict (survey_id) do update
  set response_count = excluded.response_count, distribution = excluded.distribution;

-- Link views per channel: a few times the responses that came in through it.
insert into survey_channel_views (survey_id, tenant_id, channel, view_count)
select s.survey_id, '00000000-0000-4000-8000-000000000001', c.channel,
  (select count(*) from responses r where r.survey_id = s.survey_id
     and r.channel = c.channel) * c.factor + s.idx * 7
from seed_surveys s
cross join (values ('email'::distribution_channel, 3), ('link', 4), ('qr', 6)) as c(channel, factor)
on conflict (survey_id, channel) do nothing;

-- Contact requests: identified respondents who asked to be contacted, in every status.
insert into contact_requests (id, tenant_id, survey_id, response_id, contact_ref, status,
                              created_at)
select md5('contact-' || r.id)::uuid, '00000000-0000-4000-8000-000000000001', r.survey_id,
       r.id, r.contact_ref,
       (array['new','contacted','done'])[1 + (r.i / 3) % 3]::contact_request_status,
       r.submitted_at + interval '1 hour'
from seed_resp r
where r.contact_ref is not null
on conflict (id) do nothing;

-- ---------------------------------------------------------------------------
-- Showcase: "Member experience 2026", a live NPS survey made to show every part of
-- Results at once (121 answers, 14 Sept - 30 Nov 2026). Written out answer by
-- answer, so what each tab shows is exact:
-- - Link segments (the Segment filter): members 76, volunteers 31, board 14. NPS +17.
-- - AI segment builder: 80 newsletter readers (numeric LianaMailer contact ids) and
--   41 anonymous answers from the public link and QR code. The builder suggests six
--   segments: Detractors (28), Promoters (36), Detractors who chose "Price" (14),
--   Readers who asked to be contacted (9), Promoters who chose "Events" (14) and
--   Detractors who chose "Communication" (8). Promoters who chose "Community" and
--   the passives are left out by the limit of six.
-- - Comment insights (mock theme writer): Price, Communication, Events, Community.
-- - Newsletter readers have contact ids 10101-10180, off the demo LianaMailer lists
--   (10001-10050) that the connector's tests use.
-- ---------------------------------------------------------------------------

insert into surveys (id, tenant_id, title, type, status, created_by, created_at, opens_at,
                     closes_at, published_at, link_token) values
  ('00000000-0000-4000-8000-000000000215', '00000000-0000-4000-8000-000000000001',
   'Member experience 2026', 'nps', 'live', '00000000-0000-4000-8000-000000000101',
   '2026-09-10 10:00+03', '2026-09-14 08:00+03', null, '2026-09-14 08:00+03',
   'demo-member-experience-0215')
on conflict (id) do nothing;

insert into survey_links (link_token, survey_id, tenant_id) values
  ('demo-member-experience-0215', '00000000-0000-4000-8000-000000000215',
   '00000000-0000-4000-8000-000000000001')
on conflict do nothing;

insert into questions (tenant_id, survey_id, position, kind, prompt, options) values
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000215', 1, 'nps',
   'How likely are you to recommend Example Members Association to a friend?', '[]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000215', 2, 'reasons',
   'What shaped your score most?',
   '["Events","Member benefits","Communication","Price","Community"]'),
  ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000215', 3, 'text',
   'What is the main reason for your score?', '[]')
on conflict (survey_id, position) do nothing;

-- One row per answer: contact id (newsletter readers only), channel, link segment,
-- time (Helsinki), score, reason, comment and "Contact me".
create temp table showcase_resp on commit drop as
select md5('resp-showcase-' || i)::uuid as id, md5('link-showcase-' || i) as link_token_hash,
       i, contact_ref, channel, segment,
       (submitted::timestamp at time zone 'Europe/Helsinki') as submitted_at,
       score, reason, comment, contact_me
from (values
  (1, null, 'link', 'members', '2026-09-14 13:17', 4, 'Price', null, false),
  (2, '10101', 'email', 'volunteers', '2026-09-14 18:34', 5, 'Communication', 'Information arrives after decisions are made.', false),
  (3, '10102', 'email', 'members', '2026-09-15 10:51', 3, 'Member benefits', 'I barely use the benefits I pay for.', false),
  (4, '10103', 'email', 'members', '2026-09-15 15:08', 6, 'Price', 'I may cancel: the cost is hard to justify.', true),
  (5, '10104', 'email', 'members', '2026-09-16 20:25', 6, 'Price', 'I may cancel: the cost is hard to justify.', false),
  (6, '10105', 'email', 'board', '2026-09-17 12:42', 3, 'Member benefits', 'Benefits have got worse every year.', false),
  (7, '10106', 'email', 'volunteers', '2026-09-17 17:59', 6, 'Communication', 'The mailing list sends the same news over and over.', false),
  (8, '10107', 'email', 'members', '2026-09-18 09:16', 2, 'Price', 'The membership fee went up again and I am not sure it is worth it.', true),
  (9, '10108', 'email', 'members', '2026-09-19 14:33', 2, 'Communication', 'Far too many emails, I stopped opening them.', false),
  (10, null, 'qr', 'volunteers', '2026-09-19 19:50', 8, 'Events', 'More events outside the capital would make it a ten.', false),
  (11, null, 'link', 'members', '2026-09-20 11:07', 7, 'Communication', 'Information about benefits is hard to find.', false),
  (12, '10109', 'email', 'board', '2026-09-21 16:24', 7, 'Communication', 'More news about decisions made by the board, please.', false),
  (13, '10110', 'email', 'members', '2026-09-21 08:41', 3, 'Communication', 'I never hear about decisions until they are in the newsletter.', true),
  (14, null, 'link', 'members', '2026-09-22 13:58', 7, 'Events', null, false),
  (15, '10111', 'email', 'members', '2026-09-22 18:15', 8, 'Communication', 'Information about benefits is hard to find.', false),
  (16, '10112', 'email', 'board', '2026-09-23 10:32', 5, 'Price', 'Too expensive for what I get, the price rise was a surprise.', false),
  (17, null, 'qr', 'volunteers', '2026-09-24 15:49', 4, 'Communication', 'Information arrives after decisions are made.', false),
  (18, '10113', 'email', 'members', '2026-09-24 20:06', 6, 'Communication', 'Far too many emails, I stopped opening them.', true),
  (19, null, 'link', 'board', '2026-09-25 12:23', 8, 'Communication', 'More news about decisions made by the board, please.', false),
  (20, null, 'link', 'volunteers', '2026-09-26 17:40', 8, 'Events', 'The meetups are nice, but often on weekdays.', false),
  (21, null, 'qr', 'members', '2026-09-26 09:57', 4, 'Price', 'The fee is now higher than in similar associations.', false),
  (22, null, 'link', 'board', '2026-09-27 14:14', 6, 'Price', 'The membership fee went up again and I am not sure it is worth it.', false),
  (23, '10114', 'email', 'members', '2026-09-28 19:31', 6, 'Member benefits', 'I barely use the benefits I pay for.', false),
  (24, '10115', 'email', 'members', '2026-09-28 11:48', 10, 'Events', 'Every event I have joined has been well organised.', false),
  (25, null, 'link', 'board', '2026-09-29 16:05', 10, 'Member benefits', null, false),
  (26, '10116', 'email', 'members', '2026-09-29 08:22', 3, 'Price', 'The membership fee went up again and I am not sure it is worth it.', false),
  (27, '10117', 'email', 'members', '2026-09-30 13:39', 10, 'Events', 'Loved the meetups, I always meet new people there.', false),
  (28, null, 'qr', 'volunteers', '2026-10-01 18:56', 10, 'Community', 'A welcoming group, I am glad I joined.', false),
  (29, '10118', 'email', 'volunteers', '2026-10-01 10:13', 10, 'Community', 'A welcoming group, I am glad I joined.', false),
  (30, null, 'link', 'members', '2026-10-02 15:30', 5, 'Communication', null, false),
  (31, '10119', 'email', 'members', '2026-10-03 20:47', 10, 'Member benefits', 'The benefits are the reason I renewed.', false),
  (32, null, 'link', 'members', '2026-10-03 12:04', 3, 'Price', null, false),
  (33, '10120', 'email', 'board', '2026-10-04 17:21', 2, 'Price', 'The membership fee went up again and I am not sure it is worth it.', false),
  (34, '10121', 'email', 'members', '2026-10-05 09:38', 3, 'Communication', 'The mailing list sends the same news over and over.', true),
  (35, '10122', 'email', 'volunteers', '2026-10-05 14:55', 10, 'Community', 'Friendly people and a real sense of community.', false),
  (36, '10123', 'email', 'members', '2026-10-06 19:12', 10, 'Member benefits', 'The member discounts alone pay for the membership.', false),
  (37, '10124', 'email', 'volunteers', '2026-10-06 11:29', 10, 'Events', 'Every event I have joined has been well organised.', false),
  (38, null, 'qr', 'members', '2026-10-07 16:46', 9, 'Community', null, false),
  (39, '10125', 'email', 'members', '2026-10-08 08:03', 10, 'Events', 'The summer fair and the sauna evening were great.', false),
  (40, '10126', 'email', 'members', '2026-10-08 13:20', 6, 'Price', 'I may cancel: the cost is hard to justify.', false),
  (41, null, 'link', 'members', '2026-10-09 18:37', 7, 'Communication', 'Good, but the emails could be clearer about what is coming up.', false),
  (42, '10127', 'email', 'members', '2026-10-10 10:54', 10, 'Member benefits', 'The member discounts alone pay for the membership.', false),
  (43, null, 'link', 'volunteers', '2026-10-10 15:11', 9, 'Community', 'Volunteering here is the highlight of my month.', false),
  (44, '10128', 'email', 'volunteers', '2026-10-11 20:28', 7, 'Events', 'I would join more if the evening events started a bit later.', false),
  (45, '10129', 'email', 'members', '2026-10-12 12:45', 7, 'Communication', 'Good, but the emails could be clearer about what is coming up.', false),
  (46, null, 'qr', 'volunteers', '2026-10-12 17:02', 10, 'Community', 'Friendly people and a real sense of community.', false),
  (47, '10130', 'email', 'members', '2026-10-13 09:19', 7, 'Communication', 'Good, but the emails could be clearer about what is coming up.', false),
  (48, '10131', 'email', 'volunteers', '2026-10-13 14:36', 10, 'Events', 'Loved the meetups, I always meet new people there.', false),
  (49, '10132', 'email', 'members', '2026-10-14 19:53', 8, 'Communication', 'I would like one monthly summary instead of many separate messages.', false),
  (50, '10133', 'email', 'members', '2026-10-15 11:10', 9, 'Events', 'The summer fair and the sauna evening were great.', false),
  (51, '10134', 'email', 'members', '2026-10-15 16:27', 7, 'Events', 'I would join more if the evening events started a bit later.', false),
  (52, '10135', 'email', 'members', '2026-10-16 08:44', 8, 'Communication', 'I would like one monthly summary instead of many separate messages.', false),
  (53, null, 'link', 'members', '2026-10-17 13:01', 2, 'Member benefits', 'I barely use the benefits I pay for.', false),
  (54, '10136', 'email', 'volunteers', '2026-10-17 18:18', 9, 'Events', 'Loved the meetups, I always meet new people there.', false),
  (55, null, 'link', 'members', '2026-10-18 10:35', 10, 'Events', null, false),
  (56, null, 'qr', 'members', '2026-10-19 15:52', 10, 'Member benefits', 'The member discounts alone pay for the membership.', false),
  (57, '10137', 'email', 'members', '2026-10-19 20:09', 5, 'Member benefits', 'The partner discounts are not useful outside the capital.', false),
  (58, '10138', 'email', 'members', '2026-10-20 12:26', 9, 'Events', 'Loved the meetups, I always meet new people there.', false),
  (59, null, 'link', 'members', '2026-10-20 17:43', 10, 'Member benefits', null, false),
  (60, null, 'link', 'board', '2026-10-21 09:00', 10, 'Member benefits', null, false),
  (61, '10139', 'email', 'members', '2026-10-22 14:17', 9, 'Events', 'Every event I have joined has been well organised.', false),
  (62, '10140', 'email', 'members', '2026-10-22 19:34', 10, 'Member benefits', 'The benefits are the reason I renewed.', false),
  (63, '10141', 'email', 'members', '2026-10-23 11:51', 6, 'Member benefits', 'Benefits have got worse every year.', false),
  (64, '10142', 'email', 'members', '2026-10-24 16:08', 3, 'Price', 'Too expensive for what I get, the price rise was a surprise.', true),
  (65, '10143', 'email', 'members', '2026-10-24 08:25', 7, 'Events', 'More events outside the capital would make it a ten.', false),
  (66, '10144', 'email', 'members', '2026-10-25 13:42', 9, 'Community', 'A welcoming group, I am glad I joined.', false),
  (67, '10145', 'email', 'members', '2026-10-26 18:59', 6, 'Communication', 'I never hear about decisions until they are in the newsletter.', false),
  (68, '10146', 'email', 'members', '2026-10-26 10:16', 9, 'Community', 'Volunteering here is the highlight of my month.', false),
  (69, '10147', 'email', 'members', '2026-10-27 15:33', 3, 'Price', 'Too expensive for what I get, the price rise was a surprise.', false),
  (70, '10148', 'email', 'members', '2026-10-27 20:50', 5, 'Communication', 'Information arrives after decisions are made.', true),
  (71, '10149', 'email', 'members', '2026-10-28 12:07', 9, 'Member benefits', 'Great benefits, I use the insurance discount every year.', false),
  (72, null, 'qr', 'members', '2026-10-29 17:24', 8, 'Events', null, false),
  (73, '10150', 'email', 'members', '2026-10-29 09:41', 2, 'Price', 'The membership fee went up again and I am not sure it is worth it.', true),
  (74, '10151', 'email', 'volunteers', '2026-10-30 14:58', 10, 'Community', 'Friendly people and a real sense of community.', false),
  (75, null, 'link', 'members', '2026-10-31 19:15', 6, 'Price', 'Too expensive for what I get, the price rise was a surprise.', false),
  (76, '10152', 'email', 'volunteers', '2026-10-31 11:32', 9, 'Community', 'I got involved quickly and made good friends.', false),
  (77, '10153', 'email', 'volunteers', '2026-11-01 16:49', 10, 'Community', 'Volunteering here is the highlight of my month.', false),
  (78, '10154', 'email', 'board', '2026-11-02 08:06', 10, 'Member benefits', 'The member discounts alone pay for the membership.', false),
  (79, '10155', 'email', 'members', '2026-11-02 13:23', 5, 'Price', 'The fee is now higher than in similar associations.', false),
  (80, '10156', 'email', 'members', '2026-11-03 18:40', 4, 'Price', 'The fee is now higher than in similar associations.', true),
  (81, '10157', 'email', 'members', '2026-11-03 10:57', 9, 'Events', 'The autumn events were the best ones so far.', false),
  (82, '10158', 'email', 'members', '2026-11-04 15:14', 6, 'Price', 'The fee is now higher than in similar associations.', false),
  (83, '10159', 'email', 'members', '2026-11-05 20:31', 10, 'Member benefits', 'The member discounts alone pay for the membership.', false),
  (84, '10160', 'email', 'board', '2026-11-05 12:48', 5, 'Member benefits', 'The partner discounts are not useful outside the capital.', false),
  (85, null, 'link', 'members', '2026-11-06 17:05', 4, 'Communication', 'Far too many emails, I stopped opening them.', false),
  (86, null, 'qr', 'board', '2026-11-07 09:22', 8, 'Communication', null, false),
  (87, null, 'link', 'volunteers', '2026-11-07 14:39', 9, 'Events', 'Every event I have joined has been well organised.', false),
  (88, '10161', 'email', 'members', '2026-11-08 19:56', 6, 'Price', 'Too expensive for what I get, the price rise was a surprise.', false),
  (89, '10162', 'email', 'volunteers', '2026-11-09 11:13', 7, 'Events', 'The meetups are nice, but often on weekdays.', false),
  (90, '10163', 'email', 'volunteers', '2026-11-09 16:30', 7, 'Events', 'The meetups are nice, but often on weekdays.', false),
  (91, '10164', 'email', 'members', '2026-11-10 08:47', 8, 'Events', 'The meetups are nice, but often on weekdays.', false),
  (92, null, 'link', 'members', '2026-11-10 13:04', 7, 'Events', 'I would join more if the evening events started a bit later.', false),
  (93, '10165', 'email', 'board', '2026-11-11 18:21', 9, 'Member benefits', 'Great benefits, I use the insurance discount every year.', false),
  (94, null, 'qr', 'volunteers', '2026-11-12 10:38', 10, 'Events', 'The summer fair and the sauna evening were great.', false),
  (95, '10166', 'email', 'board', '2026-11-12 15:55', 8, 'Communication', 'Information about benefits is hard to find.', false),
  (96, null, 'link', 'members', '2026-11-13 20:12', 8, 'Communication', 'I would like one monthly summary instead of many separate messages.', false),
  (97, '10167', 'email', 'members', '2026-11-14 12:29', 8, 'Events', 'More events outside the capital would make it a ten.', false),
  (98, '10168', 'email', 'members', '2026-11-14 17:46', 10, 'Events', 'The autumn events were the best ones so far.', false),
  (99, '10169', 'email', 'volunteers', '2026-11-15 09:03', 7, 'Events', 'More events outside the capital would make it a ten.', false),
  (100, '10170', 'email', 'volunteers', '2026-11-16 14:20', 10, 'Community', 'Friendly people and a real sense of community.', false),
  (101, null, 'link', 'members', '2026-11-16 19:37', 10, 'Events', 'The autumn events were the best ones so far.', false),
  (102, null, 'qr', 'members', '2026-11-17 11:54', 10, 'Community', 'Volunteering here is the highlight of my month.', false),
  (103, '10171', 'email', 'volunteers', '2026-11-17 16:11', 10, 'Community', 'I got involved quickly and made good friends.', false),
  (104, null, 'link', 'members', '2026-11-18 08:28', 9, 'Events', 'The summer fair and the sauna evening were great.', false),
  (105, '10172', 'email', 'volunteers', '2026-11-19 13:45', 10, 'Community', 'A welcoming group, I am glad I joined.', false),
  (106, '10173', 'email', 'members', '2026-11-19 18:02', 8, 'Communication', 'More news about decisions made by the board, please.', false),
  (107, '10174', 'email', 'volunteers', '2026-11-20 10:19', 10, 'Events', 'The autumn events were the best ones so far.', false),
  (108, null, 'link', 'volunteers', '2026-11-21 15:36', 9, 'Community', 'I got involved quickly and made good friends.', false),
  (109, null, 'qr', 'volunteers', '2026-11-21 20:53', 10, 'Community', 'Friendly people and a real sense of community.', false),
  (110, '10175', 'email', 'board', '2026-11-22 12:10', 9, 'Member benefits', 'The benefits are the reason I renewed.', false),
  (111, '10176', 'email', 'members', '2026-11-23 17:27', 9, 'Community', 'I got involved quickly and made good friends.', false),
  (112, null, 'link', 'members', '2026-11-23 09:44', 9, 'Events', 'The autumn events were the best ones so far.', false),
  (113, null, 'link', 'members', '2026-11-24 14:01', 9, 'Member benefits', 'The benefits are the reason I renewed.', false),
  (114, null, 'qr', 'members', '2026-11-24 19:18', 10, 'Community', null, false),
  (115, '10177', 'email', 'members', '2026-11-25 11:35', 9, 'Events', 'The autumn events were the best ones so far.', false),
  (116, '10178', 'email', 'volunteers', '2026-11-26 16:52', 9, 'Community', 'Volunteering here is the highlight of my month.', false),
  (117, '10179', 'email', 'members', '2026-11-26 08:09', 10, 'Member benefits', 'Great benefits, I use the insurance discount every year.', false),
  (118, '10180', 'email', 'volunteers', '2026-11-27 13:26', 10, 'Events', 'The summer fair and the sauna evening were great.', false),
  (119, null, 'link', 'volunteers', '2026-11-28 18:43', 10, 'Events', 'Loved the meetups, I always meet new people there.', false),
  (120, null, 'link', 'members', '2026-11-28 10:00', 10, 'Member benefits', 'The member discounts alone pay for the membership.', false),
  (121, null, 'qr', 'members', '2026-11-29 15:17', 9, 'Events', 'Loved the meetups, I always meet new people there.', false)
) as t(i, contact_ref, channel, segment, submitted, score, reason, comment, contact_me);

insert into responses (id, tenant_id, survey_id, submitted_at, link_token_hash, contact_ref,
                       channel, segment, contact_requested, contact_requested_at)
select id, '00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000215',
       submitted_at, link_token_hash, contact_ref, channel::distribution_channel, segment,
       contact_me, case when contact_me then submitted_at end
from showcase_resp
on conflict (survey_id, link_token_hash) do nothing;

insert into answers (tenant_id, response_id, question_id, value_number, value_choices,
                     value_text)
select '00000000-0000-4000-8000-000000000001', r.id, q.id,
       case q.position when 1 then r.score end,
       case q.position when 2 then jsonb_build_array(r.reason) end,
       case q.position when 3 then r.comment end
from showcase_resp r
join questions q on q.survey_id = '00000000-0000-4000-8000-000000000215'
where (q.position <> 3 or r.comment is not null)
  and not exists (select 1 from answers a where a.response_id = r.id and a.question_id = q.id);

-- "Contact me" requests, in every status.
insert into contact_requests (id, tenant_id, survey_id, response_id, contact_ref, status,
                              created_at)
select md5('contact-' || r.id)::uuid, '00000000-0000-4000-8000-000000000001',
       '00000000-0000-4000-8000-000000000215', r.id, r.contact_ref,
       (array['new','contacted','done'])[1 + r.i % 3]::contact_request_status,
       r.submitted_at + interval '1 hour'
from showcase_resp r
where r.contact_me
on conflict (id) do nothing;

insert into survey_aggregates (survey_id, tenant_id, response_count, distribution)
select '00000000-0000-4000-8000-000000000215', '00000000-0000-4000-8000-000000000001',
  (select count(*) from responses where survey_id = '00000000-0000-4000-8000-000000000215'),
  (select jsonb_object_agg(d.k, d.c) from (
     select a.value_number::int::text as k, count(*) as c
     from answers a join questions q on q.id = a.question_id and q.position = 1
     where q.survey_id = '00000000-0000-4000-8000-000000000215' and a.value_number is not null
     group by 1) d)
on conflict (survey_id) do update
  set response_count = excluded.response_count, distribution = excluded.distribution;

-- Link views: 80 newsletter answers from about 400 opens, the rest from the link and QR.
insert into survey_channel_views (survey_id, tenant_id, channel, view_count) values
  ('00000000-0000-4000-8000-000000000215', '00000000-0000-4000-8000-000000000001', 'email', 412),
  ('00000000-0000-4000-8000-000000000215', '00000000-0000-4000-8000-000000000001', 'link', 118),
  ('00000000-0000-4000-8000-000000000215', '00000000-0000-4000-8000-000000000001', 'qr', 61)
on conflict (survey_id, channel) do nothing;

commit;

-- ---------------------------------------------------------------------------
-- A second organisation, LUT Students, to show that organisations are kept
-- apart: its own login on the demo server, the user menu locally (dev auth only). It has its own user,
-- a live thumbs survey and a closed NPS survey with responses, and a draft.
-- ---------------------------------------------------------------------------

begin;

select set_config('app.tenant_id', '00000000-0000-4000-8000-000000000002', true);

insert into tenants (id, name) values
  ('00000000-0000-4000-8000-000000000002', 'LUT Students')
on conflict (id) do nothing;

insert into users (id, tenant_id, name, email) values
  ('00000000-0000-4000-8000-000000000102', '00000000-0000-4000-8000-000000000002',
   'Mikko Korhonen', 'mikko.korhonen@example.org')
on conflict (id) do nothing;

insert into surveys (id, tenant_id, title, type, status, created_by, created_at, opens_at,
                     closes_at, published_at, link_token, accent_color, background_color) values
  ('00000000-0000-4000-8000-000000000221', '00000000-0000-4000-8000-000000000002',
   'Course feedback', 'thumbs', 'live', '00000000-0000-4000-8000-000000000102',
   '2026-09-05 18:00+03', '2026-09-08 18:00+03', null, '2026-09-08 18:00+03',
   'demo-course-feedback-0221', '#1B4F9C', '#F6F7F9'),
  ('00000000-0000-4000-8000-000000000222', '00000000-0000-4000-8000-000000000002',
   'Membership NPS', 'nps', 'closed', '00000000-0000-4000-8000-000000000102',
   '2026-09-05 18:30+03', '2026-09-10 09:00+03', '2026-11-10 18:00+02', '2026-09-10 09:00+03',
   'demo-membership-nps-0222', '#1B4F9C', '#FFFFFF'),
  ('00000000-0000-4000-8000-000000000223', '00000000-0000-4000-8000-000000000002',
   'Orientation week sign-up', 'custom', 'draft', '00000000-0000-4000-8000-000000000102',
   '2026-11-02 12:00+02', null, null, null, null, '#1B4F9C', '#FFFFFF')
on conflict (id) do nothing;

insert into survey_links (link_token, survey_id, tenant_id)
select link_token, id, tenant_id from surveys
where id in ('00000000-0000-4000-8000-000000000221', '00000000-0000-4000-8000-000000000222')
on conflict do nothing;

insert into questions (tenant_id, survey_id, position, kind, prompt, options, required) values
  ('00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000221', 1, 'thumbs',
   'How was today''s lecture?', '[]', true),
  ('00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000221', 2, 'reasons',
   'What could be better?',
   '["Too fast","Too slow","Unclear slides","Start time","Room too full"]', false),
  ('00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000221', 3, 'text',
   'Anything else for the teacher?', '[]', false),
  ('00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000222', 1, 'nps',
   'How likely are you to recommend a LUT Students membership to a friend?', '[]', true),
  ('00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000222', 2, 'reasons',
   'What shaped your score?',
   '["Events","Student discounts","Price","Study support","Community"]', false),
  ('00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000222', 3, 'text',
   'Anything else you want to tell us?', '[]', false),
  ('00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000223', 1,
   'single_choice', 'Which day can you come?', '["Monday","Tuesday","Wednesday"]', true),
  ('00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000223', 2,
   'multiple_choice', 'What else would you join?', '["Campus tour","Sauna evening","Sports day"]', false)
on conflict (survey_id, position) do nothing;

create temp table students_resp on commit drop as
select b.*,
  case b.slug
    -- Thumbs: 0 Not for me, 1 Good, 2 Loved it.
    when 'course' then case when b.i % 6 = 0 then 0 when b.i % 6 in (1, 3) then 1 else 2 end
    else (array[2,5,6,7,8,8,9,9,9,10,10,6,7,9,10])[1 + (b.i * 7) % 15]
  end as score,
  case when b.i % 4 <> 0 then b.comments[1 + (b.i * 3) % array_length(b.comments, 1)] end
    as comment
from (
  select s.survey_id, s.slug, s.comments, g as i,
    md5('resp-students-' || s.slug || '-' || g)::uuid as id,
    md5('link-students-' || s.slug || '-' || g) as link_token_hash,
    ((s.first_day + floor((g - 1) * s.days::numeric / s.n) * interval '1 day'
      + ((g * 5) % 4) * interval '1 hour') at time zone 'Europe/Helsinki') as submitted_at,
    (array['link','email','qr'])[1 + g % 3] as channel
  from (values
    ('00000000-0000-4000-8000-000000000221'::uuid, 'course', 24,
     '2026-09-08 20:00'::timestamp, 70, array[
       'Great lecture, thanks!',
       'The room was too full on Tuesday.',
       'More examples at the end, please.',
       'The exercises really helped.',
       'Could we start at 10:15 instead?']),
    ('00000000-0000-4000-8000-000000000222'::uuid, 'membership', 30,
     '2026-09-10 12:00'::timestamp, 60, array[
       'More weekend events, please.',
       'The student discounts are worth it.',
       'The common room needs an update.',
       'Friendly people and a good community.'])
  ) as s(survey_id, slug, n, first_day, days, comments)
  cross join lateral generate_series(1, s.n) g
) b;

insert into responses (id, tenant_id, survey_id, submitted_at, link_token_hash, channel)
select id, '00000000-0000-4000-8000-000000000002', survey_id, submitted_at, link_token_hash,
       channel::distribution_channel
from students_resp
on conflict (survey_id, link_token_hash) do nothing;

insert into answers (tenant_id, response_id, question_id, value_number)
select '00000000-0000-4000-8000-000000000002', r.id, q.id, r.score
from students_resp r
join questions q on q.survey_id = r.survey_id and q.position = 1
where not exists (select 1 from answers a where a.response_id = r.id and a.question_id = q.id);

-- Reasons: thumbs only after "Not for me", NPS for everyone.
insert into answers (tenant_id, response_id, question_id, value_choices)
select '00000000-0000-4000-8000-000000000002', r.id, q.id,
  jsonb_build_array(q.options ->> ((r.i * 3) % 5))
from students_resp r
join questions q on q.survey_id = r.survey_id and q.position = 2
where (r.slug = 'membership' or r.score = 0)
  and not exists (select 1 from answers a where a.response_id = r.id and a.question_id = q.id);

insert into answers (tenant_id, response_id, question_id, value_text)
select '00000000-0000-4000-8000-000000000002', r.id, q.id, r.comment
from students_resp r
join questions q on q.survey_id = r.survey_id and q.position = 3
where r.comment is not null
  and not exists (select 1 from answers a where a.response_id = r.id and a.question_id = q.id);

insert into survey_aggregates (survey_id, tenant_id, response_count, distribution)
select s.id, '00000000-0000-4000-8000-000000000002',
  (select count(*) from responses r where r.survey_id = s.id),
  coalesce((
    select jsonb_object_agg(d.k, d.c)
    from (
      select a.value_number::int::text as k, count(*) as c
      from answers a
      join questions q on q.id = a.question_id and q.position = 1
      where q.survey_id = s.id and a.value_number is not null
      group by 1
    ) d), '{}'::jsonb)
from surveys s
where s.id in ('00000000-0000-4000-8000-000000000221', '00000000-0000-4000-8000-000000000222')
on conflict (survey_id) do update
  set response_count = excluded.response_count, distribution = excluded.distribution;

insert into survey_channel_views (survey_id, tenant_id, channel, view_count)
select s.id, '00000000-0000-4000-8000-000000000002', c.channel,
  (select count(*) from responses r where r.survey_id = s.id and r.channel = c.channel)
    * c.factor + 5
from surveys s
cross join (values ('email'::distribution_channel, 3), ('link', 4), ('qr', 6)) as c(channel, factor)
where s.id in ('00000000-0000-4000-8000-000000000221', '00000000-0000-4000-8000-000000000222')
on conflict (survey_id, channel) do nothing;

commit;

-- Built-in templates are product content and come from the migrations
-- (20261117090000_templates_and_thank_you.sql), not from this demo seed.

