import { fireEvent, render, screen } from '@testing-library/react';
import { PageHeader } from '../../components/PageHeader';
import { icons } from '../../components/ui';
import { Tour, placeBeside, usePageTips, type TourStep } from './Tour';

afterEach(() => localStorage.clear());

const view = { width: 1280, height: 800 };
const box = { width: 480, height: 240 };

test('placeBeside prefers the right, keeps the box in the window and the arrow on the target', () => {
  expect(placeBeside({ top: 300, left: 10, width: 200, height: 40 }, box, view)).toEqual({ top: 200, left: 226, side: 'right', arrow: 120 });
  // Near the bottom: moved up, the arrow follows the target.
  expect(placeBeside({ top: 740, left: 10, width: 200, height: 40 }, box, view)).toEqual({ top: 544, left: 226, side: 'right', arrow: 216 });
});

test('placeBeside goes below, above or left when the right has no room, else null', () => {
  // A button in the top right corner (Publish): below it, pulled in from the right edge.
  expect(placeBeside({ top: 20, left: 1100, width: 100, height: 40 }, box, view)).toEqual({ top: 76, left: 784, side: 'bottom', arrow: 366 });
  // A wide card at the bottom: above it.
  expect(placeBeside({ top: 500, left: 300, width: 960, height: 280 }, box, view)).toEqual({ top: 244, left: 540, side: 'top', arrow: 240 });
  // A tall card on the right (the preview): to its left.
  expect(placeBeside({ top: 60, left: 760, width: 500, height: 720 }, box, view)).toEqual({ top: 300, left: 264, side: 'left', arrow: 120 });
  // Nowhere: centred.
  expect(placeBeside({ top: 10, left: 10, width: 1260, height: 780 }, box, view)).toBeNull();
});

const STEPS: TourStep[] = [
  { id: 'a', title: 'On the page', text: 'A', icon: icons.info, target: 'here' },
  { id: 'b', title: 'Not on this page', text: 'B', icon: icons.info, target: 'elsewhere' },
  { id: 'c', title: 'No target', text: 'C', icon: icons.info },
];

test('steps whose target is not on the page are left out', () => {
  const el = document.createElement('div');
  el.dataset.tour = 'here';
  document.body.append(el);
  render(<Tour open steps={STEPS} onClose={() => {}} />);
  expect(screen.getByText('Step 1 of 2')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  expect(screen.getByRole('dialog', { name: 'No target' })).toBeInTheDocument();
  el.remove();
});

function TipsPage() {
  const tips = usePageTips('test', STEPS.slice(2));
  return (
    <>
      <PageHeader title="A page" tips={tips.button} />
      {tips.tour}
    </>
  );
}

test('page tips open on the first visit only, and the button beside the title shows them again', () => {
  const first = render(<TipsPage />);
  expect(screen.getByRole('dialog', { name: 'No target' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Done' }));
  first.unmount();

  render(<TipsPage />);
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(localStorage.getItem('lianasurvey.tips.test')).toBe('seen');
  fireEvent.click(screen.getByRole('button', { name: 'Show tips for this page' }));
  expect(screen.getByRole('dialog', { name: 'No target' })).toBeInTheDocument();
});
