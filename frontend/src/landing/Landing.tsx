/** The public landing page: what SkillSync is, who it is for, and the way in.
 *
 * It renders before and without the backend - the figures in "Platform impact"
 * are the only part that asks the API, and they fall back to the demo numbers
 * with the badge saying so, rather than showing an error on the front door.
 */
import { useEffect, useRef, useState } from "react";

import { api, type Dashboard, type Lang } from "../api";
import Art from "./Art";
import { dictionaries } from "./dict";
import Dots from "./Dots";
import Header from "./Header";
import { ArrowRight, Building, CheckCircle, Search } from "./icons";
import { Button, Container, Heading, Logo } from "./ui";

type Props = {
  lang: Lang;
  setLang: (l: Lang) => void;
  textSizeLabel: string;
  cycleTextSize: () => void;
};

type Stats =
  | { state: "loading" }
  | { state: "unavailable" }
  | { state: "ready"; values: number[]; sample: boolean };

/** The figures on the front page are this installation's own, or nothing.
 *  No placeholder stands in for them: an invented number on a page that
 *  argues for evidence would be the one unchecked claim on it. */
function useStats(): Stats {
  const [stats, setStats] = useState<Stats>({ state: "loading" });
  useEffect(() => {
    let alive = true;
    api
      .get<Dashboard>("/dashboard?lang=en")
      .then((d) => {
        if (!alive) return;
        const proposed = Object.values(d.changes ?? {}).reduce((a, b) => a + b, 0);
        setStats({
          state: "ready",
          values: [
            d.vacancies.unique_employers,
            d.gaps.length,
            d.syllabus?.modules ?? 0,
            proposed,
          ],
          sample: Boolean(d.syllabus?.is_sample),
        });
      })
      .catch(() => {
        // The front door stays up without the backend; the section goes away.
        if (alive) setStats({ state: "unavailable" });
      });
    return () => {
      alive = false;
    };
  }, []);
  return stats;
}

export default function Landing({ lang, setLang, textSizeLabel, cycleTextSize }: Props) {
  const t = dictionaries[lang];
  const dialog = useRef<HTMLDialogElement>(null);
  const stats = useStats();
  const enterApp = () => {
    window.location.hash = "#/college/curriculum";
  };
  const soon = () => dialog.current?.showModal();

  const audiences = [
    { id: "colleges", data: t.colleges, variant: "solid" as const },
    { id: "companies", data: t.companies, variant: "outline" as const },
  ];

  return (
    <>
      <a
        href="#main"
        className="sr-only z-30 rounded bg-pine px-4 py-2 text-white focus:not-sr-only focus:fixed focus:left-3 focus:top-3"
      >
        {t.skip}
      </a>
      <Header
        t={t}
        lang={lang}
        setLang={setLang}
        textSizeLabel={textSizeLabel}
        cycleTextSize={cycleTextSize}
        enterApp={enterApp}
      />

      <main id="main">
        <section
          id="home"
          className="relative isolate bg-gradient-to-br from-sage/70 via-mist to-white py-16 text-center sm:py-24"
        >
          <Dots />
          <Container className="relative">
            <h1
              aria-label={`${t.hero.title1} ${t.hero.title2}`}
              className="mx-auto max-w-3xl text-3xl font-bold leading-tight tracking-tight sm:text-5xl"
            >
              {/* The letters are decoration; the accessible name above is the
                  whole sentence, so a screen reader never spells it out. */}
              <span aria-hidden="true">
                <HeroLetters text={t.hero.title1} />
                <br />
                <HeroLetters text={t.hero.title2} startOrder={t.hero.title1.length} />
              </span>
            </h1>
            <p className="hero-reveal hero-reveal-delay-1 mx-auto mt-5 max-w-2xl text-muted">
              {t.hero.text}
            </p>
            <form
              role="search"
              onSubmit={(e) => {
                e.preventDefault();
                const q = new FormData(e.currentTarget).get("q");
                window.location.hash = q ? `#/vacancies?q=${encodeURIComponent(String(q))}` : "#/vacancies";
              }}
              className="hero-reveal hero-reveal-delay-2 mx-auto mt-8 flex max-w-xl items-center gap-2 rounded-full border border-line bg-white p-1.5 pl-4 shadow-sm transition-shadow focus-within:border-gray-400 focus-within:shadow-lg"
            >
              <Search className="size-4 text-muted" />
              <input
                type="search"
                name="q"
                aria-label={t.hero.search}
                placeholder={t.hero.placeholder}
                className="min-w-0 flex-1 bg-transparent py-1.5 text-sm outline-none focus-visible:outline-none"
              />
              <Button type="submit" className="whitespace-nowrap">
                {t.nav.start}
              </Button>
            </form>
            <ul className="hero-reveal hero-reveal-delay-3 mt-5 flex flex-wrap justify-center gap-2">
              {t.hero.chips.map((chip, i) => (
                <li key={chip}>
                  <Button
                    variant="outline"
                    className="!px-4 !py-1.5 !text-xs"
                    onClick={() =>
                      i < 2
                        ? document.getElementById(i ? "companies" : "colleges")?.scrollIntoView()
                        : enterApp()
                    }
                  >
                    {chip}
                  </Button>
                </li>
              ))}
            </ul>
          </Container>
        </section>

        <section aria-label={t.partners.label} className="border-y border-line bg-mist py-5">
          <Container>
            <ul className="flex flex-wrap items-center justify-center gap-x-6 gap-y-3 text-sm font-medium text-muted lg:justify-between">
              {t.partners.names.map((n) => (
                <li key={n} className="flex items-center gap-2">
                  <Building className="size-4" />
                  {n}
                </li>
              ))}
            </ul>
          </Container>
        </section>

        <section id="about" className="py-20">
          <Container>
            <Heading title={t.evolves.title} text={t.evolves.text} />
            <ul className="grid gap-5 md:grid-cols-3">
              {t.evolves.cards.map((c, i) => (
                <li
                  key={c.title}
                  className="rounded-2xl border border-line p-3 shadow-sm transition-shadow hover:shadow-md"
                >
                  <Art kind={i} />
                  <div className="p-2 pt-4">
                    <h3 className="flex items-center justify-between gap-2 font-semibold">
                      {c.title}
                      <ArrowRight className="size-4" />
                    </h3>
                    <p className="mt-2 text-sm text-muted">{c.text}</p>
                  </div>
                </li>
              ))}
            </ul>
          </Container>
        </section>

        <section id="how" className="bg-mist py-20">
          <Container>
            <Heading title={t.how.title} text={t.how.text} />
            <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {t.how.steps.map((s, i) => (
                <li key={s.title} className="rounded-xl border border-line bg-white p-5">
                  <p className="text-xs font-semibold uppercase tracking-widest text-muted">
                    0{i + 1} · {s.tag}
                  </p>
                  <h3 className="mt-3 font-semibold">{s.title}</h3>
                  <p className="mt-2 text-sm text-muted">{s.text}</p>
                </li>
              ))}
            </ol>
          </Container>
        </section>

        <div className="py-20">
          <Container className="grid gap-5 md:grid-cols-2">
            {audiences.map(({ id, data, variant }) => (
              <section
                key={id}
                id={id}
                className="flex flex-col items-start rounded-2xl border border-line p-7 shadow-sm"
              >
                <p className="rounded-full bg-sage px-3 py-1 text-xs font-semibold uppercase tracking-wide">
                  {data.badge}
                </p>
                <h2 className="mt-4 text-2xl font-bold">{data.title}</h2>
                <p className="mt-3 text-sm text-muted">{data.text}</p>
                <ul
                  className={`my-6 grid gap-3 text-sm ${
                    id === "colleges" ? "sm:grid-cols-2 sm:gap-x-6" : ""
                  }`}
                >
                  {data.items.map((item) => (
                    <li key={item} className="flex gap-2">
                      <CheckCircle className="mt-0.5 size-4 text-pine" />
                      {item}
                    </li>
                  ))}
                </ul>
                <Button variant={variant} className="mt-auto" onClick={enterApp}>
                  {data.button}
                  <ArrowRight className="size-4" />
                </Button>
              </section>
            ))}
          </Container>
        </div>

        {stats.state !== "unavailable" && (
          <section aria-labelledby="stats-title" className="border-y border-line bg-mist py-12">
            <Container>
              <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
                <h2 id="stats-title" className="text-xl font-bold">
                  {t.stats.title}
                </h2>
                <p className="rounded-full border border-line bg-white px-3 py-1 text-xs font-medium text-muted">
                  {stats.state === "ready"
                    ? stats.sample
                      ? t.stats.badge
                      : t.stats.live
                    : t.stats.loading}
                </p>
              </div>
              <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                {t.stats.labels.map((label, i) => (
                  <div
                    key={label}
                    className="flex flex-col-reverse justify-end rounded-xl border border-line bg-white p-5"
                  >
                    <dt className="mt-1 text-sm text-muted">{label}</dt>
                    <dd className="text-3xl font-bold tabular-nums">
                      {stats.state === "ready" ? (
                        stats.values[i]
                      ) : (
                        <span aria-label={t.stats.loading}>—</span>
                      )}
                    </dd>
                  </div>
                ))}
              </dl>
            </Container>
          </section>
        )}

        <section className="py-20 text-center">
          <Container>
            <h2 className="text-2xl font-bold sm:text-3xl">{t.cta.title}</h2>
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <Button onClick={enterApp}>{t.colleges.button}</Button>
              <Button variant="outline" onClick={enterApp}>
                {t.companies.button}
              </Button>
            </div>
          </Container>
        </section>
      </main>

      <footer className="border-t border-line py-8 text-sm text-muted">
        <Container className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center gap-3 text-ink">
            <Logo />
            <span className="text-muted">{t.footer.tagline}</span>
          </div>
          <ul className="flex flex-wrap gap-x-6 gap-y-2">
            {t.footer.links.map((label, i) => {
              const href = ["#about", "#colleges", "#companies", "#how"][i];
              return (
                <li key={label}>
                  {href ? (
                    <a href={href} className="hover:text-ink">
                      {label}
                    </a>
                  ) : (
                    <button
                      type="button"
                      onClick={soon}
                      className="cursor-pointer hover:text-ink"
                    >
                      {label}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </Container>
      </footer>

      <dialog
        ref={dialog}
        aria-labelledby="soon-text"
        className="m-auto max-w-sm rounded-2xl p-6 shadow-xl backdrop:bg-ink/40"
      >
        <p id="soon-text">{t.notice.soon}</p>
        <form method="dialog" className="mt-4 text-right">
          <button className="cursor-pointer rounded-full bg-pine px-5 py-2 text-sm font-semibold text-white">
            {t.notice.close}
          </button>
        </form>
      </dialog>
    </>
  );
}

/** The title's letters, revealed from the middle of each word outwards.
 *  Taken from the design kit; purely visual, and switched off by
 *  `prefers-reduced-motion` in the stylesheet. */
function HeroLetters({ text, startOrder = 0 }: { text: string; startOrder?: number }) {
  const characters = Array.from(text);
  const order = new Array<number>(characters.length);
  let cursor = startOrder;
  let i = 0;
  while (i < characters.length) {
    if (/\s/.test(characters[i])) {
      order[i] = cursor++;
      i += 1;
      continue;
    }
    const wordStart = i;
    while (i < characters.length && !/\s/.test(characters[i])) i += 1;
    let left = wordStart + Math.floor((i - wordStart - 1) / 2);
    let right = wordStart + Math.ceil((i - wordStart - 1) / 2);
    while (left >= wordStart || right < i) {
      if (left === right) {
        order[left] = cursor++;
      } else {
        if (left >= wordStart) order[left] = cursor++;
        if (right < i) order[right] = cursor++;
      }
      left -= 1;
      right += 1;
    }
  }
  return (
    <>
      {characters.map((ch, index) => (
        <span
          key={`${ch}-${index}`}
          className="hero-letter"
          style={{ animationDelay: `${260 + order[index] * 18}ms` }}
        >
          {ch}
        </span>
      ))}
    </>
  );
}
