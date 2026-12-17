/** Texts for the public landing page.
 *
 * These live in the frontend, not in the backend i18n files the app screens use.
 * The landing page is the product's front door: it has to render before (and
 * without) any API call, so its words cannot depend on the backend being up.
 */
import type { Lang } from "../api";

import en from "./dict/en.json";
import kk from "./dict/kk.json";
import ru from "./dict/ru.json";

export type Dict = typeof en;

export const dictionaries: Record<Lang, Dict> = { en, ru, kk };

export const LANGUAGE_CODES: { code: Lang; label: string }[] = [
  { code: "en", label: "EN" },
  { code: "ru", label: "RU" },
  { code: "kk", label: "KZ" },
];
