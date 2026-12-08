import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { IntegrationsStatus, LianaConnection, SyncEvent } from '../../api/client';
import { IntegrationsPage } from './IntegrationsPage';

const connection = (overrides: Partial<LianaConnection> = {}): LianaConnection => ({
  host: 'demo', auth_type: 'oauth', client_id: 'demo-client', secret_hint: 'cret', channel_id: null,
  channel_name: null, settings: { answers: true, contact_requests: true, themes: false }, status: 'disconnected',
  last_error: null, updated_at: '2026-11-23T10:00:00Z', ...overrides,
});
const event = (overrides: Partial<SyncEvent> = {}): SyncEvent => ({
  id: 'e1', verb: 'survey_answered', contact: 'su…@example.com', test: true, status: 'sent', attempts: 1,
  last_error: null, payload: { identity: { email: 'survey-test-1@example.com' } }, liana_response: 'HTTP 200 {}',
  created_at: '2026-11-23T10:00:00Z', sent_at: '2026-11-23T10:00:01Z', ...overrides,
});

let status: IntegrationsStatus;
let log: SyncEvent[];
const calls: { method: string; path: string; body: unknown }[] = [];
const fetchMock = vi.fn<typeof fetch>();
let lookup: { ok: boolean; message: string };

beforeEach(() => {
  status = { liana_automation: null, events: {}, demo_available: true, lianamailer_set_up: true };
  log = [];
  lookup = { ok: true, message: 'LianaMailer accepts the API settings (3 lists in the account).' };
  calls.length = 0;
  fetchMock.mockReset().mockImplementation(async (input, init) => {
    const url = new URL(String(input), 'http://localhost');
    const method = init?.method ?? 'GET';
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path: url.pathname + url.search, body });
    const p = url.pathname;
    if (p === '/api/v1/integrations') return Response.json(status);
    if (p.endsWith('/lianamailer/test')) return Response.json(lookup);
    if (p.endsWith('/liana-automation') && method === 'PUT') {
      status.liana_automation = connection({ client_id: body.client_id });
      return Response.json(status.liana_automation);
    }
    if (p.endsWith('/liana-automation/test')) {
      status.liana_automation = connection({ ...status.liana_automation, status: 'connected' });
      return Response.json(status.liana_automation);
    }
    if (p.endsWith('/channels') && method === 'GET') return Response.json([{ id: '1', name: 'Website' }]);
    if (p.endsWith('/channels')) return Response.json({ id: '2', name: body.name }, { status: 201 });
    if (p.endsWith('/liana-automation') && method === 'PATCH') {
      status.liana_automation = connection({
        ...status.liana_automation,
        ...(body.channel_id ? { channel_id: body.channel_id, channel_name: body.channel_name } : {}),
        ...(body.settings ? { settings: { ...status.liana_automation!.settings, ...body.settings } } : {}),
      });
      return Response.json(status.liana_automation);
    }
    if (p.endsWith('/test-event')) {
      const sent = event({ id: `e${log.length + 1}` });
      log = [sent, ...log];
      return Response.json(sent, { status: 201 });
    }
    if (p.endsWith('/events')) return Response.json(url.searchParams.get('status') ? log.filter((e) => e.status === 'failed') : log);
    if (p.endsWith('/retry')) {
      const done = event({ id: 'e9', attempts: 2 });
      log = log.map((e) => (e.id === 'e9' ? done : e));
      return Response.json(done);
    }
    if (method === 'DELETE') {
      status.liana_automation = null;
      return new Response(null, { status: 204 });
    }
    return new Response(null, { status: 404 });
  });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const renderPage = () =>
  render(
    <MemoryRouter>
      <IntegrationsPage />
    </MemoryRouter>,
  );
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }));

test('the wizard connects LianaAutomation step by step', async () => {
  renderPage();
  fireEvent.click(await screen.findByRole('button', { name: 'Connect LianaAutomation' }));

  // 1. Credentials, with the demo host offered locally.
  expect(screen.getByLabelText('Host')).toHaveValue('demo');
  fireEvent.change(screen.getByLabelText(/^Client ID/), { target: { value: 'demo-client' } });
  fireEvent.change(screen.getByLabelText(/Client secret/), { target: { value: 'demo-secret' } });
  click('Save and continue');
  expect(await screen.findByRole('heading', { name: 'Step 2 of 5: Test connection' })).toBeInTheDocument();
  expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({
    host: 'demo', client_id: 'demo-client', client_secret: 'demo-secret',
  });

  // 2. Test: Next only after a passing test.
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
  click('Test connection');
  expect(await screen.findByText('✓ Connected to LianaAutomation.')).toBeInTheDocument();
  click('Next');

  // 3. Channel: create one and use it.
  expect(await screen.findByLabelText(/Website/)).toBeInTheDocument();
  click('Create channel');
  fireEvent.click(await screen.findByLabelText(/Survey tool \(test\)/));
  click('Use this channel');
  expect(await screen.findByRole('heading', { name: 'Step 4 of 5: What to send' })).toBeInTheDocument();
  expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({ channel_id: '2', channel_name: 'Survey tool (test)' });

  // 4. What to send.
  fireEvent.click(screen.getByRole('switch', { name: 'Comment themes' }));
  click('Save and continue');
  expect(await screen.findByRole('heading', { name: 'Step 5 of 5: Test event' })).toBeInTheDocument();
  expect(calls.filter((c) => c.method === 'PATCH')[1].body).toEqual({
    settings: { answers: true, contact_requests: true, themes: true },
  });

  // 5. Test event, then the card shows the connection.
  click('Send test event');
  expect(await screen.findByText(/✓ Sent\. In LianaAutomation, open Contacts/)).toBeInTheDocument();
  click('Finish');
  expect(await screen.findByText('Connected')).toBeInTheDocument();
  expect(screen.getByText('••••cret')).toBeInTheDocument();
  expect(screen.getByText('Survey tool (test) (ID 2)')).toBeInTheDocument();
});

test('a failed event can be retried from the sync log', async () => {
  status = { liana_automation: connection({ status: 'connected', channel_id: '1', channel_name: 'Website' }), events: { failed: 1 }, demo_available: true, lianamailer_set_up: true };
  log = [event({ id: 'e9', status: 'failed', last_error: 'Liana answered 503. Try again later.' })];
  renderPage();
  const table = await screen.findByRole('table', { name: 'Events sent to LianaAutomation' });
  expect(within(table).getByText('Failed')).toBeInTheDocument();
  expect(within(table).getByText('Liana answered 503. Try again later.')).toBeInTheDocument();
  fireEvent.click(within(table).getByRole('button', { name: 'Retry' }));
  expect(await within(table).findByText('Sent')).toBeInTheDocument();
  expect(calls.some((c) => c.method === 'POST' && c.path === '/api/v1/integrations/events/e9/retry')).toBe(true);
});

test('an error is shown on the card, and disconnecting asks first', async () => {
  status = {
    liana_automation: connection({ status: 'error', last_error: 'Not found (404): check the host.' }),
    events: {},
    demo_available: false,
    lianamailer_set_up: true,
  };
  renderPage();
  expect(await screen.findByText('Error')).toBeInTheDocument();
  expect(screen.getByText('Not found (404): check the host.')).toBeInTheDocument();
  click('Disconnect');
  const dialog = screen.getByRole('alertdialog', { name: 'Disconnect LianaAutomation?' });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Disconnect' }));
  expect(await screen.findByRole('button', { name: 'Connect LianaAutomation' })).toBeInTheDocument();
});

test('every way to share a survey is listed with its status (#73)', async () => {
  renderPage();
  for (const [title, badge] of [
    ['LianaMailer', 'Lookup not tested'],
    ['Share link and QR code', 'Ready'],
    ['Website embed', 'Planned'],
    ['Export and webhooks', 'Webhooks later'],
  ]) {
    const card = (await screen.findByRole('heading', { name: title })).closest('.integrations-card') as HTMLElement;
    expect(within(card).getByText(badge)).toBeInTheDocument();
  }
});

test('without demo mode only Liana hosts are offered', async () => {
  status = { ...status, demo_available: false };
  renderPage();
  fireEvent.click(await screen.findByRole('button', { name: 'Connect LianaAutomation' }));
  const host = screen.getByLabelText('Host');
  expect(host).toHaveValue('rest.automation.lianacloud.com');
  expect(within(host).queryByText(/Demo/)).toBeNull();
});

test('answers that were not sent on purpose say why and have no Retry', async () => {
  status = {
    liana_automation: connection({ status: 'connected', channel_id: '1', channel_name: 'Website' }),
    events: { sent: 1, skipped: 1 },
    demo_available: true,
    lianamailer_set_up: true,
  };
  log = [event({ id: 'e5', verb: 'survey_answered', test: false, status: 'skipped', last_error: 'Not sent: anonymous answer.' })];
  renderPage();
  const table = await screen.findByRole('table', { name: 'Events sent to LianaAutomation' });
  expect(within(table).getByText('Not sent')).toBeInTheDocument();
  expect(within(table).getByText('Not sent: anonymous answer.')).toBeInTheDocument();
  expect(within(table).queryByRole('button', { name: 'Retry' })).toBeNull();
  expect(screen.getByText(/1 sent/)).toHaveTextContent('1 sent, 0 failed, 1 not sent');
});

test('each sync log row has Details with the payload and Liana’s answer', async () => {
  status = {
    liana_automation: connection({ status: 'connected', channel_id: '1', channel_name: 'Website' }),
    events: { sent: 1 },
    demo_available: true,
    lianamailer_set_up: true,
  };
  log = [event({ id: 'e7', payload: { identity: { email: 'contact.4084399@example.com' } }, liana_response: 'HTTP 200 {"succeed": true}' })];
  renderPage();
  const table = await screen.findByRole('table', { name: 'Events sent to LianaAutomation' });
  fireEvent.click(within(table).getByText('Details'));
  expect(within(table).getByText(/contact\.4084399@example\.com/)).toBeInTheDocument();
  expect(within(table).getByText('HTTP 200 {"succeed": true}')).toBeInTheDocument();
  // The old "comes with the next step" note is gone.
  expect(screen.queryByText(/comes with the next step/)).toBeNull();
});

test('the LianaMailer card says whether the contact lookup is set up', async () => {
  status = { liana_automation: null, events: {}, demo_available: true, lianamailer_set_up: false };
  const { unmount } = renderPage();
  expect(await screen.findByText(/Contact lookup: not set up/)).toBeInTheDocument();
  unmount();
  status = { ...status, lianamailer_set_up: true };
  renderPage();
  expect(await screen.findByText(/Contact lookup: the server has the LianaMailer API settings/)).toBeInTheDocument();
});

test('Test lookup on the LianaMailer card shows whether LianaMailer accepts the settings', async () => {
  renderPage();
  expect(await screen.findByText('Lookup not tested')).toBeInTheDocument();
  click('Test lookup');
  expect(await screen.findByText('Lookup works')).toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('✓ LianaMailer accepts the API settings (3 lists in the account).');
  expect(calls.some((c) => c.method === 'POST' && c.path === '/api/v1/integrations/lianamailer/test')).toBe(true);

  lookup = { ok: false, message: 'LianaMailer does not accept the API account: "Invalid customer" (HTTP 200).' };
  click('Test lookup');
  expect(await screen.findByText('Lookup failing')).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent('"Invalid customer" (HTTP 200)');
});

test('without the API settings there is no Test lookup', async () => {
  status = { ...status, lianamailer_set_up: false };
  renderPage();
  expect(await screen.findByText('Lookup not set up')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Test lookup' })).toBeNull();
});
