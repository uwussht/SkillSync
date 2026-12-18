/** Routing between the public landing page and the methodist's workspace, plus
 *  the workspace shell: navigation, language, text size, accessibility controls.
 *
 *  `#` (or any landing anchor such as `#about`) shows the landing page.
 *  `#/<screen>` shows the workspace. The language and the text size are chosen
 *  once and apply to both, so entering the app keeps what the visitor picked.
 */
import { useEffect, useState } from "react";

import { api, type Dashboard, type Lang } from "./api";
import { LANGUAGE_NAMES, useI18n } from "./i18n";
import DashboardScreen from "./screens/Dashboard";
import GapsScreen from "./screens/Gaps";
import ReviewScreen from "./screens/Review";
import StabilityScreen from "./screens/Stability";
import SyllabusScreen from "./screens/Syllabus";
import TeachersScreen from "./screens/Teachers";
import VacanciesScreen from "./screens/Vacancies";
import VersionsScreen from "./screens/Versions";
import WorkflowScreen, { STEP_COUNT } from "./screens/Workflow";
import Landing from "./landing/Landing";
import Portal from "./portal/app/Portal";
import { Badge, Loading, useAsync } from "./ui";

const SCREENS = [
  { id: "dashboard", labelKey: "nav.dashboard", Component: DashboardScreen },
  { id: "workflow", labelKey: "nav.workflow", Component: null },
  { id: "syllabus", labelKey: "nav.syllabus", Component: SyllabusScreen },
  { id: "vacancies", labelKey: "nav.vacancies", Component: VacanciesScreen },
  { id: "gaps", labelKey: "nav.gaps", Component: GapsScreen },
  { id: "review", labelKey: "nav.review", Component: ReviewScreen },
  { id: "stability", labelKey: "nav.stability", Component: StabilityScreen },
  { id: "teachers", labelKey: "nav.teachers", Component: TeachersScreen },
  { id: "versions", labelKey: "nav.versions", Component: VersionsScreen },
] as const;

type ScreenId = (typeof SCREENS)[number]["id"];

/** The bar carries the three places a methodist starts from. Everything else
 *  is a step of the syllabus flow, reached with the arrows inside it, so it is
 *  not a destination of its own -- though its URL still works. */
const NAV: { id: ScreenId; labelKey: string; covers: ScreenId[] }[] = [
  { id: "vacancies", labelKey: "nav.vacancies", covers: ["vacancies"] },
  { id: "workflow", labelKey: "nav.syllabus", covers: ["workflow", "syllabus", "gaps", "review", "stability", "dashboard", "teachers"] },
  { id: "versions", labelKey: "nav.versions", covers: ["versions"] },
];

const TEXT_SIZES = ["normal", "large", "xlarge"] as const;

/** Route prefixes the uploaded design owns. */
const PORTAL_AREAS = ["college", "company", "login", "register"] as const;

/** `null` means "show the landing page": the hash is empty or a page anchor.
 *  `#/workflow-<n>` and the college workflow alias are the guided eight-step
 *  flow; they are routes rather than screen ids so the step survives reloads. */
type Route = { screen: ScreenId; step?: number } | null;

function useHashRoute(): [Route, (id: ScreenId) => void] {
  const read = (): Route => {
    const hash = window.location.hash;
    if (!hash.startsWith("#/")) return null;
    const path = hash.slice(2).split("?")[0];
    const wf = /^(?:college\/)?workflow-(\d+)$/.exec(path);
    if (wf) {
      const step = Math.min(STEP_COUNT, Math.max(1, Number(wf[1])));
      return { screen: "workflow", step };
    }
    const id = path as ScreenId;
    return { screen: SCREENS.some((s) => s.id === id) ? id : "dashboard" };
  };
  const [screen, setScreen] = useState<Route>(read);
  useEffect(() => {
    const onChange = () => setScreen(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const navigate = (id: ScreenId) => {
    window.location.hash = id === "workflow" ? "#/workflow-1" : `#/${id}`;
    setScreen(id === "workflow" ? { screen: id, step: 1 } : { screen: id });
  };
  return [screen, navigate];
}

export default function App() {
  const { t, lang, setLang, ready } = useI18n();
  const [route, navigate] = useHashRoute();
  const screen = route?.screen ?? null;
  // The uploaded design lives under its own routes, so it can be opened and
  // worked on without disturbing the screens that run on the API.
  const [portalRoute, setPortalRoute] = useState(() => window.location.hash);
  useEffect(() => {
    const onChange = () => setPortalRoute(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const [textSize, setTextSize] = useState<(typeof TEXT_SIZES)[number]>(
    () => (localStorage.getItem("skillsync.textsize") as "normal") ?? "normal",
  );

  useEffect(() => {
    document.documentElement.dataset.textsize = textSize;
    localStorage.setItem("skillsync.textsize", textSize);
  }, [textSize]);

  const cycleTextSize = () => {
    const next = (TEXT_SIZES.indexOf(textSize) + 1) % TEXT_SIZES.length;
    setTextSize(TEXT_SIZES[next]);
  };

  const onLanding = screen === null;
  const dash = useAsync<Dashboard>(
    () => api.get<Dashboard>(`/dashboard?lang=${lang}`),
    [lang, onLanding],
    { skip: onLanding },
  );

  if (onLanding) {
    return (
      <Landing
        lang={lang}
        setLang={setLang}
        textSizeLabel={textSize}
        cycleTextSize={cycleTextSize}
      />
    );
  }

  const syllabusId = dash.data?.syllabus?.id ?? null;
  const Current = SCREENS.find((s) => s.id === screen)?.Component;

  if (!ready) return <Loading />;

  const isGuidedCollegeWorkflow = /^#\/college\/workflow-\d+$/.test(portalRoute);
  if (
    PORTAL_AREAS.some((a) => portalRoute.startsWith(`#/${a}`)) &&
    !isGuidedCollegeWorkflow
  ) {
    return (
      <Portal
        route={portalRoute.slice(1)}
        lang={lang}
        setLang={setLang}
        size={TEXT_SIZES.indexOf(textSize)}
        setSize={(n) => setTextSize(TEXT_SIZES[Math.min(TEXT_SIZES.length - 1, Math.max(0, n))])}
      />
    );
  }

  return (
    <div className="min-h-screen">
      <a className="skip-link" href="#main">
        {t("nav.dashboard", "Skip to content")}
      </a>

      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 py-3">
          <div className="mr-auto">
            <h1 className="text-lg font-semibold tracking-tight text-ink">
              {/* the logo from the design, linking back to the landing page */}
              <a href="#home" className="flex items-center">
                <img
                  src="/skillsync-logo.png"
                  alt={t("app.name", "SkillSync")}
                  className="h-10 w-auto"
                />
              </a>
            </h1>
            <p className="text-xs text-ink-soft">{t("app.tagline")}</p>
          </div>

          {dash.data?.ai.demo_mode && <Badge tone="brand" icon="◆">DEMO_MODE</Badge>}

          <div className="flex items-center gap-1" role="group" aria-label={t("common.text_size")}>
            <span className="label mr-1">{t("common.text_size", "Text size")}</span>
            {TEXT_SIZES.map((size, i) => (
              <button
                key={size}
                type="button"
                onClick={() => setTextSize(size)}
                aria-pressed={textSize === size}
                className={`btn px-2 py-1 ${textSize === size ? "btn-primary" : ""}`}
                title={size}
              >
                <span style={{ fontSize: `${0.75 + i * 0.15}rem` }}>A</span>
              </button>
            ))}
          </div>

          <label className="flex items-center gap-2">
            <span className="label">{t("common.language", "Language")}</span>
            <select
              className="input w-auto py-1"
              value={lang}
              onChange={(e) => setLang(e.target.value as Lang)}
            >
              {(Object.keys(LANGUAGE_NAMES) as Lang[]).map((l) => (
                <option key={l} value={l}>
                  {LANGUAGE_NAMES[l]}
                </option>
              ))}
            </select>
          </label>
        </div>

        <nav aria-label={t("nav.dashboard", "Sections")} className="mx-auto max-w-7xl px-2">
          <ul className="flex flex-wrap gap-1 pb-2">
            {NAV.map((s) => {
              const active = screen !== null && s.covers.includes(screen);
              return (
                <li key={s.id}>
                  <button
                    type="button"
                    onClick={() => navigate(s.id)}
                    aria-current={active ? "page" : undefined}
                    className={`rounded-md px-3 py-2 text-sm font-medium transition ${
                      active
                        ? "bg-brand text-white"
                        : "text-ink-soft hover:bg-paper hover:text-ink"
                    }`}
                  >
                    {t(s.labelKey)}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>
      </header>

      <div className="border-b border-brand/20 bg-brand-light/60">
        <p className="mx-auto max-w-7xl px-4 py-2 text-xs text-brand-dark">
          ⓘ {t("app.ai_suggests")}
        </p>
      </div>

      <main id="main" className="mx-auto max-w-7xl px-4 py-6">
        {route?.screen === "workflow" ? (
          <WorkflowScreen
            step={route.step ?? 1}
            syllabusId={syllabusId}
            dashboard={dash.data}
            reloadDashboard={dash.reload}
          />
        ) : (
          Current && (
            <Current syllabusId={syllabusId} dashboard={dash.data} reloadDashboard={dash.reload} />
          )
        )}
      </main>
    </div>
  );
}

export interface ScreenProps {
  syllabusId: number | null;
  dashboard?: Dashboard;
  reloadDashboard: () => void;
}
