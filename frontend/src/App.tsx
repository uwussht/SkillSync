/** Application shell: navigation, language, text size, accessibility controls. */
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
import { Badge, Loading, useAsync } from "./ui";

const SCREENS = [
  { id: "dashboard", labelKey: "nav.dashboard", Component: DashboardScreen },
  { id: "syllabus", labelKey: "nav.syllabus", Component: SyllabusScreen },
  { id: "vacancies", labelKey: "nav.vacancies", Component: VacanciesScreen },
  { id: "gaps", labelKey: "nav.gaps", Component: GapsScreen },
  { id: "review", labelKey: "nav.review", Component: ReviewScreen },
  { id: "stability", labelKey: "nav.stability", Component: StabilityScreen },
  { id: "teachers", labelKey: "nav.teachers", Component: TeachersScreen },
  { id: "versions", labelKey: "nav.versions", Component: VersionsScreen },
] as const;

type ScreenId = (typeof SCREENS)[number]["id"];

const TEXT_SIZES = ["normal", "large", "xlarge"] as const;

function useHashRoute(): [ScreenId, (id: ScreenId) => void] {
  const read = (): ScreenId => {
    const id = window.location.hash.replace("#/", "") as ScreenId;
    return SCREENS.some((s) => s.id === id) ? id : "dashboard";
  };
  const [screen, setScreen] = useState<ScreenId>(read);
  useEffect(() => {
    const onChange = () => setScreen(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const navigate = (id: ScreenId) => {
    window.location.hash = `#/${id}`;
    setScreen(id);
  };
  return [screen, navigate];
}

export default function App() {
  const { t, lang, setLang, ready } = useI18n();
  const [screen, navigate] = useHashRoute();
  const [textSize, setTextSize] = useState<(typeof TEXT_SIZES)[number]>(
    () => (localStorage.getItem("skillsync.textsize") as "normal") ?? "normal",
  );

  useEffect(() => {
    document.documentElement.dataset.textsize = textSize;
    localStorage.setItem("skillsync.textsize", textSize);
  }, [textSize]);

  const dash = useAsync<Dashboard>(() => api.get<Dashboard>(`/dashboard?lang=${lang}`), [lang]);
  const syllabusId = dash.data?.syllabus?.id ?? null;
  const Current = SCREENS.find((s) => s.id === screen)!.Component;

  if (!ready) return <Loading />;

  return (
    <div className="min-h-screen">
      <a className="skip-link" href="#main">
        {t("nav.dashboard", "Skip to content")}
      </a>

      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 py-3">
          <div className="mr-auto">
            <h1 className="text-lg font-semibold tracking-tight text-ink">
              {t("app.name", "SkillSync")}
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
            {SCREENS.map((s) => {
              const active = s.id === screen;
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
        <Current syllabusId={syllabusId} dashboard={dash.data} reloadDashboard={dash.reload} />
      </main>
    </div>
  );
}

export interface ScreenProps {
  syllabusId: number | null;
  dashboard?: Dashboard;
  reloadDashboard: () => void;
}
