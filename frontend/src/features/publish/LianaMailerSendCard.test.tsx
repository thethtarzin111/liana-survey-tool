import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { AudienceCheck, SendList } from '../../api/client';
import { ToastProvider } from '../../components/ui';
import { checkText, LianaMailerSendCard } from './LianaMailerSendCard';

const check: AudienceCheck = {
  survey_id: 's1', list_id: 501, list_name: 'Members (demo)', rest_days: 30, members: 40, this_survey: 10,
  recently: 5, eligible: 25, recent_surveys: [{ survey_id: 's2', title: 'Event feedback', contacts: 5 }],
};

function sendList(overrides: Partial<SendList> = {}): SendList {
  return {
    id: 'sl1', survey_id: 's1', source_list_id: 501, source_list_name: 'Members (demo)', list_id: 901,
    list_name: 'Survey tool: Member NPS – Members (demo) (29 Nov 2026)', members: 40, this_survey: 10, recently: 5,
    no_email: 0, invited: 25, answered: 3, rest_days: 30, status: 'ready', last_error: null,
    created_at: '2026-11-29T10:00:00Z', ...overrides,
  };
}

const fetchMock = vi.fn<typeof fetch>();
let listsStatus: number;
let sent: SendList[];
beforeEach(() => {
  listsStatus = 200;
  sent = [];
  fetchMock.mockReset().mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? 'GET';
    if (url.endsWith('/lianamailer/lists')) {
      if (listsStatus !== 200) {
        return Response.json({ detail: 'The LianaMailer API is not set up on the server.' }, { status: listsStatus });
      }
      return Response.json([{ id: 501, name: 'Members (demo)', members: 40 }, { id: 502, name: 'Volunteers', members: null }]);
    }
    if (url.endsWith('/audience')) return Response.json(check);
    if (url.endsWith('/send-lists') && method === 'POST') return Response.json(sendList(), { status: 201 });
    if (url.endsWith('/send-lists')) return Response.json(sent);
    if (method === 'DELETE') return new Response(null, { status: 204 });
    return new Response('{}', { status: 404 });
  });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const renderCard = () =>
  render(
    <MemoryRouter>
      <ToastProvider>
        <LianaMailerSendCard surveyId="s1" />
      </ToastProvider>
    </MemoryRouter>,
  );

const body = (path: string) => {
  const call = fetchMock.mock.calls.find(([url, init]) => String(url).endsWith(path) && init?.method === 'POST');
  return JSON.parse(String(call?.[1]?.body));
};

test('checks a list, then makes the send list without the left-out contacts', async () => {
  renderCard();
  expect(await screen.findByRole('option', { name: 'Members (demo) (40)' })).toBeInTheDocument();
  expect(screen.getByRole('option', { name: 'Volunteers' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Check who gets it' }));
  expect(await screen.findByText('10 got this survey already: left out.')).toBeInTheDocument();
  expect(
    screen.getByText('5 were surveyed in the last 30 days: left out. Most recently: Event feedback (5).'),
  ).toBeInTheDocument();
  expect(body('/surveys/s1/audience')).toEqual({ list_id: 501 });

  fireEvent.click(screen.getByRole('button', { name: 'Make send list in LianaMailer (25)' }));
  expect(
    await screen.findByText('Made “Survey tool: Member NPS – Members (demo) (29 Nov 2026)” in LianaMailer with 25 contacts.'),
  ).toBeInTheDocument();
  expect(body('/surveys/s1/send-lists')).toEqual({ list_id: 501 });
  expect(screen.getByText(/25 contacts asked · 3 answered · 15 left out \(10 had it, 5 surveyed recently\)/)).toBeInTheDocument();
});

test('a send list with answers was sent, so it cannot be forgotten', async () => {
  sent = [sendList()];
  renderCard();
  expect(await screen.findByText(/25 contacts asked · 3 answered/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Not sent? Forget it' })).toBeNull();
});

test('a send list being made cannot be forgotten yet', async () => {
  sent = [sendList({ answered: 0, invited: 25, status: 'filling' })];
  renderCard();
  expect(await screen.findByText('Being made')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Not sent? Forget it' })).toBeNull();
});

test('a send list that was not sent can be forgotten', async () => {
  sent = [sendList({ answered: 0 })];
  renderCard();
  fireEvent.click(await screen.findByRole('button', { name: 'Not sent? Forget it' }));
  fireEvent.click(screen.getByRole('button', { name: 'Forget send list' }));
  expect(await screen.findByText('Forgotten: its contacts can get this survey again.')).toBeInTheDocument();
  expect(fetchMock.mock.calls.some(([url, init]) => String(url) === '/api/v1/integrations/lianamailer/send-lists/sl1' && init?.method === 'DELETE')).toBe(true);
});

test('without the LianaMailer API it says why and links to Integrations', async () => {
  listsStatus = 409;
  renderCard();
  expect(await screen.findByText(/The LianaMailer API is not set up on the server\./)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open Integrations' })).toHaveAttribute('href', '/integrations');
  expect(screen.queryByRole('button', { name: 'Check who gets it' })).toBeNull();
});

test('the check in words when nobody can get it', () => {
  expect(checkText({ ...check, this_survey: 0, recently: 40, eligible: 0, recent_surveys: [] })).toEqual([
    '40 contacts on Members (demo).',
    '40 were surveyed in the last 30 days: left out.',
    'Nobody on this list can get the survey now.',
  ]);
});
