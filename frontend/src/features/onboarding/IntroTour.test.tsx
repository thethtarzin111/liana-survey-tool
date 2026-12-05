import { fireEvent, render, screen } from '@testing-library/react';
import { FirstVisitTour, IntroTour } from './IntroTour';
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
