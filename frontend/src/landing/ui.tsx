/** Landing-page primitives: the pill button, the page container, section heads. */
import type { ButtonHTMLAttributes, ReactNode } from "react";

export function Button({
  variant = "solid",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "solid" | "outline" }) {
  const look =
    variant === "solid"
      ? "bg-pine text-white hover:bg-pine-dark"
      : "border border-line bg-white text-ink hover:border-pine";
  return (
    <button
      type="button"
      className={`inline-flex cursor-pointer items-center justify-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold transition-colors ${look} ${className}`}
      {...props}
    />
  );
}

export function Heading({ title, text }: { title: string; text: string }) {
  return (
    <div className="mx-auto mb-10 max-w-2xl text-center">
      <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h2>
      <p className="mt-3 text-muted">{text}</p>
    </div>
  );
}

export function Container({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={`mx-auto w-full max-w-6xl px-5 ${className}`}>{children}</div>;
}

export function Logo() {
  return (
    <a href="#home" className="flex shrink-0 items-center" aria-label="SkillSync">
      <img
        src="/skillsync-logo.png"
        alt="SkillSync"
        className="h-10 w-auto max-w-[220px] object-contain sm:h-12"
      />
    </a>
  );
}
