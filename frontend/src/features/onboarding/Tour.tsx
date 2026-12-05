import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type ReactNode,
} from 'react';
import { createPortal } from 'react-dom';
import { Icon } from '../../components/Icon';
import { Button, IconButton, TextButton, icons, trapTab } from '../../components/ui';
import './onboarding.css';

export type TourStep = {
  id: string;
  title: string;
  text: string;
  icon: string;
  /** The data-tour value of the element the step points at. None: the step is centred. */
  target?: string;
};

/** "Seen" is a per-browser convenience: blocked storage means a tour shows once per page load. */
export function readSeen(key: string): boolean {
  try {
    return window.localStorage.getItem(key) === 'seen';
  } catch {
    return false;
  }
}

export function saveSeen(key: string) {
  try {
    window.localStorage.setItem(key, 'seen');
  } catch {
    // Storage blocked: the tour shows again on the next page load.
  }
}

const GAP = 16; // between the target and the tour box, and from the window's edges
const RING = 4; // highlight outline around the target
const ARROW_INSET = 20; // the arrow stays this far from the box's corners

type Box = { top: number; left: number; width: number; height: number };
type Size = { width: number; height: number };
export type Side = 'right' | 'bottom' | 'top' | 'left';
export type Placement = { top: number; left: number; side: Side; arrow: number };

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(value, max));

/**
 * Puts the tour box beside the target: right, else below, above or left, whichever fits first.
 * The box stays inside the window and the arrow points at the middle of the target.
 * Null when it fits nowhere: then the step is centred.
 */
export function placeBeside(target: Box, box: Size, view: Size): Placement | null {
  const midY = target.top + target.height / 2;
  const midX = target.left + target.width / 2;
  const fitsHeight = box.height <= view.height - 2 * GAP;
  const fitsWidth = box.width <= view.width - 2 * GAP;
  const sideways = (left: number, side: Side): Placement => {
    const top = clamp(midY - box.height / 2, GAP, view.height - box.height - GAP);
    return { top, left, side, arrow: clamp(midY - top, ARROW_INSET, box.height - ARROW_INSET) };
  };
  const upOrDown = (top: number, side: Side): Placement => {
    const left = clamp(midX - box.width / 2, GAP, view.width - box.width - GAP);
    return { top, left, side, arrow: clamp(midX - left, ARROW_INSET, box.width - ARROW_INSET) };
  };

  const right = target.left + target.width + GAP;
  if (fitsHeight && right + box.width <= view.width - GAP) return sideways(right, 'right');
  const below = target.top + target.height + GAP;
  if (fitsWidth && below + box.height <= view.height - GAP) return upOrDown(below, 'bottom');
  const above = target.top - GAP - box.height;
  if (fitsWidth && above >= GAP) return upOrDown(above, 'top');
  const left = target.left - GAP - box.width;
  if (fitsHeight && left >= GAP) return sideways(left, 'left');
  return null;
}

const selector = (target: string) => `[data-tour="${CSS.escape(target)}"]`;

/** The step's target, if it is on screen (the sidebar is a hidden drawer on narrow screens). */
function findTarget(target: string | undefined): HTMLElement | null {
  if (!target) return null;
  const el = document.querySelector<HTMLElement>(selector(target));
  if (!el) return null;
  const r = el.getBoundingClientRect();
  if (r.width === 0 || r.height === 0 || r.right <= 0 || r.left >= window.innerWidth) return null;
  return getComputedStyle(el).visibility === 'hidden' ? null : el;
}

/** Steps whose target is not on the page at all are left out (e.g. no preview for custom surveys). */
const onThisPage = (steps: TourStep[]) =>
  steps.filter((s) => !s.target || document.querySelector(selector(s.target)));

type Props = { open: boolean; onClose: () => void; steps: TourStep[] };

/**
 * Step-by-step tour in a modal dialog. A step with a target dims the page around that element
 * and opens beside it; otherwise the dialog is centred. Focus starts on Next, stays inside the
 * dialog, and goes back to where it was when the dialog closes. Escape, the ✕, the backdrop,
 * Skip tour and Done all close it.
 */
export function Tour({ open, onClose, steps }: Props) {
  const [at, setAt] = useState(0);
  const [shown, setShown] = useState(steps);
  const titleId = useId();
  const textId = useId();
  const box = useRef<HTMLDivElement>(null);
  const next = useRef<HTMLButtonElement>(null);
  const [spot, setSpot] = useState<Box | null>(null);
  const [place, setPlace] = useState<Placement | null>(null);
  const target = shown[at]?.target;

  useLayoutEffect(() => {
    if (!open) return;
    setAt(0);
    setShown(onThisPage(steps));
  }, [open, steps]);

  useEffect(() => {
    if (!open) return;
    const before = document.activeElement as HTMLElement | null;
    next.current?.focus();
    return () => before?.focus?.();
  }, [open]);

  // Back disappears on the first step: keep focus inside the dialog when it goes.
  useEffect(() => {
    if (open && !box.current?.contains(document.activeElement)) next.current?.focus();
  }, [at, open]);

  // Point at the step's target; follow it when it or the window is resized, or the page scrolls.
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
      const { width, height } = dialogBox.getBoundingClientRect();
      const placed = placeBeside(ring, { width, height }, { width: window.innerWidth, height: window.innerHeight });
      setSpot(placed ? ring : null);
      setPlace(placed);
    };
    const el = findTarget(target);
    el?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
    update();
    // Content that loads later (e.g. the newsletter snippet) changes the target's size.
    const resized = el && typeof ResizeObserver !== 'undefined' ? new ResizeObserver(update) : null;
    if (el) resized?.observe(el);
    window.addEventListener('resize', update);
    window.addEventListener('scroll', update, true);
    return () => {
      resized?.disconnect();
      window.removeEventListener('resize', update);
      window.removeEventListener('scroll', update, true);
    };
  }, [open, target, at]);

  const step = shown[at];
  if (!open || !step) return null;

  const last = at === shown.length - 1;
  const boxStyle: CSSProperties | undefined = place
    ? ({ top: place.top, left: place.left, '--tour-arrow': `${place.arrow}px` } as CSSProperties)
    : undefined;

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
        data-side={place?.side}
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
          Step {at + 1} of {shown.length}
        </p>
        <h2 className="dialog-title" id={titleId}>
          {step.title}
        </h2>
        <p className="dialog-text" id={textId}>
          {step.text}
        </p>
        <ol className="tour-dots" aria-hidden="true">
          {shown.map((s, i) => (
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

/** A tour that opens on the first visit; closing it in any way marks it seen. */
export function FirstVisitTour({ storageKey, steps }: { storageKey: string; steps: TourStep[] }) {
  const [open, setOpen] = useState(() => !readSeen(storageKey));
  return (
    <Tour
      open={open}
      steps={steps}
      onClose={() => {
        saveSeen(storageKey);
        setOpen(false);
      }}
    />
  );
}

/**
 * A page's tips: shown the first time the page opens, and again from the button
 * (put it in the PageHeader's `tips`).
 */
export function usePageTips(page: string, steps: TourStep[]): { button: ReactNode; tour: ReactNode } {
  const key = `lianasurvey.tips.${page}`;
  const [open, setOpen] = useState(() => !readSeen(key));
  return {
    button: (
      <IconButton
        className="page-tips-button"
        label="Show tips for this page"
        icon={icons.info}
        iconSize={18}
        onClick={() => setOpen(true)}
      />
    ),
    tour: (
      <Tour
        open={open}
        steps={steps}
        onClose={() => {
          saveSeen(key);
          setOpen(false);
        }}
      />
    ),
  };
}
