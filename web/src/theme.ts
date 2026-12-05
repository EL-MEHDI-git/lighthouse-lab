import { useState } from 'react';

export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'lighthouse-theme';

// index.html sets the first theme before React renders (saved choice, else the system's).
function currentTheme(): Theme {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(currentTheme);

  function toggle() {
    const next: Theme = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Private browsing: the theme still applies for this visit.
    }
    setTheme(next);
  }

  return [theme, toggle] as const;
}
