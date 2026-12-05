import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from 'react';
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

const GAP = 16; // between the target and the tour box, and from the window's edges
const RING = 4; // highlight outline around the target

type Box = { top: number; left: number; width: number; height: number };
export type Placement = { top: number; left: number; arrow: number };

/** The step's target, if it is on screen (the sidebar is a hidden drawer on narrow screens). */
function findTarget(target: string | undefined): HTMLElement | null {
  if (!target) return null;
  const el = document.querySelector<HTMLElement>(`[data-tour="${target}"]`);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  if (r.width === 0 || r.height === 0 || r.right <= 0 || r.left >= window.innerWidth) return null;
  return getComputedStyle(el).visibility === 'hidden' ? null : el;
}

/**
 * Puts the tour box to the right of the target, vertically centred on it but kept inside the
 * window, with the arrow at the target's middle. Null when there is no room: then it is centred.
 */
export function placeNextTo(target: Box, box: { width: number; height: number }, view: { width: number; height: number }): Placement | null {
  const left = target.left + target.width + GAP;
  if (left + box.width > view.width - GAP) return null;
  const middle = target.top + target.height / 2;
  const top = Math.max(GAP, Math.min(middle - box.height / 2, view.height - box.height - GAP));
  const arrow = Math.max(GAP, Math.min(middle - top, box.height - GAP));
  return { top, left, arrow };
}

type Props = { open: boolean; onClose: () => void };

/**
 * Step-by-step introduction to the app in a modal dialog. A step with a target dims the page
 * around that element (in the sidebar) and opens next to it; otherwise the dialog is centred. Focus starts on Next, stays inside the
 * dialog, and goes back to where it was when the dialog closes. Escape, the ✕, the backdrop,
 * Skip tour and Done all close it.
 */
export function IntroTour({ open, onClose }: Props) {
  const [at, setAt] = useState(0);
  const titleId = useId();
  const textId = useId();
  const box = useRef<HTMLDivElement>(null);
  const next = useRef<HTMLButtonElement>(null);
  const [spot, setSpot] = useState<Box | null>(null);
  const [place, setPlace] = useState<Placement | null>(null);
  const target = INTRO_STEPS[at]?.target;

  // Point at the step's target; follow it when the window is resized or scrolled.
  useLayoutEffect(() => {
    if (!open) return;
    const update = () => {
      const el = findTarget(target);
      const dialogBox = box.current;
      if (!el || !dialogBox) {
        setSpot(null);
        setPlace(null);
        return;
      }
      const r = el.getBoundingClientRect();
      const ring = { top: r.top - RING, left: r.left - RING, width: r.width + 2 * RING, height: r.height + 2 * RING };
      const placed = placeNextTo(ring, dialogBox.getBoundingClientRect(), { width: window.innerWidth, height: window.innerHeight });
      setSpot(placed ? ring : null);
      setPlace(placed);
    };
    findTarget(target)?.scrollIntoView?.({ block: 'nearest' });
    update();
    window.addEventListener('resize', update);
    window.addEventListener('scroll', update, true);
    return () => {
      window.removeEventListener('resize', update);
      window.removeEventListener('scroll', update, true);
    };
  }, [open, target]);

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
  const boxStyle: CSSProperties | undefined = place
    ? ({ top: place.top, left: place.left, '--tour-arrow': `${place.arrow}px` } as CSSProperties)
    : undefined;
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
      className={place ? 'dialog-scrim tour-scrim pointing' : 'dialog-scrim tour-scrim'}
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {spot ? (
        <div
          className="tour-spotlight"
          aria-hidden="true"
          style={{ top: spot.top, left: spot.left, width: spot.width, height: spot.height }}
        />
      ) : null}
      <div
        ref={box}
        className={place ? 'dialog tour pointing' : 'dialog tour'}
        style={boxStyle}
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
