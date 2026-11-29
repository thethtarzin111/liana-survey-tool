import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { AudienceSegment, IntegrationsStatus, SegmentSuggestions, SuggestedSegment } from '../../api/client';
import { ToastProvider } from '../../components/ui';
import { SegmentBuilderTab, whyText } from './SegmentBuilderTab';

function suggestion(overrides: Partial<SuggestedSegment> = {}): SuggestedSegment {
  return {
    key: 'member-nps-unhappy-membership-fee',
    name: 'Unhappy: Membership fee',
    description: '8 newsletter readers (42% of those who can be reached).',
    suggested_action: 'Send a personal follow-up within a week.',
    label: 'Detractors who chose “Membership fee”',
    tone: 'negative',
    rule: { answer_group: 'detractors', reason: 'Membership fee' },
    members: 8,
    percent: 42,
    saved_id: null,
    ...overrides,
  };
}

function suggestions(overrides: Partial<SegmentSuggestions> = {}): SegmentSuggestions {
  return {
    survey_id: 's1', kind: 'nps', responses: 24, reachable: 19, considered: 6, too_small: 1, overlapping: 3,
    over_limit: 0, min_members: 5, min_share: 20, max_segments: 6, themes_used: true,
    segments: [
      suggestion(),
      suggestion({
        key: 'member-nps-fans-events', name: 'Fans: Events', tone: 'positive', label: 'Promoters who chose “Events”',
        rule: { answer_group: 'promoters', reason: 'Events' }, members: 6, percent: 32,
        suggested_action: 'Thank them.',
      }),
    ],
    run: { themes: 'Mock (no LLM connected)', writer: 'Mock (no LLM connected)' },
    ...overrides,
  };
}

function saved(overrides: Partial<AudienceSegment> = {}): AudienceSegment {
  return {
    id: 'seg1', survey_id: 's1', key: 'member-nps-unhappy-membership-fee', name: 'Unhappy: Membership fee',
    description: '', suggested_action: 'Send a personal follow-up within a week.',
    rule: { answer_group: 'detractors', reason: 'Membership fee' }, label: 'Detractors who chose “Membership fee”',
    tone: 'negative', source: 'ai', created_at: '2026-11-29T10:00:00Z', members_updated_at: '2026-11-29T10:00:00Z',
    last_sent_at: null, members: 8, sent_earlier: 0, sent: 0, waiting: 8, not_sent: 0, ...overrides,
  };
}

const connected: IntegrationsStatus = {
  liana_automation: {
    host: 'demo', auth_type: 'oauth', client_id: 'demo-client', secret_hint: 'cret', channel_id: 'demo-1',
    channel_name: 'Survey tool (test)', settings: { answers: true, contact_requests: true, themes: false },
    status: 'connected', last_error: null, updated_at: '2026-11-29T10:00:00Z',
  },
  events: {}, demo_available: true, lianamailer_set_up: true,
};

const fetchMock = vi.fn<typeof fetch>();
let builder: SegmentSuggestions;
let list: AudienceSegment[];
let status: IntegrationsStatus;
beforeEach(() => {
  builder = suggestions();
  list = [];
  status = connected;
  fetchMock.mockReset().mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? 'GET';
    if (url.endsWith('/segment-builder')) return Response.json(builder);
    if (url === '/api/v1/integrations') return Response.json(status);
    if (url.endsWith('/audience-segments') && method === 'POST') {
      const made = saved({ name: JSON.parse(String(init?.body)).name });
      list = [...list, made];
      return Response.json(made, { status: 201 });
    }
    if (url.endsWith('/audience-segments')) return Response.json(list);
    if (url.endsWith('/refresh')) return Response.json(list[0]);
    if (url.endsWith('/send')) {
      list = [saved({ sent: 7, waiting: 0, not_sent: 1, last_sent_at: '2026-11-29T11:00:00Z' })];
      return Response.json({ segment_id: 'seg1', sent: 7, skipped: 1, failed: 0, remaining: 0 });
    }
    if (method === 'DELETE') return new Response(null, { status: 204 });
    return new Response('{}', { status: 404 });
  });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const renderTab = (onReadAll = () => {}) =>
  render(
    <MemoryRouter>
      <ToastProvider>
        <SegmentBuilderTab surveyId="s1" onReadAll={onReadAll} />
      </ToastProvider>
    </MemoryRouter>,
  );

const calls = () => fetchMock.mock.calls.map(([url, init]) => `${init?.method ?? 'GET'} ${String(url)}`);

test('says how many segments the answers support and why', async () => {
  renderTab();
  expect(await screen.findByRole('heading', { name: 'Unhappy: Membership fee' })).toBeInTheDocument();
  expect(calls()).toContain('GET /api/v1/results/s1/segment-builder');
  expect(
    screen.getByText(
      'We looked at 6 possible groups: 1 had fewer than 5 readers or under 20% of their answer group, 3 were nearly the same readers as a better one. So 2 segments are worth a follow-up of their own.',
    ),
  ).toBeInTheDocument();
  expect(screen.getByText(/19 newsletter readers can be in a segment\. 5 answers from the public link/)).toBeInTheDocument();
  expect(screen.getByText('Detractors who chose “Membership fee”')).toBeInTheDocument();
  expect(screen.getByText('· 42% of the 19 newsletter readers', { exact: false })).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Fans: Events' })).toBeInTheDocument();
});

test('saving a suggestion sends its rule and lists it with its tag', async () => {
  renderTab();
  const card = (await screen.findByRole('heading', { name: 'Unhappy: Membership fee' })).closest('.segment-card') as HTMLElement;
  fireEvent.click(within(card).getByRole('button', { name: 'Save segment' }));
  expect(await screen.findByText('Saved “Unhappy: Membership fee”.')).toBeInTheDocument();
  const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST');
  expect(String(post?.[0])).toBe('/api/v1/results/s1/audience-segments');
  expect(JSON.parse(String(post?.[1]?.body))).toEqual({
    name: 'Unhappy: Membership fee',
    rule: { answer_group: 'detractors', reason: 'Membership fee' },
    description: '8 newsletter readers (42% of those who can be reached).',
    suggested_action: 'Send a personal follow-up within a week.',
    source: 'ai',
  });
  expect(within(card).getByText('Saved')).toBeInTheDocument();
  expect(screen.getByText('member-nps-unhappy-membership-fee')).toBeInTheDocument();
});

test('sending updates the readers first, then reports what happened', async () => {
  list = [saved()];
  builder = suggestions({ segments: [suggestion({ saved_id: 'seg1' })] });
  renderTab();
  fireEvent.click(await screen.findByRole('button', { name: 'Send to LianaAutomation' }));
  expect(await screen.findByText('Sent 7 readers to LianaAutomation. 1 not sent: see the sync log.')).toBeInTheDocument();
  const sendCalls = calls().filter((c) => c.startsWith('POST'));
  expect(sendCalls).toEqual([
    'POST /api/v1/results/s1/audience-segments/seg1/refresh',
    'POST /api/v1/integrations/liana-automation/segments/seg1/send',
  ]);
  const stats = within(screen.getByRole('list', { name: 'Readers' }));
  expect(stats.getByText('7').parentElement).toHaveTextContent('7 sent');
  expect(stats.getByText(/not sent/)).toBeInTheDocument();
});

test('sending needs a LianaAutomation connection', async () => {
  list = [saved()];
  status = { ...connected, liana_automation: null };
  renderTab();
  const send = await screen.findByRole('button', { name: 'Send to LianaAutomation' });
  await waitFor(() => expect(send).toBeDisabled());
  expect(screen.getByText(/connect LianaAutomation and choose a channel/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open Integrations' })).toHaveAttribute('href', '/integrations');
});

test('deleting asks first', async () => {
  list = [saved()];
  renderTab();
  fireEvent.click(await screen.findByRole('button', { name: 'Delete' }));
  fireEvent.click(screen.getByRole('button', { name: 'Delete segment' }));
  expect(await screen.findByText('Deleted “Unhappy: Membership fee”.')).toBeInTheDocument();
  expect(calls()).toContain('DELETE /api/v1/results/s1/audience-segments/seg1');
  expect(screen.getByText(/Nothing saved yet/)).toBeInTheDocument();
});

test('without newsletter answers there is nothing to segment', async () => {
  builder = suggestions({ reachable: 0, responses: 4, segments: [], considered: 0, too_small: 0, overlapping: 0 });
  const onReadAll = vi.fn();
  renderTab(onReadAll);
  expect(await screen.findByText('No newsletter answers yet')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Read the answers' }));
  expect(onReadAll).toHaveBeenCalled();
});

test('the reason text without anything left out', () => {
  expect(whyText(suggestions({ considered: 1, too_small: 0, overlapping: 0, segments: [suggestion()] }))).toBe(
    'We looked at 1 possible group. 1 segment is worth a follow-up of its own.',
  );
});

test('readers sent earlier who no longer meet the rule are counted apart', async () => {
  list = [saved({ members: 7, sent_earlier: 1, sent: 1, waiting: 7 })];
  renderTab();
  const stats = within(await screen.findByRole('list', { name: 'Readers' }));
  expect(stats.getByText('meet the rule now', { exact: false })).toHaveTextContent('7 meet the rule now');
  expect(stats.getByText(/sent earlier, no longer meet it/)).toHaveTextContent(
    '1 sent earlier, no longer meet it (still in LianaAutomation)',
  );
});

test('a segment where everyone still matches does not mention readers sent earlier', async () => {
  list = [saved()];
  renderTab();
  await screen.findByRole('list', { name: 'Readers' });
  expect(screen.queryByText(/sent earlier/)).toBeNull();
});
