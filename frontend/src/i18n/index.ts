import en from './en.json'
import ru from './ru.json'
import kk from './kk.json'

export type Dict = typeof en
export type Lang = 'en' | 'ru' | 'kk'
export const dictionaries: Record<Lang, Dict> = { en, ru, kk }
export const languages: { code: Lang; label: string }[] = [
  { code: 'en', label: 'EN' },
  { code: 'ru', label: 'RU' },
  { code: 'kk', label: 'KZ' },
]
