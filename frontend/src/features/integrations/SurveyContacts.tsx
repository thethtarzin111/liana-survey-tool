import { useEffect, useState, type FormEvent } from 'react';
import { api, type ContactHistory } from '../../api/client';
import { Button, TextField } from '../../components/ui';
import { errorText } from './liana';

/** "29 Nov 2026" */
function day(iso: string): string {
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

/** The rest period: how long a contact stays off new send lists after a survey. */
export function RestPeriod() {
  const [saved, setSaved] = useState<number | null>(null);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    let active = true;
    api.mailerRules().then(
      (rules) => {
        if (!active) return;
        setSaved(rules.rest_days);
        setDraft(String(rules.rest_days));
      },
      () => undefined,
    );
    return () => {
      active = false;
    };
  }, []);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    const days = Number(draft);
    if (!Number.isInteger(days) || days < 0 || days > 365) {
      setMessage({ ok: false, text: 'Choose a rest period from 0 to 365 days.' });
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const rules = await api.saveMailerRules(days);
      setSaved(rules.rest_days);
      setMessage({ ok: true, text: 'Saved.' });
    } catch (error) {
      setMessage({ ok: false, text: errorText(error) });
    } finally {
      setBusy(false);
    }
  };

  if (saved === null) return null;
  return (
    <form className="contacts-form" onSubmit={(e) => void save(e)}>
      <TextField
        label="Rest period between surveys (days)"
        hint="A contact who was asked, or who answered, any survey in this time is left out of new send lists. 0 turns it off; nobody gets the same survey twice either way."
        type="number"
        inputMode="numeric"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
      />
      <Button type="submit" size="sm" loading={busy} disabled={draft === String(saved)}>
        Save
      </Button>
      {message ? (
        <p className={message.ok ? 'integrations-hint' : 'wizard-error'} role={message.ok ? 'status' : 'alert'}>
          {message.text}
        </p>
      ) : null}
    </form>
  );
}

/** Which surveys one contact got, found by email address (not stored) or contact id. */
export function ContactLookup() {
  const [query, setQuery] = useState('');
  const [found, setFound] = useState<ContactHistory | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const look = async (e: FormEvent) => {
    e.preventDefault();
    const value = query.trim();
    if (!value) return;
    setBusy(true);
    setError(null);
    setFound(null);
    try {
      setFound(await api.contactHistory(/^\d+$/.test(value) ? { contact_id: value } : { email: value }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="contacts-lookup">
      <form className="contacts-form" onSubmit={(e) => void look(e)}>
        <TextField
          label="Find a contact’s surveys"
          hint="Their email address or LianaMailer contact id. The address is only used to find the contact; it is not saved."
          value={query}
          autoComplete="off"
          onChange={(e) => setQuery(e.target.value)}
        />
        <Button type="submit" size="sm" loading={busy}>
          Find
        </Button>
      </form>
      {error ? (
        <p className="wizard-error" role="alert">
          {error}
        </p>
      ) : null}
      {found ? (
        <div className="contacts-result" aria-live="polite">
          <p className="integrations-hint">
            <strong>{found.contact}</strong> (contact {found.contact_id}):{' '}
            {found.surveys.length === 0
              ? 'no surveys yet.'
              : `${found.surveys.length} ${found.surveys.length === 1 ? 'survey' : 'surveys'}.`}{' '}
            {found.rest_until
              ? `Left out of new send lists until ${day(found.rest_until)} (rest period ${found.rest_days} days).`
              : 'Can get a new survey now.'}
          </p>
          {found.surveys.length > 0 ? (
            <ul className="contacts-surveys" aria-label="Surveys">
              {found.surveys.map((s) => (
                <li key={s.survey_id}>
                  <strong>{s.title}</strong>
                  <span>
                    {[
                      s.invited_at ? `asked ${day(s.invited_at)}` : null,
                      s.answered_at ? `answered ${day(s.answered_at)}` : 'not answered',
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </span>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
