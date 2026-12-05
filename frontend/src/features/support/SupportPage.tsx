import { useState } from 'react';
import { PageHeader } from '../../components/PageHeader';
import { Button, Card, CardBody, CardHeader } from '../../components/ui';
import { IntroTour } from '../onboarding/IntroTour';
import { INTRO_STEPS } from '../onboarding/introSteps';
import '../onboarding/onboarding.css';

export function SupportPage() {
  const [tourOpen, setTourOpen] = useState(false);
  return (
    <>
      <PageHeader title="Support" description="Help articles and contact to customer support." />
      <Card aria-labelledby="getting-started-guide-title">
        <CardHeader id="getting-started-guide-title" title="Getting started" />
        <CardBody>
          <ol className="support-steps">
            {INTRO_STEPS.map((step) => (
              <li key={step.id}>
                <strong>{step.title}</strong>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
          <div className="support-tour-actions">
            <Button variant="primary" onClick={() => setTourOpen(true)}>
              Open the tour
            </Button>
          </div>
        </CardBody>
      </Card>
      <IntroTour open={tourOpen} onClose={() => setTourOpen(false)} />
    </>
  );
}
