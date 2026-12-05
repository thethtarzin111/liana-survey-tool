import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { createPortal } from 'react-dom';
import { Icon } from '../../components/Icon';
import { Button, IconButton, TextButton, icons, trapTab } from '../../components/ui';
import { INTRO_STEPS } from './introSteps';
import './onboarding.css';

const STORAGE_KEY = 'lianasurvey.introTour';

/** "Seen" is a per-browser convenience: blocked storage means the tour shows once per page load. */
export function readTourSeen(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === 'seen';
  } catch {
    return false;
  }
}

function saveTourSeen() {
  try {
    window.localStorage.setItem(STORAGE_KEY, 'seen');
  } catch {
    // Storage blocked: the tour shows again on the next page load.
  }
}

type Props = { open: boolean; onClose: () => void };

/**
 * Step-by-step introduction to the app in a modal dialog. Focus starts on Next, stays inside the
 * dialog, and goes back to where it was when the dialog closes. Escape, the ✕, the backdrop,
 * Skip tour and Done all close it.
 */
export function IntroTour({ open, onClose }: Props) {
  const [at, setAt] = useState(0);
  const titleId = useId();
  const textId = useId();
  const box = useRef<HTMLDivElement>(null);
  const next = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    setAt(0);
    const before = document.activeElement as HTMLElement | null;
    next.current?.focus();
    return () => before?.focus?.();
  }, [open]);

  // Back disappears on the first step: keep focus inside the dialog when it goes.
  useEffect(() => {
    if (open && !box.current?.contains(document.activeElement)) next.current?.focus();
  }, [at, open]);

  if (!open) return null;

  const step = INTRO_STEPS[at];
  const last = at === INTRO_STEPS.length - 1;

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.stopPropagation();
      onClose();
      return;
    }
    trapTab(e, box.current);
  };

  return createPortal(
    <div
      className="dialog-scrim"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={box}
        className="dialog tour"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={textId}
        onKeyDown={onKeyDown}
      >
        <IconButton className="tour-close" label="Close the tour" icon={icons.close} iconSize={16} onClick={onClose} />
        <span className="tour-icon" aria-hidden="true">
          <Icon path={step.icon} size={22} />
        </span>
        <p className="tour-count">
          Step {at + 1} of {INTRO_STEPS.length}
        </p>
        <h2 className="dialog-title" id={titleId}>
          {step.title}
        </h2>
        <p className="dialog-text" id={textId}>
          {step.text}
        </p>
        <ol className="tour-dots" aria-hidden="true">
          {INTRO_STEPS.map((s, i) => (
            <li key={s.id} className={i === at ? 'on' : undefined} />
          ))}
        </ol>
        <div className="dialog-actions tour-actions">
          {last ? null : <TextButton onClick={onClose}>Skip tour</TextButton>}
          <span className="tour-nav">
            {at > 0 ? (
              <Button variant="secondary" onClick={() => setAt(at - 1)}>
                Back
              </Button>
            ) : null}
            <Button ref={next} variant="primary" onClick={last ? onClose : () => setAt(at + 1)}>
              {last ? 'Done' : 'Next'}
            </Button>
          </span>
        </div>
      </div>
    </div>,
    document.body,
  );
}

/** Opens the tour on the first visit to the front page; closing it in any way marks it seen. */
export function FirstVisitTour() {
  const [open, setOpen] = useState(() => !readTourSeen());
  return (
    <IntroTour
      open={open}
      onClose={() => {
        saveTourSeen();
        setOpen(false);
      }}
    />
  );
}
