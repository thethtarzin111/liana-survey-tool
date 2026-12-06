-- migrate:up

-- LianaMailer send lists (a live survey's "Send through LianaMailer" card). The survey
-- tool builds a list in LianaMailer from one of the organisation's lists, leaving out
-- contacts who already got this survey or were surveyed within the rest period, and
-- the newsletter with the survey snippet is sent to it.
create table lianamailer_send_lists (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references tenants(id) on delete cascade,
  survey_id        uuid not null references surveys(id) on delete cascade,
  -- The LianaMailer list the contacts came from, and the one made for this survey.
  source_list_id   bigint not null,
  source_list_name text not null,
  list_id          bigint,
  list_name        text not null,
  -- Contacts on the source list; left out because they got this survey already, or
  -- another one within rest_days; without an email address in LianaMailer; and
  -- put on the new list (invited).
  members          integer not null default 0,
  this_survey      integer not null default 0,
  recently         integer not null default 0,
  no_email         integer not null default 0,
  invited          integer not null default 0,
  rest_days        integer not null,
  -- filling: the LianaMailer list is being made; ready: done; failed: see last_error.
  status           text not null default 'filling' check (status in ('filling', 'ready', 'failed')),
  last_error       text,
  created_by       uuid references users(id) on delete set null,
  created_at       timestamptz not null default now()
);

create index lianamailer_send_lists_survey on lianamailer_send_lists (survey_id, created_at desc);

alter table lianamailer_send_lists enable row level security;
alter table lianamailer_send_lists force row level security;
create policy tenant_isolation on lianamailer_send_lists
  using (tenant_id = app_tenant_id()) with check (tenant_id = app_tenant_id());

-- Who was asked which survey: one row per survey and LianaMailer contact id, made
-- when the contact is put on a send list. Answers are not copied here: they are in
-- responses (contact_ref). No email address.
create table survey_invitations (
  survey_id    uuid not null references surveys(id) on delete cascade,
  tenant_id    uuid not null references tenants(id) on delete cascade,
  contact_ref  text not null,
  invited_at   timestamptz not null default now(),
  send_list_id uuid references lianamailer_send_lists(id) on delete cascade,
  primary key (survey_id, contact_ref)
);

create index survey_invitations_contact on survey_invitations (tenant_id, contact_ref, invited_at);
create index responses_contact_ref on responses (contact_ref, submitted_at)
  where contact_ref is not null;

alter table survey_invitations enable row level security;
alter table survey_invitations force row level security;
create policy tenant_isolation on survey_invitations
  using (tenant_id = app_tenant_id()) with check (tenant_id = app_tenant_id());

-- The organisation's rule against survey fatigue: a contact who was asked, or who
-- answered, any survey within rest_days is left out of new send lists. 0 = off.
create table survey_contact_rules (
  tenant_id  uuid primary key references tenants(id) on delete cascade,
  rest_days  integer not null default 30 check (rest_days between 0 and 365),
  updated_at timestamptz not null default now()
);

alter table survey_contact_rules enable row level security;
alter table survey_contact_rules force row level security;
create policy tenant_isolation on survey_contact_rules
  using (tenant_id = app_tenant_id()) with check (tenant_id = app_tenant_id());

-- migrate:down
drop table survey_contact_rules;
drop index responses_contact_ref;
drop table survey_invitations;
drop table lianamailer_send_lists;
