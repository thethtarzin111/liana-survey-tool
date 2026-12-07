-- migrate:up

-- AI segment builder (Results -> Segment builder). An audience segment is a group of
-- a survey's newsletter readers that deserves its own follow-up in LianaAutomation,
-- e.g. "Detractors who chose Membership fee". It is saved as a rule (answer group,
-- reason, comment theme, "Contact me"), never as free text the AI wrote, so who is
-- in it is always computed in code and can be checked.
create table audience_segments (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references tenants(id) on delete cascade,
  survey_id        uuid not null references surveys(id) on delete cascade,
  -- The tag LianaAutomation filters on (event survey_segment, item segment_key).
  -- Fixed once saved, so a segment built in LianaAutomation keeps working.
  key              text not null
                   check (key ~ '^[a-z0-9](?:[a-z0-9-]{0,58}[a-z0-9])?$'),
  name             text not null check (char_length(name) between 1 and 80),
  description      text not null default '' check (char_length(description) <= 300),
  suggested_action text not null default '' check (char_length(suggested_action) <= 300),
  -- {"answer_group": "detractors", "reason": "Membership fee", "theme": "Price",
  --  "contact_requested": true}; every key is optional, all of them must match.
  rule             jsonb not null,
  source           text not null default 'ai' check (source in ('ai', 'manual')),
  created_by       uuid references users(id) on delete set null,
  created_at       timestamptz not null default now(),
  members_updated_at timestamptz,
  last_sent_at     timestamptz,
  unique (tenant_id, key)
);

create index audience_segments_survey on audience_segments (survey_id, created_at);

alter table audience_segments enable row level security;
alter table audience_segments force row level security;
create policy tenant_isolation on audience_segments
  using (tenant_id = app_tenant_id()) with check (tenant_id = app_tenant_id());

-- Who is in a segment: identified (newsletter) responses only, by their LianaMailer
-- contact id. No email address: the connector looks it up when it sends.
-- event_id is the segment's survey_segment event in the sync log, once sent.
-- matches is false for a reader who was sent and then no longer met the rule (their
-- answer changed): LianaAutomation has them, so they stay, counted apart.
create table audience_segment_members (
  segment_id   uuid not null references audience_segments(id) on delete cascade,
  tenant_id    uuid not null references tenants(id) on delete cascade,
  response_id  uuid not null references responses(id) on delete cascade,
  contact_ref  text not null,
  added_at     timestamptz not null default now(),
  event_id     uuid references integration_events(id) on delete set null,
  matches      boolean not null default true,
  primary key (segment_id, response_id)
);

create index audience_segment_members_unsent on audience_segment_members (segment_id)
  where event_id is null;

alter table audience_segment_members enable row level security;
alter table audience_segment_members force row level security;
create policy tenant_isolation on audience_segment_members
  using (tenant_id = app_tenant_id()) with check (tenant_id = app_tenant_id());

-- The segment a survey_segment event belongs to (the sync log keeps the event when
-- the segment is deleted).
alter table integration_events
  add column segment_id uuid references audience_segments(id) on delete set null;

-- migrate:down
alter table integration_events drop column segment_id;
drop table audience_segment_members;
drop table audience_segments;
