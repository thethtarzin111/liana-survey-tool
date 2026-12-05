import { icons } from '../../components/ui';

export type IntroStep = { id: string; title: string; text: string; icon: string };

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
    text: 'Go to Surveys and choose Create survey. Start from a one-tap thumbs rating, an NPS or CSAT question, or a custom survey, or pick a ready-made one from Templates.',
    icon: icons.edit,
  },
  {
    id: 'share',
    title: 'Share it',
    text: 'When the survey is ready, publish it. Paste the snippet into a LianaMailer newsletter, or share a link, a QR code or a website embed.',
    icon: icons.copy,
  },
  {
    id: 'results',
    title: 'Read the results',
    text: 'Results shows each survey’s overview, every response, and comment insights. The front page sums up your live surveys and latest answers.',
    icon: icons.chart,
  },
  {
    id: 'follow-up',
    title: 'Follow up',
    text: 'In Integrations, connect LianaAutomation to reply to answers automatically, for example to every “Not for me”. You can also export answers or send them to a webhook.',
    icon: icons.loop,
  },
  {
    id: 'help',
    title: 'Need help later?',
    text: 'You can open this tour again any time from Support, at the bottom of the sidebar.',
    icon: icons.info,
  },
];
