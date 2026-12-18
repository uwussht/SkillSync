/** Interface language (kk / ru / en) loaded from the backend i18n files. */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { api, type Lang as ApiLang } from "./api";

export type Lang = ApiLang;
export type Dict = Record<string, Record<string, string>>;

interface I18nValue {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: string, fallback?: string) => string;
  ready: boolean;
}

const I18nContext = createContext<I18nValue | null>(null);
const LANGS: Lang[] = ["kk", "ru", "en"];
export const languages: { code: Lang; label: string }[] = [
  { code: "kk", label: "KZ" },
  { code: "ru", label: "RU" },
  { code: "en", label: "EN" },
];
const STORAGE_KEY = "skillsync.lang";

export const LANGUAGE_NAMES: Record<Lang, string> = {
  kk: "Қазақша",
  ru: "Русский",
  en: "English",
};

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const stored = localStorage.getItem(STORAGE_KEY) as Lang | null;
    return stored && LANGS.includes(stored) ? stored : "ru";
  });
  const [dict, setDict] = useState<Dict>({});
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let alive = true;
    setReady(false);
    api
      .get<Dict>(`/i18n/${lang}`)
      .then((d) => {
        if (alive) {
          setDict(d);
          setReady(true);
        }
      })
      .catch(() => alive && setReady(true));
    document.documentElement.lang = lang;
    return () => {
      alive = false;
    };
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    localStorage.setItem(STORAGE_KEY, l);
    setLangState(l);
  }, []);

  const t = useCallback(
    (key: string, fallback?: string) => {
      const [group, name] = key.split(".");
      return dict[group]?.[name] ?? fallback ?? key;
    },
    [dict],
  );

  const value = useMemo(() => ({ lang, setLang, t, ready }), [lang, setLang, t, ready]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside I18nProvider");
  return ctx;
}
