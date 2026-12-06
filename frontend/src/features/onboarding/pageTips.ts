import { icons } from '../../components/ui';
import type { TourStep } from './Tour';

// Tips for the pages of creating and sharing a survey. Each page shows its own the first time it
// opens; the ⓘ next to the page title shows them again. Support lists them all.

/** Create survey (/surveys/new). */
export const CREATE_TIPS: TourStep[] = [
  {
    id: 'quick',
    title: 'Pick what you want to find out',
    text: 'Thumbs, NPS and CSAT each start from a ready-made template you can change. Their scales are standard, so results stay comparable over time.',
    icon: icons.star,
    target: 'type-thumbs',
  },
  {
    id: 'scratch',
    title: 'Or start from scratch',
    text: 'Write your own questions. A draft is saved right away, so you can come back to it later.',
    icon: icons.edit,
    target: 'type-custom',
  },
  {
    id: 'templates',
    title: 'All templates in one place',
    text: 'Templates has every ready-made survey, including ones you saved yourself.',
    icon: icons.list,
    target: '/templates',
  },
];

/** The survey editor (/surveys/:id). */
export const EDITOR_TIPS: TourStep[] = [
  {
    id: 'settings',
    title: 'Write your survey',
    text: 'The name is only for you. Readers see the title, the description, the question and the answers, and the thank-you message after answering.',
    icon: icons.edit,
    target: 'edit-settings',
  },
  {
    id: 'preview',
    title: 'See it as readers will',
    text: 'The preview updates as you type. Switch between its screens to check each page readers see.',
    icon: icons.message,
    target: 'preview',
  },
  {
    id: 'save',
    title: 'Save as you go',
    text: 'Save as draft keeps your changes. Nothing is sent to anyone until you publish.',
    icon: icons.check,
    target: 'save',
  },
  {
    id: 'publish',
    title: 'Publish when it’s ready',
    text: 'Publish makes the survey live. Then you get the newsletter snippet, the link and the QR code to share it.',
    icon: icons.copy,
    target: 'publish',
  },
];

/** The live survey's sharing page (/surveys/:id/live). */
export const LIVE_TIPS: TourStep[] = [
  {
    id: 'snippet',
    title: 'Put it in your newsletter',
    text: 'Choose the campaign and segment tags, then Copy snippet and paste it into your LianaMailer email. Readers answer with one tap.',
    icon: icons.message,
    target: 'copy-snippet',
  },
  {
    id: 'link',
    title: 'Share the link or QR code',
    text: 'Copy link to share the survey anywhere, or download the QR code for print and events.',
    icon: icons.copy,
    target: 'share-link',
  },
  {
    id: 'settings',
    title: 'Change how it runs',
    text: 'Survey settings has the close date, a response limit, the survey language and email notifications of new responses.',
    icon: icons.edit,
    target: 'survey-settings',
  },
  {
    id: 'results',
    title: 'Watch the answers come in',
    text: 'Answers show up in Results as soon as readers respond.',
    icon: icons.chart,
    target: '/results',
  },
];
