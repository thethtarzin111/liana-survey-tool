import { fireEvent, render, screen } from '@testing-library/react';
import { FirstVisitTour, IntroTour, placeNextTo } from './IntroTour';
import { INTRO_STEPS } from './introSteps';

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

const dialog = () => screen.queryByRole('dialog');

test('the first visit opens the tour on its first step, with focus on Next', () => {
  render(<FirstVisitTour />);
  expect(screen.getByRole('dialog', { name: INTRO_STEPS[0].title })).toHaveAttribute('aria-modal', 'true');
  expect(screen.getByText(`Step 1 of ${INTRO_STEPS.length}`)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Next' })).toHaveFocus();
  expect(screen.queryByRole('button', { name: 'Back' })).not.toBeInTheDocument();
});

test('Next and Back move through the steps, and Done on the last one closes the tour', () => {
  render(<FirstVisitTour />);
  fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  expect(screen.getByRole('dialog', { name: INTRO_STEPS[1].title })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Back' }));
  expect(screen.getByRole('dialog', { name: INTRO_STEPS[0].title })).toBeInTheDocument();
  // Back is gone on the first step: focus stays in the dialog.
  expect(dialog()).toContainElement(document.activeElement as HTMLElement);

  for (let i = 1; i < INTRO_STEPS.length; i++) fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  expect(screen.getByRole('dialog', { name: INTRO_STEPS.at(-1)!.title })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Skip tour' })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Done' }));
  expect(dialog()).not.toBeInTheDocument();
});

test.each([
  ['the ✕', () => fireEvent.click(screen.getByRole('button', { name: 'Close the tour' }))],
  ['Skip tour', () => fireEvent.click(screen.getByRole('button', { name: 'Skip tour' }))],
  ['Escape', () => fireEvent.keyDown(dialog()!, { key: 'Escape' })],
  ['the backdrop', () => fireEvent.mouseDown(dialog()!.parentElement!)],
])('closing with %s keeps the tour closed on the next visit', (_how, close) => {
  const first = render(<FirstVisitTour />);
  close();
  expect(dialog()).not.toBeInTheDocument();
  first.unmount();

  render(<FirstVisitTour />);
  expect(dialog()).not.toBeInTheDocument();
});

test('blocked storage still opens the tour and lets it close', () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new DOMException('blocked', 'SecurityError');
  });
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new DOMException('blocked', 'SecurityError');
  });
  render(<FirstVisitTour />);
  fireEvent.click(screen.getByRole('button', { name: 'Close the tour' }));
  expect(dialog()).not.toBeInTheDocument();
});

test('reopening starts from the first step again', () => {
  const onClose = vi.fn();
  const { rerender } = render(<IntroTour open onClose={onClose} />);
  fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  rerender(<IntroTour open={false} onClose={onClose} />);
  rerender(<IntroTour open onClose={onClose} />);
  expect(screen.getByRole('dialog', { name: INTRO_STEPS[0].title })).toBeInTheDocument();
});

/** Puts the sidebar targets on the page, 200px wide down the left side. */
function renderTargets() {
  const targets = [...new Set(INTRO_STEPS.flatMap((s) => (s.target ? [s.target] : [])))];
  targets.forEach((target, i) => {
    const el = document.createElement('a');
    el.dataset.tour = target;
    el.getBoundingClientRect = () => ({ top: 100 + 40 * i, left: 16, width: 200, height: 36, right: 216, bottom: 136 + 40 * i, x: 16, y: 100 + 40 * i, toJSON: () => ({}) });
    document.body.append(el);
  });
  return () => document.querySelectorAll('[data-tour]').forEach((el) => el.remove());
}

test('each step with a target opens next to it and highlights it', () => {
  const cleanup = renderTargets();
  render(<IntroTour open onClose={() => {}} />);
  // The welcome step has no target: centred, nothing highlighted.
  expect(dialog()).not.toHaveClass('pointing');
  expect(document.querySelector('.tour-spotlight')).toBeNull();

  for (const step of INTRO_STEPS.slice(1)) {
    fireEvent.click(screen.getByRole('button', { name: 'Next' }));
    const box = screen.getByRole('dialog', { name: step.title });
    const target = document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`)!.getBoundingClientRect();
    expect(box).toHaveClass('pointing');
    expect(box.style.left).toBe(`${target.right + 4 + 16}px`);
    expect((document.querySelector('.tour-spotlight') as HTMLElement).style.top).toBe(`${target.top - 4}px`);
  }
  cleanup();
});

test('a step whose target is hidden (the sidebar drawer on narrow screens) is centred', () => {
  const cleanup = renderTargets();
  document.querySelectorAll<HTMLElement>('[data-tour]').forEach((el) => (el.style.visibility = 'hidden'));
  render(<IntroTour open onClose={() => {}} />);
  fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  expect(screen.getByRole('dialog', { name: INTRO_STEPS[1].title })).not.toHaveClass('pointing');
  expect(document.querySelector('.tour-spotlight')).toBeNull();
  cleanup();
});

test('placeNextTo keeps the box inside the window and the arrow on the target', () => {
  const view = { width: 1280, height: 800 };
  expect(placeNextTo({ top: 300, left: 10, width: 200, height: 40 }, { width: 480, height: 240 }, view)).toEqual({
    top: 200,
    left: 226,
    arrow: 120,
  });
  // Near the bottom: moved up, the arrow follows the target.
  expect(placeNextTo({ top: 740, left: 10, width: 200, height: 40 }, { width: 480, height: 240 }, view)).toEqual({
    top: 544,
    left: 226,
    arrow: 216,
  });
  // No room on the right: centred instead.
  expect(placeNextTo({ top: 300, left: 10, width: 200, height: 40 }, { width: 480, height: 240 }, { width: 600, height: 800 })).toBeNull();
});
