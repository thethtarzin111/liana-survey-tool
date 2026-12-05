import type { ReactNode } from 'react';

type Props = {
  title: string;
  description?: string;
  actions?: ReactNode;
  /** The page's "Show tips" button, beside the title. */
  tips?: ReactNode;
};

export function PageHeader({ title, description, actions, tips }: Props) {
  return (
    <header className="page-header">
      <div>
        {tips ? (
          <div className="page-title-row">
            <h1>{title}</h1>
            {tips}
          </div>
        ) : (
          <h1>{title}</h1>
        )}
        {description && <p>{description}</p>}
      </div>
      {actions}
    </header>
  );
}
