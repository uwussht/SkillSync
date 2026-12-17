/** Shared presentational pieces.
 *
 * Accessibility rules applied throughout:
 * - meaning is never carried by colour alone; every coloured element also
 *   carries a text label or an icon-with-label,
 * - interactive elements are real buttons/links and reachable by keyboard,
 * - status regions announce themselves to screen readers.
 */
import { useEffect, useState, type ReactNode } from "react";

import { ApiError } from "./api";
import { useI18n } from "./i18n";

export function Card({
  title,
  action,
  children,
  className = "",
}: {
  title?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`card p-4 ${className}`}>
      {(title || action) && (
        <header className="mb-3 flex items-start justify-between gap-3">
          {typeof title === "string" ? (
            <h2 className="text-sm font-semibold text-ink">{title}</h2>
          ) : (
            title
          )}
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

const TONES = {
  neutral: "border-line bg-paper text-ink-soft",
  brand: "border-brand bg-brand-light text-brand-dark",
  good: "border-good bg-good-light text-good",
  warn: "border-warn bg-warn-light text-warn",
  bad: "border-bad bg-bad-light text-bad",
} as const;

export type Tone = keyof typeof TONES;

/** A label always carries its own text - never colour alone. */
export function Badge({
  tone = "neutral",
  children,
  icon,
}: {
  tone?: Tone;
  children: ReactNode;
  icon?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs font-medium ${TONES[tone]}`}
    >
      {icon && <span aria-hidden="true">{icon}</span>}
      {children}
    </span>
  );
}

export function Loading({ label }: { label?: string }) {
  const { t } = useI18n();
  return (
    <div role="status" aria-live="polite" className="flex items-center gap-2 p-6 text-sm text-ink-soft">
      <span
        aria-hidden="true"
        className="h-4 w-4 animate-spin rounded-full border-2 border-line border-t-brand"
      />
      {label ?? t("common.loading", "Loading…")}
    </div>
  );
}

export function Empty({ children }: { children?: ReactNode }) {
  const { t } = useI18n();
  return (
    <p className="rounded-md border border-dashed border-line p-6 text-center text-sm text-ink-soft">
      {children ?? t("common.empty", "Nothing here yet")}
    </p>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useI18n();
  const message =
    error instanceof ApiError
      ? `${error.status}: ${error.message}`
      : error instanceof Error
        ? error.message
        : String(error);
  return (
    <div role="alert" className="rounded-md border border-bad bg-bad-light p-4 text-sm text-bad">
      <p className="font-semibold">⚠ {t("common.error", "Something went wrong")}</p>
      <p className="mt-1 break-words">{message}</p>
      {onRetry && (
        <button type="button" className="btn mt-3 bg-white" onClick={onRetry}>
          {t("common.retry", "Try again")}
        </button>
      )}
    </div>
  );
}

/** Loading / error / empty states in one place. */
export function Async<T>({
  state,
  children,
  onRetry,
  isEmpty,
}: {
  state: AsyncState<T>;
  children: (data: T) => ReactNode;
  onRetry?: () => void;
  isEmpty?: (data: T) => boolean;
}) {
  if (state.loading) return <Loading />;
  if (state.error) return <ErrorBox error={state.error} onRetry={onRetry} />;
  if (state.data === undefined) return <Empty />;
  if (isEmpty?.(state.data)) return <Empty />;
  return <>{children(state.data)}</>;
}

export interface AsyncState<T> {
  data?: T;
  loading: boolean;
  error?: unknown;
}

export function useAsync<T>(
  fn: () => Promise<T>,
  deps: unknown[],
  options: { skip?: boolean } = {},
): AsyncState<T> & { reload: () => void } {
  const [state, setState] = useState<AsyncState<T>>({ loading: true });
  const [nonce, setNonce] = useState(0);
  const { skip = false } = options;

  useEffect(() => {
    if (skip) return;
    let alive = true;
    setState((s) => ({ ...s, loading: true, error: undefined }));
    fn()
      .then((data) => alive && setState({ data, loading: false }))
      .catch((error) => alive && setState({ loading: false, error }));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce, skip]);

  return { ...state, reload: () => setNonce((n) => n + 1) };
}

/** A score with its own numeric label and an accessible meter. */
export function ScoreBar({
  value,
  max = 100,
  tone = "brand",
  label,
  caption,
}: {
  value: number;
  max?: number;
  tone?: Tone;
  label: string;
  caption?: string;
}) {
  const pct = max ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
  const fill = {
    brand: "bg-brand",
    good: "bg-good",
    warn: "bg-warn",
    bad: "bg-bad",
    neutral: "bg-ink-faint",
  }[tone];
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <span className="label">{label}</span>
        <span className="text-sm font-semibold tabular-nums text-ink">
          {value}
          {max === 100 ? "%" : ` / ${max}`}
        </span>
      </div>
      <div
        role="meter"
        aria-valuenow={value}
        aria-valuemin={0}
        aria-valuemax={max}
        aria-label={label}
        className="mt-1 h-2 w-full overflow-hidden rounded-full bg-line"
      >
        <div className={`h-full ${fill}`} style={{ width: `${pct}%` }} />
      </div>
      {caption && <p className="mt-1 text-xs text-ink-soft">{caption}</p>}
    </div>
  );
}

export function SampleTag() {
  const { t } = useI18n();
  return <Badge tone="warn" icon="◆">{t("app.sample_data", "sample data")}</Badge>;
}

export function confidenceTone(label: string): Tone {
  return label === "high" ? "good" : label === "medium" ? "warn" : "bad";
}
