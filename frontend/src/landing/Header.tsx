/** Landing-page header: anchors to the sections, language, text size, and the
 *  way into the methodist's workspace. */
import { useState } from "react";

import type { Lang } from "../api";
import type { Dict } from "./dict";
import { LANGUAGE_CODES } from "./dict";
import { Close, Menu } from "./icons";
import { Button, Container, Logo } from "./ui";

type Props = {
  t: Dict;
  lang: Lang;
  setLang: (l: Lang) => void;
  textSizeLabel: string;
  cycleTextSize: () => void;
  enterApp: () => void;
};

export default function Header({
  t,
  lang,
  setLang,
  textSizeLabel,
  cycleTextSize,
  enterApp,
}: Props) {
  const [open, setOpen] = useState(false);
  const links: [string, string][] = [
    ["#home", t.nav.home],
    ["#about", t.nav.about],
    ["#how", t.nav.how],
    ["#colleges", t.nav.colleges],
    ["#companies", t.nav.companies],
  ];

  return (
    <header className="sticky top-0 z-20 border-b border-line bg-white/95 backdrop-blur">
      <Container className="flex h-16 max-w-7xl items-center justify-between gap-3">
        <Logo />
        <nav aria-label={t.nav.home} className="hidden gap-5 text-sm text-muted xl:flex">
          {links.map(([href, label]) => (
            <a key={href} href={href} className="whitespace-nowrap hover:text-ink">
              {label}
            </a>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          <div
            role="group"
            aria-label={t.nav.language}
            className="flex rounded-full border border-line p-0.5 text-xs font-semibold"
          >
            {LANGUAGE_CODES.map((l) => (
              <button
                key={l.code}
                type="button"
                aria-pressed={lang === l.code}
                onClick={() => setLang(l.code)}
                className={`cursor-pointer rounded-full px-2 py-1 ${
                  lang === l.code ? "bg-pine text-white underline" : "text-muted"
                }`}
              >
                {l.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            aria-label={`${t.nav.textSize}: ${textSizeLabel}`}
            title={t.nav.textSize}
            onClick={cycleTextSize}
            className="hidden cursor-pointer rounded-full border border-line px-3 py-1 text-sm font-semibold sm:block"
          >
            A<span className="text-base">A</span>
          </button>
          <button
            type="button"
            onClick={enterApp}
            className="hidden cursor-pointer whitespace-nowrap px-2 text-sm font-medium lg:block"
          >
            {t.nav.signIn}
          </button>
          <span className="hidden sm:block">
            <Button className="whitespace-nowrap" onClick={enterApp}>
              {t.nav.start}
            </Button>
          </span>
          <button
            type="button"
            className="cursor-pointer p-1 xl:hidden"
            aria-label={t.nav.menu}
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? <Close className="size-6" /> : <Menu className="size-6" />}
          </button>
        </div>
      </Container>
      {open && (
        <nav className="border-t border-line bg-white px-5 py-3 xl:hidden">
          {links.map(([href, label]) => (
            <a key={href} href={href} onClick={() => setOpen(false)} className="block py-2">
              {label}
            </a>
          ))}
          <button
            type="button"
            onClick={enterApp}
            className="block cursor-pointer py-2 font-semibold"
          >
            {t.nav.signIn}
          </button>
        </nav>
      )}
    </header>
  );
}
