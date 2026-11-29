import { useEffect, useState } from 'react';
import { api, ApiError, type AudienceCheck, type MailerList, type SendList } from '../../api/client';
import { Badge, Button, ButtonLink, Card, CardHeader, ConfirmDialog, Select, useToast } from '../../components/ui';

/** The API's message for a failed call, or a general one. */
function problem(error: unknown): string {
  if (error instanceof ApiError) {
    const detail = (error.body as { detail?: unknown } | null)?.detail;
    if (typeof detail === 'string') return detail;
  }
  return 'Something went wrong. Try again.';
}

function count(n: number, one: string, many: string) {
  return `${n} ${n === 1 ? one : many}`;
}

/** "29 Nov 2026" */
function day(iso: string): string {
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

/** Why some contacts of the list are left out, in plain sentences. */
export function checkText(check: AudienceCheck): string[] {
  const lines = [`${count(check.members, 'contact', 'contacts')} on ${check.list_name}.`];
  if (check.this_survey) lines.push(`${check.this_survey} got this survey already: left out.`);
  if (check.recently) {
    const latest = check.recent_surveys
      .slice(0, 2)
      .map((s) => `${s.title} (${s.contacts})`)
      .join(', ');
    lines.push(
      `${count(check.recently, 'was', 'were')} surveyed in the last ${check.rest_days} days: left out` +
        (latest ? `. Most recently: ${latest}.` : '.'),
    );
  }
  lines.push(
    check.eligible
      ? `${count(check.eligible, 'contact gets', 'contacts get')} the survey.`
      : 'Nobody on this list can get the survey now.',
  );
  return lines;
}

/**
 * A live survey's "Send through LianaMailer": make a LianaMailer list without the contacts who got this survey
 * already or were surveyed within the rest period, then send the newsletter with the snippet to it.
 */
export function LianaMailerSendCard({ surveyId }: { surveyId: string }) {
  const toast = useToast();
  const [lists, setLists] = useState<MailerList[] | null>(null);
  const [unavailable, setUnavailable] = useState<string | null>(null);
  const [sent, setSent] = useState<SendList[]>([]);
  const [listId, setListId] = useState('');
  const [check, setCheck] = useState<AudienceCheck | null>(null);
  const [busy, setBusy] = useState<'check' | 'make' | 'forget' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [forgetting, setForgetting] = useState<SendList | null>(null);

  useEffect(() => {
    let active = true;
    api.mailerLists().then(
      (answer) => {
        if (!active) return;
        const found = Array.isArray(answer) ? answer : [];
        setLists(found);
        setListId(found[0] ? String(found[0].id) : '');
      },
      (e: unknown) => {
        if (active) setUnavailable(problem(e));
      },
    );
    api.sendLists(surveyId).then(
      (found) => { if (active && Array.isArray(found)) setSent(found); },
      () => undefined,
    );
    return () => {
      active = false;
    };
  }, [surveyId]);

  const run = async (what: 'check' | 'make', action: () => Promise<void>) => {
    setBusy(what);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(problem(e));
    } finally {
      setBusy(null);
    }
  };

  const doCheck = () =>
    run('check', async () => {
      setCheck(await api.checkAudience(surveyId, Number(listId)));
    });

  const make = () =>
    run('make', async () => {
      const made = await api.makeSendList(surveyId, Number(listId));
      setSent((all) => [made, ...all]);
      setCheck(null);
      toast(`Made “${made.list_name}” in LianaMailer with ${count(made.invited, 'contact', 'contacts')}.`);
    });

  const forget = async () => {
    if (!forgetting) return;
    setBusy('forget');
    try {
      await api.forgetSendList(forgetting.id);
      setSent((all) => all.filter((s) => s.id !== forgetting.id));
      setCheck(null);
      toast('Forgotten: its contacts can get this survey again.');
    } catch (e) {
      setError(problem(e));
    } finally {
      setBusy(null);
      setForgetting(null);
    }
  };

  return (
    <Card padded className="live-card mailer-send">
      <CardHeader title="Send through LianaMailer" />
      <p className="mailer-send-hint">
        Make a LianaMailer list for this survey from one of your lists. Contacts who got this survey already, or
        another survey recently, are left out, so nobody gets surveys too often. Then send the newsletter with the
        snippet above to the new list.
      </p>
      {unavailable ? (
        <p className="mailer-send-note" role="note">
          {unavailable}{' '}
          <ButtonLink to="/integrations" size="sm">Open Integrations</ButtonLink>
        </p>
      ) : lists === null ? (
        <p role="status">Loading LianaMailer lists…</p>
      ) : lists.length === 0 ? (
        <p className="mailer-send-note">There are no lists in LianaMailer yet.</p>
      ) : (
        <>
          <div className="mailer-send-row">
            <Select
              label="LianaMailer list"
              value={listId}
              onChange={(e) => {
                setListId(e.target.value);
                setCheck(null);
              }}
              options={lists.map((l) => ({
                value: String(l.id),
                label: l.members !== null ? `${l.name} (${l.members})` : l.name,
              }))}
            />
            <Button loading={busy === 'check'} disabled={!listId || busy !== null} onClick={() => void doCheck()}>
              Check who gets it
            </Button>
          </div>
          {check ? (
            <div className="mailer-send-check" aria-live="polite">
              <ul>
                {checkText(check).map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
              {check.eligible > 0 ? (
                <Button variant="primary" loading={busy === 'make'} disabled={busy !== null} onClick={() => void make()}>
                  Make send list in LianaMailer ({check.eligible})
                </Button>
              ) : null}
            </div>
          ) : null}
        </>
      )}
      {error ? (
        <p className="mailer-send-error" role="alert">
          {error}
        </p>
      ) : null}

      {sent.length > 0 ? (
        <>
          <h3 className="mailer-send-title">Send lists for this survey</h3>
          <ul className="mailer-send-lists">
            {sent.map((s) => (
              <li key={s.id}>
                <div className="mailer-send-list-head">
                  <strong>{s.list_name}</strong>
                  {s.status === 'failed' ? <Badge tone="negative">Not finished</Badge> : null}
                  {s.status === 'filling' ? <Badge>Being made</Badge> : null}
                </div>
                <span className="mailer-send-meta">
                  {day(s.created_at)} · {count(s.invited, 'contact', 'contacts')} asked · {s.answered} answered
                  {s.this_survey + s.recently > 0
                    ? ` · ${s.this_survey + s.recently} left out (${s.this_survey} had it, ${s.recently} surveyed recently)`
                    : ''}
                  {s.no_email ? ` · ${s.no_email} without an email address` : ''}
                </span>
                {s.last_error ? <span className="mailer-send-error">{s.last_error}</span> : null}
                {s.answered === 0 && s.status !== 'filling' ? (
                  <div>
                    <Button size="sm" variant="ghost" onClick={() => setForgetting(s)}>
                      Not sent? Forget it
                    </Button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        </>
      ) : null}

      <ConfirmDialog
        open={forgetting !== null}
        title="Forget this send list?"
        confirmLabel="Forget send list"
        busy={busy === 'forget'}
        onConfirm={() => void forget()}
        onCancel={() => setForgetting(null)}
      >
        Only if the newsletter was not sent to it: its contacts no longer count as asked, so they can get this survey
        later. Delete the list in LianaMailer yourself.
      </ConfirmDialog>
    </Card>
  );
}
