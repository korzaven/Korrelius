// i18n: in HTML use data-t="key" and data-t-attr="attr:key,…"; in code use t()
import en from '../i18n/en.js';
import ja from '../i18n/ja.js';
import fr from '../i18n/fr.js';
import { save, saved } from './dom.js';

const TABLES = { en, ja, fr };
export const LANGS = [['en', 'EN', 'English'], ['ja', '日', '日本語'], ['fr', 'FR', 'Français']];

function detect() {
  if (TABLES[saved('lang')]) return saved('lang');
  for (const code of navigator.languages) {
    if (/^ja/i.test(code)) return 'ja';
    if (/^fr/i.test(code)) return 'fr';
    if (/^en/i.test(code)) return 'en';
  }
  return 'en';
}

export let lang = detect();

export function t(key, vars) {
  const text = TABLES[lang][key] ?? en[key] ?? key;
  return vars ? text.replace(/\{(\w+)\}/g, (m, k) => vars[k] ?? m) : text;
}
export const spaced = code => code === 'en' || code === 'fr';      // languages that put spaces between sentences
export const has = key => key in TABLES[lang];

// don't repaint when neither the inputs nor the language changed, so an open dropdown isn't interrupted and keyboard focus isn't lost
export function memo(draw) {
  let last;
  return (...deps) => {
    const key = JSON.stringify([lang, deps]);
    if (key !== last) { last = key; draw(...deps); }
  };
}

export function setLang(code) {
  lang = code;
  save('lang', code);
  applyStatic();
}

export function applyStatic() {
  document.documentElement.lang = lang;
  for (const e of document.querySelectorAll('[data-t]')) e.textContent = t(e.dataset.t);
  for (const e of document.querySelectorAll('[data-t-attr]')) {
    for (const pair of e.dataset.tAttr.split(',')) {
      const [attr, key] = pair.split(':');
      e.setAttribute(attr, t(key));
    }
  }
}
