import { FirstVisitTour as FirstVisit, Tour } from './Tour';
import { INTRO_STEPS } from './introSteps';

const STORAGE_KEY = 'lianasurvey.introTour';

/** The getting-started tour of the whole app (Support opens it). */
export function IntroTour({ open, onClose }: { open: boolean; onClose: () => void }) {
  return <Tour open={open} onClose={onClose} steps={INTRO_STEPS} />;
}

/** Opens the getting-started tour on the first visit to the front page. */
export function FirstVisitTour() {
  return <FirstVisit storageKey={STORAGE_KEY} steps={INTRO_STEPS} />;
}
