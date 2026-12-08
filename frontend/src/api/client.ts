// Small fetch wrapper. Later, generate typed calls from docs/api/openapi.yaml.

export type CurrentUser = {
  user_id: string;
  tenant_id: string;
  tenant_name: string;
  name: string;
  email: string;
};

/** A demo organisation the dev-auth gateway can switch to. */
export type DemoOrganization = {
  tenant_id: string;
  tenant_name: string;
  user_name: string;
  current: boolean;
};

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly body: unknown,
    message: string,
  ) {
    super(message);
  }
}

async function responseBody(res: Response): Promise<unknown> {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

export async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(path, { headers: { Accept: 'application/json' } });
  if (!res.ok) throw new ApiError(res.status, await responseBody(res), `${res.status} ${res.statusText} for ${path}`);
  return (await res.json()) as T;
}

export const api = {
  me: () => getJson<CurrentUser>('/api/v1/me'),
  /** Dev auth only: the demo organisations. Real login has no such list. */
  demoOrganizations: () => getJson<DemoOrganization[]>('/api/v1/me/organizations'),
  /** Dev auth only: signs this browser in to another demo organisation. */
  switchOrganization: (tenantId: string) => send<CurrentUser>('PUT', '/api/v1/me/organizations', { tenant_id: tenantId }),
  /** Demo server only: signs in with a demo login. A wrong email or password is a 401. */
  login: (email: string, password: string) => send<CurrentUser>('POST', '/api/v1/auth/login', { email, password }),
  /** Ends the session. login_required is false locally, where everyone stays signed in. */
  logout: () => send<{ login_required: boolean }>('POST', '/api/v1/auth/logout'),
  survey: (id: string) => getJson<Survey>(`/api/v1/surveys/${encodeURIComponent(id)}`),
  createSurvey: async (type: SurveyType): Promise<Survey> => {
    const res = await fetch('/api/v1/surveys', {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({ type }),
    });
    if (!res.ok) throw new Error('Could not save the survey draft.');
    return (await res.json()) as Survey;
  },
  updateSurvey: async (
    id: string,
    changes: Partial<
      Pick<Survey, 'title' | 'reader_title' | 'description' | 'thank_you' | keyof ReaderOptions | 'accent_color' | 'background_color'> &
        SurveySettings
    >,
  ): Promise<Survey> => {
    const res = await fetch(`/api/v1/surveys/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(changes),
    });
    if (!res.ok) {
      throw new ApiError(res.status, await responseBody(res), 'Could not save the survey draft.');
    }
    return (await res.json()) as Survey;
  },
  listSurveys: (filters: { q?: string; status?: SurveyStatus } = {}) => {
    const params = new URLSearchParams();
    if (filters.q) params.set('q', filters.q);
    if (filters.status) params.set('status', filters.status);
    const query = params.toString();
    return getJson<SurveyListItem[]>(`/api/v1/surveys${query ? `?${query}` : ''}`);
  },
  /** Card status for the Integrations page. */
  integrations: () => getJson<IntegrationsStatus>(INTEGRATIONS),
  /** Wizard step 1. Leave the secret out to keep the saved one. 422 for a host outside lianacloud.com. */
  saveLianaCredentials: (body: { host: string; client_id: string; client_secret?: string }) =>
    send<LianaConnection>('PUT', `${INTEGRATIONS}/liana-automation`, body),
  /** Wizard step 2: ping LianaAutomation; the result is in `status` and `last_error`. */
  testLianaConnection: () => send<LianaConnection>('POST', `${INTEGRATIONS}/liana-automation/test`),
  lianaChannels: () => getJson<LianaChannel[]>(`${INTEGRATIONS}/liana-automation/channels`),
  createLianaChannel: (name: string) =>
    send<LianaChannel>('POST', `${INTEGRATIONS}/liana-automation/channels`, { name }),
  /** Wizard steps 3 and 4: the channel and the "what to send" switches. */
  changeLianaConnection: (changes: {
    channel_id?: string;
    channel_name?: string;
    settings?: Partial<LianaSendSettings>;
  }) => send<LianaConnection>('PATCH', `${INTEGRATIONS}/liana-automation`, changes),
  /** Wizard step 5: a test event for a made-up @example.com contact. */
  sendLianaTestEvent: (email?: string) =>
    send<SyncEvent>('POST', `${INTEGRATIONS}/liana-automation/test-event`, email ? { email } : {}),
  syncLog: (status?: SyncEvent['status']) =>
    getJson<SyncEvent[]>(`${INTEGRATIONS}/liana-automation/events${status ? `?status=${status}` : ''}`),
  retrySyncEvent: (id: string) => send<SyncEvent>('POST', `${INTEGRATIONS}/events/${encodeURIComponent(id)}/retry`),
  disconnectLiana: () => send<void>('DELETE', `${INTEGRATIONS}/liana-automation`),
  mailerRules: () => getJson<MailerRules>(`${MAILER}/settings`),
  saveMailerRules: (restDays: number) => send<MailerRules>('PUT', `${MAILER}/settings`, { rest_days: restDays }),
  mailerLists: () => getJson<MailerList[]>(`${MAILER}/lists`),
  checkAudience: (surveyId: string, listId: number) =>
    send<AudienceCheck>('POST', `${MAILER}/surveys/${encodeURIComponent(surveyId)}/audience`, { list_id: listId }),
  makeSendList: (surveyId: string, listId: number) =>
    send<SendList>('POST', `${MAILER}/surveys/${encodeURIComponent(surveyId)}/send-lists`, { list_id: listId }),
  sendLists: (surveyId: string) => getJson<SendList[]>(`${MAILER}/surveys/${encodeURIComponent(surveyId)}/send-lists`),
  forgetSendList: (id: string) => send<void>('DELETE', `${MAILER}/send-lists/${encodeURIComponent(id)}`),
  /** One read-only LianaMailer call with the server's API settings: does the contact lookup work? */
  testMailerLookup: () => send<LookupCheck>('POST', `${MAILER}/test`),
  contactHistory: (lookup: { email: string } | { contact_id: string }) =>
    send<ContactHistory>('POST', `${MAILER}/contact-history`, lookup),
  /** Everything the Results overview shows for one survey. 400 for an unknown segment, 404 for an unknown survey. */
  overview: (surveyId: string, segment = 'all') =>
    getJson<SurveyOverview>(
      `/api/v1/results/${encodeURIComponent(surveyId)}/overview?segment=${encodeURIComponent(segment)}`,
    ),
  /** Themes in a survey's comments. 400 for an unknown segment, 404 for an unknown survey. */
  commentInsights: (surveyId: string, segment = 'all') =>
    getJson<CommentInsights>(
      `${resultsPath(surveyId)}/comment-insights?segment=${encodeURIComponent(segment)}`,
    ),
  /** One page of a survey's responses, newest first. Comments are masked by the server. */
  segmentBuilder: (surveyId: string) =>
    getJson<SegmentSuggestions>(`${resultsPath(surveyId)}/segment-builder`),
  audienceSegments: (surveyId: string) => getJson<AudienceSegment[]>(`${resultsPath(surveyId)}/audience-segments`),
  saveAudienceSegment: (surveyId: string, segment: NewAudienceSegment) =>
    send<AudienceSegment>('POST', `${resultsPath(surveyId)}/audience-segments`, segment),
  changeAudienceSegment: (
    surveyId: string,
    segmentId: string,
    changes: Partial<Pick<AudienceSegment, 'name' | 'description' | 'suggested_action'>>,
  ) => send<AudienceSegment>('PATCH', `${resultsPath(surveyId)}/audience-segments/${encodeURIComponent(segmentId)}`, changes),
  refreshAudienceSegment: (surveyId: string, segmentId: string) =>
    send<AudienceSegment>('POST', `${resultsPath(surveyId)}/audience-segments/${encodeURIComponent(segmentId)}/refresh`),
  deleteAudienceSegment: (surveyId: string, segmentId: string) =>
    send<void>('DELETE', `${resultsPath(surveyId)}/audience-segments/${encodeURIComponent(segmentId)}`),
  sendAudienceSegment: (segmentId: string) =>
    send<SegmentSendResult>('POST', `${INTEGRATIONS}/liana-automation/segments/${encodeURIComponent(segmentId)}/send`),
  responses: (surveyId: string, filters: ResponseFilters & { limit?: number; offset?: number }) =>
    getJson<ResponsesPage>(
      `${resultsPath(surveyId)}/responses?${responseQuery(filters, { limit: filters.limit ?? 50, offset: filters.offset ?? 0 })}`,
    ),
  /** Mark a reader's “Contact me” request new, contacted or done. 404 when the response has none. */
  setContactStatus: (surveyId: string, responseId: string, status: ContactStatus) =>
    send<{ status: ContactStatus }>(
      'PATCH',
      `${resultsPath(surveyId)}/responses/${encodeURIComponent(responseId)}/contact-status`,
      { status },
    ),
  /** Every answer of one response. */
  responseDetail: (surveyId: string, responseId: string) =>
    getJson<ResponseDetail>(`${resultsPath(surveyId)}/responses/${encodeURIComponent(responseId)}`),
  /** Close (live → closed) or unpublish (live/scheduled → draft) a survey. */
  changeSurveyStatus: (id: string, action: 'close' | 'unpublish') =>
    send<Survey>('POST', `/api/v1/surveys/${encodeURIComponent(id)}/${action}`),
  deleteSurvey: (id: string) => send<void>('DELETE', `/api/v1/surveys/${encodeURIComponent(id)}`),
  /** Draft → live, with a public link (#5). 409 with a reason in `detail` when it isn't ready. */
  publishSurvey: (id: string) => send<Survey>('POST', `/api/v1/surveys/${encodeURIComponent(id)}/publish`),
  /**
   * The LianaMailer newsletter snippet, tagged with a campaign and a segment (#40). Without a
   * campaign the API uses the survey name as a slug. 409 with a reason in `detail` for custom surveys.
   */
  snippet: (id: string, tags: { campaign?: string; segment?: string } = {}) => {
    const params = new URLSearchParams();
    if (tags.campaign) params.set('campaign', tags.campaign);
    if (tags.segment) params.set('segment', tags.segment);
    const query = params.toString();
    return send<Snippet>('POST', `/api/v1/surveys/${encodeURIComponent(id)}/snippet${query ? `?${query}` : ''}`);
  },
  /** Signed answer links for made-up readers. Local development only: 404 elsewhere. */
  testLinks: (id: string, count = 3) =>
    send<{ links: string[] }>('POST', `/api/v1/surveys/${encodeURIComponent(id)}/test-links`, { count }),

  questions: (surveyId: string) => getJson<Question[]>(questionsPath(surveyId)),
  addQuestion: (surveyId: string, question: QuestionInput) =>
    send<Question>('POST', questionsPath(surveyId), question),
  updateQuestion: (surveyId: string, questionId: string, changes: Partial<QuestionInput>) =>
    send<Question>('PATCH', questionsPath(surveyId, questionId), changes),
  deleteQuestion: (surveyId: string, questionId: string) =>
    send<void>('DELETE', questionsPath(surveyId, questionId)),
  duplicateQuestion: (surveyId: string, questionId: string) =>
    send<Question>('POST', `${questionsPath(surveyId, questionId)}/duplicate`),
  reorderQuestions: (surveyId: string, questionIds: string[]) =>
    send<Question[]>('PUT', `${questionsPath(surveyId)}/order`, { question_ids: questionIds }),

  /** Uploads (or replaces) the logo and returns the survey with its new logo_url. */
  uploadLogo: async (surveyId: string, file: File): Promise<Survey> => {
    const path = `/api/v1/surveys/${encodeURIComponent(surveyId)}/logo`;
    const res = await fetch(path, {
      method: 'PUT',
      headers: { Accept: 'application/json', 'Content-Type': file.type },
      body: file,
    });
    if (!res.ok) throw new ApiError(res.status, await responseBody(res), `${res.status} ${res.statusText} for ${path}`);
    return (await res.json()) as Survey;
  },
  deleteLogo: (surveyId: string) => send<void>('DELETE', `/api/v1/surveys/${encodeURIComponent(surveyId)}/logo`),

  templates: (type?: SurveyType) =>
    getJson<Template[]>(`/api/v1/templates${type ? `?${new URLSearchParams({ type })}` : ''}`),
  /** Creates a draft survey from a template and returns it. */
  useTemplate: (templateId: string) =>
    send<Survey>('POST', `/api/v1/templates/${encodeURIComponent(templateId)}/surveys`),
  /** Saves a survey's type, questions and thank-you message as the organisation's own template. */
  saveAsTemplate: (surveyId: string, details: TemplateDetails) =>
    send<Template>('POST', '/api/v1/templates', { survey_id: surveyId, ...details }),
  /** Renames one of the organisation's own templates. Built-in ones get 403. */
  updateTemplate: (templateId: string, details: Partial<TemplateDetails>) =>
    send<Template>('PATCH', `/api/v1/templates/${encodeURIComponent(templateId)}`, details),
  deleteTemplate: (templateId: string) =>
    send<void>('DELETE', `/api/v1/templates/${encodeURIComponent(templateId)}`),
  /** Survey performance by channel, latest activity first. `limit` and `offset` count surveys, not rows. */
  performance: (page: { limit?: number; offset?: number } = {}) => {
    const params = new URLSearchParams();
    if (page.limit !== undefined) params.set('limit', String(page.limit));
    if (page.offset) params.set('offset', String(page.offset));
    const query = params.toString();
    return getJson<PerformanceRow[]>(`/api/v1/results/performance${query ? `?${query}` : ''}`);
  },
};

function questionsPath(surveyId: string, questionId?: string) {
  const base = `/api/v1/surveys/${encodeURIComponent(surveyId)}/questions`;
  return questionId ? `${base}/${encodeURIComponent(questionId)}` : base;
}

async function send<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: body === undefined
      ? { Accept: 'application/json' }
      : { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new ApiError(res.status, await responseBody(res), `${res.status} ${res.statusText} for ${path}`);
  return (res.status === 204 ? undefined : await res.json()) as T;
}

/** Answer types (see docs/api/openapi.yaml, QuestionKind). */
export type QuestionKind =
  | 'single_choice'
  | 'multiple_choice'
  | 'dropdown'
  | 'text'
  | 'long_text'
  | 'rating'
  | 'nps'
  | 'reasons'
  | 'thumbs';

export type Question = {
  id: string;
  survey_id: string;
  position: number;
  kind: QuestionKind;
  prompt: string;
  options: string[];
  required: boolean;
};

export type QuestionInput = Pick<Question, 'kind' | 'prompt' | 'options' | 'required'>;

export type SurveyType = 'thumbs' | 'nps' | 'csat' | 'custom';

export type SurveyStatus = 'draft' | 'scheduled' | 'live' | 'closed';

export type Snippet = { campaign: string; segment: string; html: string };

export type Survey = {
  id: string;
  title: string;
  /** Template surveys: the title readers see on the survey link page (the name stays private). */
  reader_title?: string | null;
  description: string | null;
  /** Shown to readers after answering. */
  thank_you: string | null;
  type: SurveyType;
  status: SurveyStatus;
  /** The survey's public link, set when it is first published (#5). */
  public_url?: string | null;
  published_at?: string | null;
} & ReaderOptions & Branding & Partial<SurveySettings>;

/** Language of the fixed texts readers see: thank-you and closed pages, snippet buttons. */
export type SurveyLanguage = 'en' | 'fi' | 'sv';

/** Survey settings. null removes the close date or the limit. */
export type SurveySettings = {
  /** No answers tapped from this moment on (ISO date-time). */
  closes_at: string | null;
  /** No new readers once this many have answered. */
  response_limit: number | null;
  /** "Notify me of new responses by email". */
  notify_on_response: boolean;
  language: SurveyLanguage;
};

/** Branding: colours as "#RRGGBB", and where to load the logo (null when there is none). */
export type Branding = {
  accent_color: string;
  background_color: string;
  logo_url: string | null;
};

/** Reader options from "Edit and preview". All on by default. */
export type ReaderOptions = {
  /** Optional "Tell us more" field after any answer. */
  comment_field: boolean;
  /** Readers see the results after answering. */
  show_results: boolean;
  /** "Contact me about this by email" opt-in. */
  contact_opt_in: boolean;
};

export type SurveyListItem = Survey & {
  /** Answers per value of the main question, e.g. { '9': 12, '10': 30 }. */
  answer_counts?: Record<string, number>;
  opens_at: string | null;
  closes_at: string | null;
  /** Submitted responses so far. */
  answers: number;
  /** When the newest response arrived; null before the first. */
  last_answer_at: string | null;
  created_at: string;
  /** Last change to the survey's settings or texts. */
  updated_at: string;
  /** "Headline score", e.g. { score: 'NPS +42', note: 'scale −100 to +100' }; null before answers. */
  headline: { score: string; note: string } | null;
};

export type PerformanceRow = {
  survey_id: string;
  survey: string;
  channel: 'email' | 'link' | 'qr';
  views: number;
  responses: number;
  response_rate: number | null;
  main_result: string | null;
};

export type OverviewSegment = { value: string; label: string; answers: number };

/** The first nps, thumbs or rating question of a survey and how it scored. */
export type OverviewMain = {
  question_id: string;
  kind: 'nps' | 'thumbs' | 'rating';
  /** NPS, thumbs positive % or rating satisfied %; null before any answer. */
  score: number | null;
  /** Score now minus the score at the end of the previous month; null when there is none. */
  change: number | null;
  /** Answers per scale value. */
  counts: Record<string, number>;
};

export type OverviewQuestion = {
  id: string;
  kind: QuestionKind;
  prompt: string;
  required: boolean;
  answers: number;
  options: { label: string; count: number }[];
  /** Scale questions only, one decimal. */
  average: number | null;
};

export type SurveyOverview = {
  survey_id: string;
  title: string;
  type: SurveyType;
  status: SurveyStatus;
  closes_at: string | null;
  last_answer_at: string | null;
  /** Channels with views or answers. */
  channels: ('email' | 'link' | 'qr')[];
  /** The segment filter that was applied. */
  segment: string;
  /** Segments that can be chosen; empty when there are fewer than 2. */
  segments: OverviewSegment[];
  responses: number;
  views: number;
  /** Whole percent; null with a segment or without views. */
  response_rate: number | null;
  /** Percent of responses that answered every question; custom surveys only. */
  completed_all: number | null;
  main: OverviewMain | null;
  questions: OverviewQuestion[];
  reasons: { label: string; count: number; percent: number | null }[];
  trend: { month: string; score: number | null; answers: number }[];
  by_segment: { value: string; label: string; answers: number; score: number | null; counts: Record<string, number> }[];
};

export type InsightSentiment = { negative: number; neutral: number; positive: number };

export type InsightTheme = {
  key: string;
  /** Named by the LLM (or the mock), so it may be edited. */
  label: string;
  /** "Other": comments that fit no theme. */
  outlier: boolean;
  comments: number;
  percent: number | null;
  sentiment: InsightSentiment;
  /** Main score of these commenters; null with fewer than 5 scored answers. */
  score: number | null;
  /** `score` minus the score of all commenters. */
  score_vs_all: number | null;
  /** Each one found word-for-word in its comment. */
  quotes: { comment_id: string; text: string; summary: string }[];
  /** Quotes the LLM suggested that are not in the comment word-for-word. */
  hidden_quotes: number;
  /** A few of the theme's comments, redacted. */
  samples: string[];
};

export type CommentInsights = {
  survey_id: string;
  /** too_few: fewer than `min_comments` comments, no themes. */
  status: 'ready' | 'too_few';
  /** direct: one LLM batch; clustered: grouped first (from `direct_limit` comments). */
  mode: 'direct' | 'clustered' | null;
  kind: 'nps' | 'thumbs' | 'rating' | null;
  comments: number;
  /** Comments with an email or phone number hidden. */
  redacted: number;
  min_comments: number;
  direct_limit: number;
  /** Main score of everyone who commented. */
  score: number | null;
  themes: InsightTheme[];
  negative_themes: { key: string; label: string; count: number; percent: number | null }[];
  run: { grouper: string | null; writer: string; llm_calls: number };
};

/** A saved segment's conditions; every one given must match (AI segment builder). */
export type SegmentRule = {
  /** An answer group of the main question: detractors, passives, promoters, not-for-me, good, loved-it, low, neutral, high. */
  answer_group?: string;
  reason?: string;
  /** A Comment insights theme. */
  theme?: string;
  contact_requested?: true;
};

export type SegmentTone = 'contact' | 'negative' | 'neutral' | 'positive';

export type SuggestedSegment = {
  /** The tag it would get in LianaAutomation (made unique when saved). */
  key: string;
  /** Written by the AI (or the mock): name, description and suggested automation. */
  name: string;
  description: string;
  suggested_action: string;
  /** The rule in words, written by code. */
  label: string;
  tone: SegmentTone;
  rule: SegmentRule;
  /** Newsletter readers in it (anonymous answers never are). */
  members: number;
  percent: number | null;
  /** The saved segment with the same rule. */
  saved_id: string | null;
};

export type SegmentSuggestions = {
  survey_id: string;
  kind: 'nps' | 'thumbs' | 'rating' | null;
  responses: number;
  /** Responses from newsletter links: the readers a segment can hold. */
  reachable: number;
  /** Groups looked at, and why the others were left out. */
  considered: number;
  too_small: number;
  overlapping: number;
  over_limit: number;
  min_members: number;
  min_share: number;
  max_segments: number;
  themes_used: boolean;
  segments: SuggestedSegment[];
  run: { themes: string | null; writer: string };
};

export type AudienceSegment = {
  id: string;
  survey_id: string;
  /** The tag LianaAutomation filters on: event survey_segment, item segment_key. Never changes. */
  key: string;
  name: string;
  description: string;
  suggested_action: string;
  rule: SegmentRule;
  label: string;
  tone: SegmentTone;
  source: 'ai' | 'manual';
  created_at: string;
  members_updated_at: string | null;
  last_sent_at: string | null;
  /** Readers who meet the rule now, sent or not. */
  members: number;
  /** Sent earlier but no longer meeting the rule (their answer changed): still in the segment in LianaAutomation. */
  sent_earlier: number;
  sent: number;
  /** Not sent yet. */
  waiting: number;
  /** Failed or deliberately not sent: see the sync log. */
  not_sent: number;
};

export type NewAudienceSegment = {
  name: string;
  rule: SegmentRule;
  description?: string;
  suggested_action?: string;
  source?: 'ai' | 'manual';
};

export type SegmentSendResult = {
  segment_id: string;
  sent: number;
  skipped: number;
  failed: number;
  remaining: number;
};

const INTEGRATIONS = '/api/v1/integrations';
const MAILER = `${INTEGRATIONS}/lianamailer`;

/** The rest period: days a contact stays off new send lists after a survey (0 = off). */
export type MailerRules = { rest_days: number; set_up: boolean };

export type MailerList = { id: number; name: string; members: number | null };

/** Who on a LianaMailer list would get a survey, and why the others would not. */
export type AudienceCheck = {
  survey_id: string;
  list_id: number;
  list_name: string;
  rest_days: number;
  members: number;
  /** Got this survey already. */
  this_survey: number;
  /** Asked or answered another survey within the rest period. */
  recently: number;
  eligible: number;
  recent_surveys: { survey_id: string; title: string; contacts: number }[];
};

/** A list the survey tool made in LianaMailer for one survey. */
export type SendList = {
  id: string;
  survey_id: string;
  source_list_id: number;
  source_list_name: string;
  list_id: number | null;
  list_name: string;
  members: number;
  this_survey: number;
  recently: number;
  no_email: number;
  invited: number;
  /** Of the invited contacts, how many answered. */
  answered: number;
  rest_days: number;
  status: 'filling' | 'ready' | 'failed';
  last_error: string | null;
  created_at: string;
};

/** The LianaMailer card's "Test lookup": whether LianaMailer accepts the API settings. */
export type LookupCheck = { ok: boolean; message: string };

export type ContactHistory = {
  contact_id: string;
  /** Shortened address, e.g. an…@example.com. */
  contact: string;
  rest_days: number;
  rest_until: string | null;
  surveys: { survey_id: string; title: string; invited_at: string | null; answered_at: string | null }[];
};

export type LianaSendSettings = { answers: boolean; contact_requests: boolean; themes: boolean };

export type LianaConnection = {
  host: string;
  auth_type: 'oauth';
  client_id: string;
  /** The last 4 characters of the secret, shown as ••••a91f. */
  secret_hint: string;
  channel_id: string | null;
  channel_name: string | null;
  settings: LianaSendSettings;
  /** disconnected: saved but not tested yet. */
  status: 'disconnected' | 'connected' | 'error';
  last_error: string | null;
  updated_at: string;
};

export type IntegrationsStatus = {
  liana_automation: LianaConnection | null;
  /** Sync log events by status. */
  events: Partial<Record<SyncEvent['status'], number>>;
  /** The built-in demo host can be used (local development). */
  demo_available: boolean;
  /** The server has the LianaMailer API settings, to look up newsletter readers' email addresses. */
  lianamailer_set_up: boolean;
};

export type LianaChannel = { id: string; name: string };

export type SyncEvent = {
  id: string;
  verb: string;
  /** Shortened, e.g. "su…@example.com". */
  contact: string | null;
  test: boolean;
  /** skipped: deliberately not sent (anonymous answer, unknown contact); last_error says why. */
  status: 'pending' | 'sent' | 'retrying' | 'failed' | 'skipped';
  attempts: number;
  last_error: string | null;
  /** What was (or will be) sent to POST /import, and LianaAutomation's answer (status and body). */
  payload: Record<string, unknown>;
  liana_response: string | null;
  created_at: string;
  sent_at: string | null;
};

export type ResponseFilters = { segment?: string; q?: string; group?: string; status?: ContactStatus | '' };

/** Where the team is with a “Contact me” request. */
export type ContactStatus = 'new' | 'contacted' | 'done';

export type ResponseRow = {
  id: string;
  display_id: string;
  submitted_at: string;
  answer: number | null;
  reason: string | null;
  comment: string | null;
  masked: boolean;
  /** Null when the survey has no segments to show. */
  segment_label: string | null;
  /** The reader ticked “Contact me”. */
  contact_requested: boolean;
  /** Only for those readers: their email address (or LianaMailer contact ID until it is looked up). */
  contact: string | null;
  /** The status of their contact request; null for everyone else. */
  contact_status: ContactStatus | null;
};

export type ResponsesPage = { total: number; rows: ResponseRow[] };

export type ResponseDetail = {
  display_id: string;
  submitted_at: string;
  segment_label: string | null;
  contact_requested: boolean;
  contact: string | null;
  contact_status: ContactStatus | null;
  answers: {
    question_id: string;
    prompt: string;
    kind: string;
    value: number | string | string[] | null;
    masked: boolean;
  }[];
};

const resultsPath = (surveyId: string) => `/api/v1/results/${encodeURIComponent(surveyId)}`;

function responseQuery(filters: ResponseFilters, paging?: { limit: number; offset: number }): string {
  const params = new URLSearchParams();
  if (paging) {
    params.set('limit', String(paging.limit));
    params.set('offset', String(paging.offset));
  }
  if (filters.segment && filters.segment !== 'all') params.set('segment', filters.segment);
  if (filters.q) params.set('q', filters.q);
  if (filters.group) params.set('group', filters.group);
  if (filters.status) params.set('status', filters.status);
  return params.toString();
}

/** Where the CSV of all matching responses is served; it carries the same filters. */
export function responsesCsvUrl(surveyId: string, filters: ResponseFilters = {}): string {
  const query = responseQuery(filters);
  return `${resultsPath(surveyId)}/responses.csv${query ? `?${query}` : ''}`;
}

export type Template = {
  id: string;
  name: string;
  type: SurveyType;
  description: string;
  thank_you: string;
  /** Shown as a card on the Templates page. */
  featured: boolean;
  /** Saved by the organisation. Built-in templates (false) are read-only. */
  own: boolean;
  /** The first is the main question; thumbs, NPS and CSAT templates follow it with reason bubbles. */
  questions: Pick<Question, 'kind' | 'prompt' | 'options' | 'required'>[];
  /** Own templates: the branding colours of the survey they were saved from. */
  accent_color?: string | null;
  background_color?: string | null;
};

/** The name and description a user gives their own template. */
export type TemplateDetails = { name: string; description: string };

/** The `detail` text of an API error (e.g. a 409 "Add a question before publishing."), if any. */
export function errorDetail(error: unknown): string | null {
  if (!(error instanceof ApiError)) return null;
  const body = error.body as { detail?: unknown } | null;
  return typeof body?.detail === 'string' ? body.detail : null;
}
