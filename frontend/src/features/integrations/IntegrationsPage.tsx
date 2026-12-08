import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, type IntegrationsStatus, type LianaConnection, type LookupCheck } from '../../api/client';
import { PageHeader } from '../../components/PageHeader';
import { Badge, Button, ButtonLink, Card, ConfirmDialog, Switch, type BadgeTone } from '../../components/ui';
import { ConnectWizard } from './ConnectWizard';
import { SEND_OPTIONS, errorText, when } from './liana';
import { SyncLog } from './SyncLog';
import { ContactLookup, RestPeriod } from './SurveyContacts';
import './integrations.css';

const STATUS: Record<LianaConnection['status'], { label: string; tone: BadgeTone }> = {
  connected: { label: 'Connected', tone: 'positive' },
  disconnected: { label: 'Not tested', tone: 'outline' },
  error: { label: 'Error', tone: 'negative' },
};

function LianaAutomationCard({
  status,
  onEdit,
  onChange,
  onDisconnected,
  onEventSent,
}: {
  status: IntegrationsStatus;
  onEdit: () => void;
  onChange: (c: LianaConnection) => void;
  onDisconnected: () => void;
  onEventSent: () => void;
}) {
  const c = status.liana_automation;
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const act = async (action: () => Promise<void>) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
    } catch (e) {
      setMessage({ ok: false, text: errorText(e) });
    } finally {
      setBusy(false);
    }
  };

  const head = (
    <div className="integrations-card-head">
      <div>
        <h2 className="integrations-card-title">LianaAutomation</h2>
        <p className="integrations-hint">
          Answers from newsletter links and “Contact me” requests become events on the contact (matched by email
          address), so segments and automations can react to them. Answers from the public link and QR code stay
          anonymous in the survey tool.
        </p>
      </div>
      {c ? <Badge tone={STATUS[c.status].tone}>{STATUS[c.status].label}</Badge> : <Badge tone="muted">Not connected</Badge>}
    </div>
  );

  if (!c) {
    return (
      <Card padded className="integrations-card integrations-main">
        {head}
        <ol className="integrations-flow">
          <li>Answer saved in the survey tool</li>
          <li>Connector sends it with POST /import</li>
          <li>Event on the contact’s timeline in LianaAutomation</li>
          <li>Segments and automations react</li>
        </ol>
        <div>
          <Button variant="primary" onClick={onEdit}>
            Connect LianaAutomation
          </Button>
        </div>
      </Card>
    );
  }

  const sent = status.events.sent ?? 0;
  const failed = status.events.failed ?? 0;
  const skipped = status.events.skipped ?? 0;
  return (
    <Card padded className="integrations-card integrations-main">
      {head}
      {c.status === 'error' && c.last_error ? (
        <p className="wizard-error" role="alert">
          {c.last_error}
        </p>
      ) : null}
      <dl className="integrations-facts">
        <dt>Host</dt>
        <dd>{c.host === 'demo' ? 'Demo (no Liana account)' : c.host}</dd>
        <dt>Client ID</dt>
        <dd>{c.client_id}</dd>
        <dt>Secret</dt>
        <dd>{c.secret_hint ? `••••${c.secret_hint}` : '••••'}</dd>
        <dt>Channel</dt>
        <dd>{c.channel_id ? `${c.channel_name} (ID ${c.channel_id})` : 'Not chosen yet'}</dd>
        <dt>Events</dt>
        <dd>
          {sent} sent, {failed} failed, {skipped} not sent
        </dd>
        <dt>Changed</dt>
        <dd>{when(c.updated_at)}</dd>
      </dl>
      <div className="integrations-switches">
        {SEND_OPTIONS.map((o) => (
          <Switch
            key={o.key}
            label={o.label}
            description={o.description}
            checked={c.settings[o.key]}
            disabled={busy}
            onChange={(checked) =>
              void act(async () => onChange(await api.changeLianaConnection({ settings: { [o.key]: checked } })))
            }
          />
        ))}
      </div>
      {message ? (
        <p className={message.ok ? 'wizard-ok' : 'wizard-error'} role={message.ok ? 'status' : 'alert'}>
          {message.text}
        </p>
      ) : null}
      <div className="integrations-actions">
        <Button
          onClick={() =>
            void act(async () => {
              const result = await api.testLianaConnection();
              onChange(result);
              setMessage(
                result.status === 'connected'
                  ? { ok: true, text: '✓ Connected to LianaAutomation.' }
                  : { ok: false, text: result.last_error ?? 'The test failed.' },
              );
            })
          }
          loading={busy}
        >
          Test connection
        </Button>
        <Button
          disabled={!c.channel_id || busy}
          onClick={() =>
            void act(async () => {
              const event = await api.sendLianaTestEvent();
              onEventSent();
              setMessage(
                event.status === 'sent'
                  ? { ok: true, text: '✓ Test event sent for survey-test-1@example.com. Find it under Contacts in LianaAutomation.' }
                  : { ok: false, text: `Not sent: ${event.last_error}` },
              );
            })
          }
        >
          Send test event
        </Button>
        <Button onClick={onEdit}>Change settings</Button>
        <Button variant="danger" onClick={() => setConfirm(true)}>
          Disconnect
        </Button>
      </div>
      <ConfirmDialog
        open={confirm}
        title="Disconnect LianaAutomation?"
        confirmLabel="Disconnect"
        danger
        busy={busy}
        onCancel={() => setConfirm(false)}
        onConfirm={() =>
          void act(async () => {
            await api.disconnectLiana();
            setConfirm(false);
            onDisconnected();
          })
        }
      >
        The saved credentials and channel are removed and nothing more is sent. The sync log stays.
      </ConfirmDialog>
    </Card>
  );
}

/** The LianaMailer card's badge: the state of the contact lookup, as far as it is known. */
function lookupBadge(apiSetUp: boolean, check: LookupCheck | null): { label: string; tone: BadgeTone } {
  if (!apiSetUp) return { label: 'Lookup not set up', tone: 'muted' };
  if (!check) return { label: 'Lookup not tested', tone: 'outline' };
  return check.ok ? { label: 'Lookup works', tone: 'positive' } : { label: 'Lookup failing', tone: 'negative' };
}

function LianaMailerCard({ apiSetUp }: { apiSetUp: boolean }) {
  const [check, setCheck] = useState<LookupCheck | null>(null);
  const [testing, setTesting] = useState(false);
  const badge = lookupBadge(apiSetUp, check);

  const test = async () => {
    setTesting(true);
    try {
      setCheck(await api.testMailerLookup());
    } catch (e) {
      setCheck({ ok: false, message: errorText(e) });
    } finally {
      setTesting(false);
    }
  };

  return (
    <Card padded className="integrations-card">
      <div className="integrations-card-head">
        <h2 className="integrations-card-title">LianaMailer</h2>
        <Badge tone={badge.tone}>{badge.label}</Badge>
      </div>
      <p className="integrations-hint">
        Put a survey’s rating block in a newsletter. Each number is a link; LianaMailer fills in every recipient’s
        contact ID when it sends, so each reader counts once and their answer is linked to their contact. There is
        never an email address in the link.
      </p>
      <p className={apiSetUp ? 'integrations-hint' : 'wizard-error'}>
        {apiSetUp
          ? 'Contact lookup: the server has the LianaMailer API settings. It finds each reader’s email address in LianaMailer before an event goes to LianaAutomation. Test lookup checks that LianaMailer accepts them.'
          : 'Contact lookup: not set up. Events for newsletter readers wait in the sync log as failed until the server has the LianaMailer API settings (LIANAMAILER_API_HOST, _USER, _SECRET); then press Retry.'}
      </p>
      {check ? (
        <p className={check.ok ? 'wizard-ok' : 'wizard-error'} role={check.ok ? 'status' : 'alert'}>
          {check.ok ? `✓ ${check.message}` : check.message}
        </p>
      ) : null}
      <p className="integrations-hint">
        Open a live survey and copy its <strong>newsletter snippet</strong>. Under <strong>Send through
        LianaMailer</strong> it makes a list for the survey without contacts who got it already or another survey
        recently.
      </p>
      <div className="integrations-actions">
        <ButtonLink to="/surveys">Choose a survey</ButtonLink>
        {apiSetUp ? (
          <Button onClick={() => void test()} loading={testing}>
            Test lookup
          </Button>
        ) : null}
      </div>
      {apiSetUp ? (
        <div className="contacts">
          <h3 className="contacts-title">Who gets which survey</h3>
          <RestPeriod />
          <ContactLookup />
        </div>
      ) : null}
    </Card>
  );
}

function ShareLinkCard() {
  return (
    <Card padded className="integrations-card">
      <div className="integrations-card-head">
        <h2 className="integrations-card-title">Share link and QR code</h2>
        <Badge tone="positive">Ready</Badge>
      </div>
      <p className="integrations-hint">
        Every live survey has a public link and a QR code, for social media posts, posters or automation steps. No
        login needed, and answers stay anonymous unless the reader ticks “Contact me” and leaves an email address.
      </p>
      <p className="integrations-hint">
        Open a live survey and find them under <strong>Share outside email</strong>.
      </p>
      <div>
        <ButtonLink to="/surveys">Choose a survey</ButtonLink>
      </div>
    </Card>
  );
}

function WebsiteEmbedCard() {
  return (
    <Card padded className="integrations-card">
      <div className="integrations-card-head">
        <h2 className="integrations-card-title">Website embed</h2>
        <Badge tone="muted">Planned</Badge>
      </div>
      <p className="integrations-hint">
        A code snippet that shows the survey on your own website. Until then, link to the survey’s public link from
        your site.
      </p>
    </Card>
  );
}

function ExportCard() {
  return (
    <Card padded className="integrations-card">
      <div className="integrations-card-head">
        <h2 className="integrations-card-title">Export and webhooks</h2>
        <Badge tone="muted">Webhooks later</Badge>
      </div>
      <p className="integrations-hint">
        Download every response as CSV from <Link to="/results?tab=responses">Results → Responses</Link>. Webhooks, which
        post each answer to your own URL, are planned.
      </p>
    </Card>
  );
}

function LianaSetupCard() {
  return (
    <Card padded className="integrations-card">
      <h2 className="integrations-card-title">Then, in LianaAutomation</h2>
      <p className="integrations-hint">Once events arrive, build these in Liana (no code). Name everything “Survey tool (test)”.</p>
      <ol className="integrations-checklist">
        <li>
          <strong>Segment “Survey detractors”</strong>: Segments → Add new segment, your channel, event{' '}
          <code>survey_answered</code> with <code>nps_group</code> = detractor.
        </li>
        <li>
          <strong>Segment “Survey promoters”</strong>: the same with promoter.
        </li>
        <li>
          <strong>Automation “Detractor alert”</strong>: when a contact enters the detractor segment, email the account
          owner.
        </li>
        <li>
          <strong>Automation “Contact request”</strong>: on <code>survey_contact_request</code>, notify the owner.
        </li>
        <li>
          <strong>Automation “Promoter thank-you”</strong>: a thank-you email with a “recommend us” link.
        </li>
      </ol>
      <p className="integrations-hint">
        If a segment cannot filter on event items, use one verb per group instead (survey_detractor, survey_promoter).
      </p>
    </Card>
  );
}

export function IntegrationsPage() {
  const [status, setStatus] = useState<IntegrationsStatus | null>(null);
  const [failed, setFailed] = useState(false);
  const [wizard, setWizard] = useState(false);
  const [logReload, setLogReload] = useState(0);

  const load = useCallback(() => {
    setFailed(false);
    api.integrations().then(setStatus, () => setFailed(true));
  }, []);
  useEffect(load, [load]);

  const changed = (connection: LianaConnection) => setStatus((s) => (s ? { ...s, liana_automation: connection } : s));
  const eventSent = () => {
    setLogReload((n) => n + 1);
    load();
  };

  const header = (
    <PageHeader title="Integrations" description="Send survey answers to other Liana products, or share them anywhere." />
  );
  if (failed) {
    return (
      <div className="integrations-page">
        {header}
        <Card padded role="alert" className="integrations-error">
          <strong>We couldn’t load your integrations.</strong>
          <Button onClick={load}>Try again</Button>
        </Card>
      </div>
    );
  }
  if (!status) return <p role="status">Loading integrations…</p>;

  return (
    <div className="integrations-page">
      {header}
      {wizard ? (
        <ConnectWizard
          connection={status.liana_automation}
          demoAvailable={status.demo_available}
          onChange={changed}
          onEventSent={eventSent}
          onClose={() => {
            setWizard(false);
            load();
          }}
        />
      ) : (
        <LianaAutomationCard
          status={status}
          onEdit={() => setWizard(true)}
          onChange={changed}
          onDisconnected={load}
          onEventSent={eventSent}
        />
      )}
      <div className="integrations-grid">
        <LianaMailerCard apiSetUp={status.lianamailer_set_up} />
        <ShareLinkCard />
        <WebsiteEmbedCard />
        <ExportCard />
      </div>
      <SyncLog reload={logReload} onChange={load} />
      <LianaSetupCard />
    </div>
  );
}
