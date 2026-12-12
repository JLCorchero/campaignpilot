export const THEME_STORAGE_KEY = 'campaignpilot-theme'

export function resolveInitialTheme(stored: string | null, prefersDark: boolean | null): 'dark' | 'light' {
  if (stored === 'dark' || stored === 'light') return stored
  if (prefersDark !== null) return prefersDark ? 'dark' : 'light'
  return 'dark'
}
