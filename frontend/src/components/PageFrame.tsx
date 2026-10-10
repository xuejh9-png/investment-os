/**
 * Page frame: consistent eyebrow / title / description / demo marker, and the
 * 1200–1320px content ceiling from the UI Constitution so超宽窗口 does not stretch copy.
 */

import type { ReactNode } from "react";
import { cn } from "../lib/cn";
import { DataSourceBadge } from "./ui";

export function PageFrame({
  eyebrow,
  title,
  description,
  actions,
  children,
  className,
}: {
  eyebrow: string;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("mx-auto w-full max-w-content px-8 py-6 max-[900px]:px-5", className)}>
      <div className="mb-4 flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <span className="text-2xs font-semibold uppercase tracking-[0.07em] text-text-muted">{eyebrow}</span>
            <DataSourceBadge />
          </div>
          <h1 className="text-2xl font-semibold tracking-[-0.02em] text-text">{title}</h1>
          {description ? <p className="mt-1 max-w-[760px] text-base text-text-secondary">{description}</p> : null}
        </div>
        {actions ? <div className="shrink-0 pt-4">{actions}</div> : null}
      </div>
      {children}
    </div>
  );
}
