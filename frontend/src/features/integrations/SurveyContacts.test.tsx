import { fireEvent, render, screen, within } from '@testing-library/react';
import type { ContactHistory } from '../../api/client';
import { ContactLookup, RestPeriod } from './SurveyContacts';

const history: ContactHistory = {
  contact_id: '10035', contact: 'co…@example.com', rest_days: 30, rest_until: '2026-12-29T10:00:00Z',
  surveys: [
    { survey_id: 's2', title: 'Event feedback', invited_at: '2026-11-29T10:00:00Z', answered_at: null },
    { survey_id: 's1', title: 'Member NPS', invited_at: null, answered_at: '2026-10-01T10:00:00Z' },
  ],
};

const fetchMock = vi.fn<typeof fetch>();
beforeEach(() => {
  fetchMock.mockReset().mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith('/lianamailer/settings') && init?.method === 'PUT') {
      return Response.json({ rest_days: JSON.parse(String(init.body)).rest_days, set_up: true });
    }
    if (url.endsWith('/lianamailer/settings')) return Response.json({ rest_days: 30, set_up: true });
    if (url.endsWith('/contact-history')) {
      const lookup = JSON.parse(String(init?.body));
      if (lookup.email === 'nobody@example.com') {
        return Response.json({ detail: 'LianaMailer has no contact with this address.' }, { status: 404 });
      }
      return Response.json(history);
    }
    return new Response('{}', { status: 404 });
  });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const lastBody = () => JSON.parse(String(fetchMock.mock.calls.at(-1)?.[1]?.body));

test('the rest period is saved as whole days', async () => {
  render(<RestPeriod />);
  const field = await screen.findByLabelText('Rest period between surveys (days)');
  expect(field).toHaveValue(30);
  fireEvent.change(field, { target: { value: '14' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByText('Saved.')).toBeInTheDocument();
  expect(lastBody()).toEqual({ rest_days: 14 });
  fireEvent.change(field, { target: { value: '400' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByText('Choose a rest period from 0 to 365 days.')).toBeInTheDocument();
});

test('a contact is found by email or id and their surveys are listed', async () => {
  render(<ContactLookup />);
  const field = screen.getByLabelText('Find a contact’s surveys');
  fireEvent.change(field, { target: { value: 'contact.10035@example.com' } });
  fireEvent.click(screen.getByRole('button', { name: 'Find' }));
  expect(await screen.findByText(/Left out of new send lists until 29 Dec 2026/)).toBeInTheDocument();
  expect(lastBody()).toEqual({ email: 'contact.10035@example.com' });
  const surveys = within(screen.getByRole('list', { name: 'Surveys' }));
  expect(surveys.getByText('asked 29 Nov 2026 · not answered')).toBeInTheDocument();
  expect(surveys.getByText('answered 1 Oct 2026')).toBeInTheDocument();

  fireEvent.change(field, { target: { value: '10035' } });
  fireEvent.click(screen.getByRole('button', { name: 'Find' }));
  await screen.findByRole('list', { name: 'Surveys' });
  expect(lastBody()).toEqual({ contact_id: '10035' });
});

test('an unknown address says so', async () => {
  render(<ContactLookup />);
  fireEvent.change(screen.getByLabelText('Find a contact’s surveys'), { target: { value: 'nobody@example.com' } });
  fireEvent.click(screen.getByRole('button', { name: 'Find' }));
  expect(await screen.findByText('LianaMailer has no contact with this address.')).toBeInTheDocument();
});
