import { useState } from 'react';
import { api, type ContactStatus } from '../../api/client';
import { Select } from '../../components/ui';

/** Where the team is with a “Contact me” request, in the order it usually goes. */
export const CONTACT_STATUSES: { value: ContactStatus; label: string }[] = [
  { value: 'new', label: 'New' },
  { value: 'contacted', label: 'Contacted' },
  { value: 'done', label: 'Done' },
];

export const contactStatusLabel = (status: ContactStatus) =>
  CONTACT_STATUSES.find((s) => s.value === status)?.label ?? status;

type Props = {
  surveyId: string;
  responseId: string;
  /** The response's short ID, so each drop-down has its own accessible name. */
  displayId: string;
  value: ContactStatus;
  onSaved: (status: ContactStatus) => void;
};

/** A drop-down that saves the status of one contact request as soon as it changes. */
export function ContactStatusSelect({ surveyId, responseId, displayId, value, onSaved }: Props) {
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  const change = (status: ContactStatus) => {
    setSaving(true);
    setFailed(false);
    api.setContactStatus(surveyId, responseId, status).then(
      () => {
        setSaving(false);
        onSaved(status);
      },
      () => {
        setSaving(false);
        setFailed(true);
      },
    );
  };

  return (
    <span className="response-contact-status">
      <Select
        label={`Status of ${displayId}`}
        hideLabel
        value={value}
        disabled={saving}
        options={CONTACT_STATUSES}
        onChange={(e) => change(e.target.value as ContactStatus)}
      />
      {failed ? <span role="alert">We couldn’t save the status.</span> : null}
    </span>
  );
}
