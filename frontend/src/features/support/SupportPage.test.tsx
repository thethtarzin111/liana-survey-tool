import { fireEvent, render, screen, within } from '@testing-library/react';
import { INTRO_STEPS } from '../onboarding/introSteps';
import { SupportPage } from './SupportPage';

afterEach(() => localStorage.clear());

test('Support lists the getting-started steps and opens the tour on request', () => {
  // Already seen on the front page: Support still opens it.
  localStorage.setItem('lianasurvey.introTour', 'seen');
  render(<SupportPage />);
  const guide = screen.getByRole('region', { name: 'Getting started' });
  expect(within(guide).getAllByRole('listitem')).toHaveLength(INTRO_STEPS.length);
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

  fireEvent.click(within(guide).getByRole('button', { name: 'Open the tour' }));
  expect(screen.getByRole('dialog', { name: INTRO_STEPS[0].title })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Close the tour' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});
