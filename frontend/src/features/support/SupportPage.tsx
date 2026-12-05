import { useState } from 'react';
import { PageHeader } from '../../components/PageHeader';
import { Button, Card, CardBody, CardHeader } from '../../components/ui';
import { IntroTour } from '../onboarding/IntroTour';
import type { TourStep } from '../onboarding/Tour';
import { INTRO_STEPS } from '../onboarding/introSteps';
import { CREATE_TIPS, EDITOR_TIPS, LIVE_TIPS } from '../onboarding/pageTips';
import '../onboarding/onboarding.css';

const PAGE_TIPS: { title: string; steps: TourStep[] }[] = [
  { title: 'When you create a survey', steps: CREATE_TIPS },
  { title: 'In the editor', steps: EDITOR_TIPS },
  { title: 'When it’s live', steps: LIVE_TIPS },
];

function StepList({ steps }: { steps: TourStep[] }) {
  return (
    <ol className="support-steps">
      {steps.map((step) => (
        <li key={step.id}>
          <strong>{step.title}</strong>
          <p>{step.text}</p>
        </li>
      ))}
    </ol>
  );
}

export function SupportPage() {
  const [tourOpen, setTourOpen] = useState(false);
  return (
    <div className="support-page">
      <PageHeader title="Support" description="Help articles and contact to customer support." />
      <Card aria-labelledby="getting-started-guide-title">
        <CardHeader id="getting-started-guide-title" title="Getting started" />
        <CardBody>
          <StepList steps={INTRO_STEPS} />
          <div className="support-tour-actions">
            <Button variant="primary" onClick={() => setTourOpen(true)}>
              Open the tour
            </Button>
          </div>
        </CardBody>
      </Card>
      <Card aria-labelledby="create-and-share-title">
        <CardHeader id="create-and-share-title" title="Creating and sharing a survey" />
        <CardBody>
          <p className="support-note">
            These tips show the first time you open each page. To see them again, use the ⓘ button next to the
            page title.
          </p>
          {PAGE_TIPS.map(({ title, steps }) => (
            <section key={title} className="support-tips" aria-label={title}>
              <h3>{title}</h3>
              <StepList steps={steps} />
            </section>
          ))}
        </CardBody>
      </Card>
      <IntroTour open={tourOpen} onClose={() => setTourOpen(false)} />
    </div>
  );
}
