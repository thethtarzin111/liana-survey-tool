import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  api,
  ApiError,
  type AudienceSegment,
  type IntegrationsStatus,
  type SegmentSuggestions,
  type SegmentTone,
  type SuggestedSegment,
} from '../../api/client';
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  ConfirmDialog,
  EmptyState,
  TextButton,
  TextField,
  icons,
  useToast,
  type BadgeTone,
} from '../../components/ui';
import { plural } from './format';

const TONES: Record<SegmentTone, { label: string; badge: BadgeTone }> = {
  contact: { label: 'Asked to be contacted', badge: 'outline' },
  negative: { label: 'Unhappy', badge: 'negative' },
  neutral: { label: 'In between', badge: 'neutral' },
  positive: { label: 'Happy', badge: 'positive' },
};

/** The API's message for a failed call, or a general one. */
function problem(error: unknown): string {
  if (error instanceof ApiError) {
    const detail = (error.body as { detail?: unknown } | null)?.detail;
    if (typeof detail === 'string') return detail;
  }
  return 'Something went wrong. Try again.';
}

/** "23 Nov 2026, 10:04" */
function when(iso: string): string {
  return new Date(iso).toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/** Why the builder suggests this many segments, in one or two sentences. */
export function whyText(data: SegmentSuggestions): string {
  const count = data.segments.length;
  const parts: string[] = [];
  if (data.too_small) {
    parts.push(
      `${data.too_small} had fewer than ${data.min_members} readers or under ${data.min_share}% of their answer group`,
    );
  }
  if (data.overlapping) parts.push(`${data.overlapping} were nearly the same readers as a better one`);
  if (data.over_limit) parts.push(`${data.over_limit} more did not fit the limit of ${data.max_segments}`);
  const looked = `We looked at ${plural(data.considered, 'possible group', 'possible groups')}`;
  const result = `${plural(count, 'segment', 'segments')} ${count === 1 ? 'is' : 'are'} worth a follow-up of ${count === 1 ? 'its' : 'their'} own.`;
  return parts.length ? `${looked}: ${parts.join(', ')}. So ${result}` : `${looked}. ${result}`;
}

function ToneBadge({ tone }: { tone: SegmentTone }) {
  return <Badge tone={TONES[tone].badge}>{TONES[tone].label}</Badge>;
}

function SuggestionCard({
  segment,
  reachable,
  saving,
  onSave,
}: {
  segment: SuggestedSegment;
  reachable: number;
  saving: boolean;
  onSave: () => void;
}) {
  return (
    <Card className="results-card segment-card">
      <div className="results-card-head">
        <ToneBadge tone={segment.tone} />
        <span className="insights-ai-badge">AI-generated</span>
      </div>
      <h4 className="segment-name">{segment.name}</h4>
      <p className="segment-rule">{segment.label}</p>
      <p className="segment-count">
        <strong>{plural(segment.members, 'reader', 'readers')}</strong>
        {segment.percent !== null ? ` · ${segment.percent}% of the ${reachable} newsletter readers` : ''}
      </p>
      {segment.description ? <p className="segment-text">{segment.description}</p> : null}
      <p className="segment-text">
        <span className="segment-text-label">Suggested automation: </span>
        {segment.suggested_action}
      </p>
      <div className="segment-actions">
        {segment.saved_id ? (
          <Badge tone="muted">Saved</Badge>
        ) : (
          <Button variant="primary" size="sm" loading={saving} onClick={onSave}>
            Save segment
          </Button>
        )}
      </div>
    </Card>
  );
}

type Busy = 'send' | 'refresh' | 'delete' | 'rename' | null;

function SavedSegmentCard({
  segment,
  canSend,
  busy,
  error,
  onSend,
  onRefresh,
  onRename,
  onDelete,
}: {
  segment: AudienceSegment;
  canSend: boolean;
  busy: Busy;
  error: string | null;
  onSend: () => void;
  onRefresh: () => void;
  onRename: (name: string) => void;
  onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(segment.name);
  useEffect(() => setDraft(segment.name), [segment.name]);

  const save = (e: FormEvent) => {
    e.preventDefault();
    const name = draft.trim();
    if (name && name !== segment.name) onRename(name);
    setEditing(false);
  };

  return (
    <Card className="results-card segment-card" aria-busy={busy !== null || undefined}>
      <div className="results-card-head">
        <ToneBadge tone={segment.tone} />
        {!editing ? <TextButton onClick={() => setEditing(true)}>Rename</TextButton> : null}
      </div>
      {editing ? (
        <form className="insights-rename" onSubmit={save}>
          <TextField
            label="Segment name"
            value={draft}
            maxLength={80}
            autoFocus
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setEditing(false);
            }}
          />
          <Button type="submit" variant="primary" size="sm">Save</Button>
          <Button size="sm" onClick={() => setEditing(false)}>Cancel</Button>
        </form>
      ) : (
        <h4 className="segment-name">{segment.name}</h4>
      )}
      <p className="segment-rule">{segment.label}</p>
      <p className="segment-key">
        Tag in LianaAutomation: <code>{segment.key}</code>
      </p>
      <ul className="segment-stats" aria-label="Readers">
        <li><strong>{segment.members}</strong> meet the rule now</li>
        {segment.sent_earlier ? (
          <li><strong>{segment.sent_earlier}</strong> sent earlier, no longer meet it (still in LianaAutomation)</li>
        ) : null}
        <li><strong>{segment.sent}</strong> sent</li>
        <li><strong>{segment.waiting}</strong> waiting</li>
        {segment.not_sent ? <li><strong>{segment.not_sent}</strong> not sent (see the sync log)</li> : null}
      </ul>
      {segment.suggested_action ? (
        <p className="segment-text">
          <span className="segment-text-label">Suggested automation: </span>
          {segment.suggested_action}
        </p>
      ) : null}
      <p className="segment-meta">
        {segment.last_sent_at ? `Last sent ${when(segment.last_sent_at)}` : 'Not sent yet'}
        {segment.members_updated_at ? ` · Readers updated ${when(segment.members_updated_at)}` : ''}
      </p>
      {error ? (
        <p className="segment-error" role="alert">
          {error}
        </p>
      ) : null}
      <div className="segment-actions">
        <Button variant="primary" size="sm" loading={busy === 'send'} disabled={!canSend || busy !== null} onClick={onSend}>
          Send to LianaAutomation
        </Button>
        <Button size="sm" loading={busy === 'refresh'} disabled={busy !== null} onClick={onRefresh}>
          Update readers
        </Button>
        <Button size="sm" variant="danger" disabled={busy !== null} onClick={onDelete}>
          Delete
        </Button>
      </div>
    </Card>
  );
}

/** Results → Segment builder: segments the answers support, saved and sent to LianaAutomation. */
export function SegmentBuilderTab({ surveyId, onReadAll }: { surveyId: string; onReadAll: () => void }) {
  const toast = useToast();
  const [data, setData] = useState<SegmentSuggestions | null>(null);
  const [saved, setSaved] = useState<AudienceSegment[] | null>(null);
  const [status, setStatus] = useState<IntegrationsStatus | null>(null);
  const [failed, setFailed] = useState(false);
  const [reload, setReload] = useState(0);
  const [saving, setSaving] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [busy, setBusy] = useState<{ id: string; what: Busy } | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [deleting, setDeleting] = useState<AudienceSegment | null>(null);

  useEffect(() => {
    let active = true;
    setData(null);
    setFailed(false);
    Promise.all([api.segmentBuilder(surveyId), api.audienceSegments(surveyId)]).then(
      ([suggestions, list]) => {
        if (!active) return;
        setData(suggestions);
        setSaved(list);
      },
      () => {
        if (active) setFailed(true);
      },
    );
    // Only for the Send button: the tab works without it.
    api.integrations().then(
      (s) => { if (active) setStatus(s); },
      () => undefined,
    );
    return () => {
      active = false;
    };
  }, [surveyId, reload]);

  const replace = useCallback((segment: AudienceSegment) => {
    setSaved((list) => (list ?? []).map((s) => (s.id === segment.id ? segment : s)));
  }, []);

  const setError = (id: string, message: string | null) =>
    setErrors((all) => {
      const next = { ...all };
      if (message) next[id] = message;
      else delete next[id];
      return next;
    });

  if (failed) {
    return (
      <Card padded role="alert" className="results-error">
        <strong>We couldn’t load the segment builder.</strong>
        <Button onClick={() => setReload((n) => n + 1)}>Try again</Button>
      </Card>
    );
  }
  if (!data || !saved) return <p role="status">Finding segments in the answers…</p>;

  const connection = status?.liana_automation ?? null;
  const connected = connection?.status === 'connected' && !!connection.channel_id;
  const canSend = connected && !!status?.lianamailer_set_up;
  const anonymous = data.responses - data.reachable;

  const saveSuggestion = async (s: SuggestedSegment) => {
    setSaving(s.key);
    setSaveError(null);
    try {
      const made = await api.saveAudienceSegment(surveyId, {
        name: s.name,
        rule: s.rule,
        description: s.description,
        suggested_action: s.suggested_action,
        source: 'ai',
      });
      setSaved((list) => [...(list ?? []), made]);
      setData((d) =>
        d ? { ...d, segments: d.segments.map((x) => (x.key === s.key ? { ...x, saved_id: made.id } : x)) } : d,
      );
      toast(`Saved “${made.name}”.`);
    } catch (error) {
      setSaveError(problem(error));
    } finally {
      setSaving(null);
    }
  };

  const run = async (segment: AudienceSegment, what: Busy, action: () => Promise<void>) => {
    setBusy({ id: segment.id, what });
    setError(segment.id, null);
    try {
      await action();
    } catch (error) {
      setError(segment.id, problem(error));
    } finally {
      setBusy(null);
    }
  };

  const send = (segment: AudienceSegment) =>
    run(segment, 'send', async () => {
      // New answers first, so readers who joined since saving are sent too.
      await api.refreshAudienceSegment(surveyId, segment.id);
      const result = await api.sendAudienceSegment(segment.id);
      replace(await api.audienceSegments(surveyId).then((all) => all.find((s) => s.id === segment.id) ?? segment));
      const notSent = result.skipped + result.failed;
      toast(
        result.sent || notSent
          ? `Sent ${plural(result.sent, 'reader', 'readers')} to LianaAutomation.` +
              (notSent ? ` ${notSent} not sent: see the sync log.` : '')
          : 'Nothing new to send: every reader in this segment was sent already.',
      );
      if (result.remaining) {
        setError(segment.id, `${plural(result.remaining, 'reader is', 'readers are')} still waiting. Press Send again.`);
      }
    });

  const refresh = (segment: AudienceSegment) =>
    run(segment, 'refresh', async () => {
      const updated = await api.refreshAudienceSegment(surveyId, segment.id);
      replace(updated);
      toast(`“${updated.name}” has ${plural(updated.members, 'reader', 'readers')}.`);
    });

  const rename = (segment: AudienceSegment, name: string) =>
    run(segment, 'rename', async () => {
      replace(await api.changeAudienceSegment(surveyId, segment.id, { name }));
    });

  const remove = async () => {
    if (!deleting) return;
    const segment = deleting;
    await run(segment, 'delete', async () => {
      await api.deleteAudienceSegment(surveyId, segment.id);
      setSaved((list) => (list ?? []).filter((s) => s.id !== segment.id));
      setData((d) =>
        d
          ? { ...d, segments: d.segments.map((x) => (x.saved_id === segment.id ? { ...x, saved_id: null } : x)) }
          : d,
      );
      toast(`Deleted “${segment.name}”.`);
    });
    setDeleting(null);
  };

  return (
    <div className="segments">
      <Card className="results-card">
        <div className="results-card-head">
          <h3 className="results-card-title">Suggested segments</h3>
          <span className="insights-ai-badge">AI-generated</span>
        </div>
        {data.reachable === 0 ? (
          <EmptyState
            icon={icons.chart}
            title="No newsletter answers yet"
            text="Segments hold newsletter readers, so LianaAutomation knows who they are. Answers from the public link and the QR code are anonymous and are never in a segment."
            actions={data.responses > 0 ? <Button onClick={onReadAll}>Read the answers</Button> : undefined}
          />
        ) : (
          <>
            <p className="segment-why">{whyText(data)}</p>
            <p className="segment-note">
              {plural(data.reachable, 'newsletter reader', 'newsletter readers')} can be in a segment.
              {anonymous > 0
                ? ` ${plural(anonymous, 'answer', 'answers')} from the public link or QR code ${anonymous === 1 ? 'is' : 'are'} anonymous and never in one.`
                : ''}
              {data.themes_used
                ? ' Comment themes come from Comment insights.'
                : ' Too few comments for themes: segments use the scores, reasons and “Contact me”.'}{' '}
              Who is in a segment is worked out from its rule, never by the AI. All answers of the survey are used,
              whichever link segment is chosen above.
            </p>
          </>
        )}
        {saveError ? (
          <p className="segment-error" role="alert">
            {saveError}
          </p>
        ) : null}
      </Card>

      {data.segments.length > 0 ? (
        <div className="segment-grid">
          {data.segments.map((s) => (
            <SuggestionCard
              key={s.key}
              segment={s}
              reachable={data.reachable}
              saving={saving === s.key}
              onSave={() => void saveSuggestion(s)}
            />
          ))}
        </div>
      ) : data.reachable > 0 ? (
        <p className="segment-note">
          No segment is worth its own follow-up yet: each group has fewer than {data.min_members} readers. Try again
          when more answers are in.
        </p>
      ) : null}

      <Card className="results-card">
        <div className="results-card-head">
          <h3 className="results-card-title">Saved segments</h3>
        </div>
        {!canSend ? (
          <p className="segment-note" role="note">
            {!connected
              ? 'To send segments, connect LianaAutomation and choose a channel on the Integrations page.'
              : 'To send segments, the server needs the LianaMailer API settings, so LianaAutomation knows who the readers are.'}{' '}
            <ButtonLink to="/integrations" size="sm">Open Integrations</ButtonLink>
          </p>
        ) : null}
        {saved.length === 0 ? (
          <p className="segment-note">Nothing saved yet. Save a suggestion above to send it to LianaAutomation.</p>
        ) : null}
      </Card>
      {saved.length > 0 ? (
        <div className="segment-grid">
          {saved.map((s) => (
            <SavedSegmentCard
              key={s.id}
              segment={s}
              canSend={canSend}
              busy={busy?.id === s.id ? busy.what : null}
              error={errors[s.id] ?? null}
              onSend={() => void send(s)}
              onRefresh={() => void refresh(s)}
              onRename={(name) => void rename(s, name)}
              onDelete={() => setDeleting(s)}
            />
          ))}
        </div>
      ) : null}

      <Card className="results-card segment-howto">
        <h3 className="results-card-title">Using a segment in LianaAutomation</h3>
        <ol>
          <li>Save a segment here and press <strong>Send to LianaAutomation</strong>. Each reader gets a <code>survey_segment</code> event on their timeline, with the segment’s tag as <code>segment_key</code>.</li>
          <li>In LianaAutomation, make a segment of contacts who have a <code>survey_segment</code> event whose <code>segment_key</code> is the tag.</li>
          <li>Start an automation for it, for example the suggested one. Press Send again later: only readers who joined since are sent.</li>
        </ol>
        <p className="segment-meta">
          Only the segment’s tag and name and the survey are sent: never answers or comments.
          {data.run.writer ? ` Wording: ${data.run.writer}.` : ''}
          {data.run.themes ? ` Themes: ${data.run.themes}.` : ''}
        </p>
      </Card>

      <ConfirmDialog
        open={deleting !== null}
        title="Delete this segment?"
        confirmLabel="Delete segment"
        danger
        busy={busy?.what === 'delete'}
        onConfirm={() => void remove()}
        onCancel={() => setDeleting(null)}
      >
        “{deleting?.name}” is removed here. What was sent stays in LianaAutomation and in the sync log; a segment built
        on its tag there gets no new readers.
      </ConfirmDialog>
    </div>
  );
}
