import { icons } from '../../components/ui';

export type IntroStep = {
  id: string;
  title: string;
  text: string;
  icon: string;
  /** The data-tour value of the element the step points at (the sidebar's). None: centred. */
  target?: string;
};

/** The getting-started tour: shown once on the front page, and any time from Support. */
export const INTRO_STEPS: IntroStep[] = [
  {
    id: 'welcome',
    title: 'Welcome to LianaSurvey',
    text: 'Ask your readers what they think, see the answers as they come in, and follow up on them. This short tour shows where everything is.',
    icon: icons.message,
  },
  {
    id: 'create',
    title: 'Create a survey',
    text: 'Every survey starts with Create survey. Choose a one-tap thumbs rating, an NPS or CSAT question, or build a custom survey.',
    icon: icons.edit,
    target: 'create-survey',
  },
  {
    id: 'templates',
    title: 'Or start from a template',
    text: 'Templates has ready-made surveys for common questions. Pick one and change it as you like.',
    icon: icons.list,
    target: '/templates',
  },
  {
    id: 'share',
    title: 'Share it',
    text: 'When the survey is ready, publish it. Paste the snippet into a LianaMailer newsletter, or share a link, a QR code or a website embed. Integrations has the setup for each.',
    icon: icons.copy,
    target: '/integrations',
  },
  {
    id: 'results',
    title: 'Read the results',
    text: 'Results shows each survey’s overview, every response, and comment insights. The front page sums up your live surveys and latest answers.',
    icon: icons.chart,
    target: '/results',
  },
  {
    id: 'follow-up',
    title: 'Follow up',
    text: 'Connect LianaAutomation in Integrations to reply to answers automatically, for example to every “Not for me”. You can also export answers or send them to a webhook.',
    icon: icons.loop,
    target: '/integrations',
  },
  {
    id: 'help',
    title: 'Need help later?',
    text: 'You can open this tour again any time from Support.',
    icon: icons.info,
    target: '/support',
  },
];
