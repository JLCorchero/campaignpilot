export const THEME_STORAGE_KEY = 'wrong-key'

export function resolveInitialTheme(_stored: string | null, _prefersDark: boolean | null): 'dark' | 'light' {
  return 'light'
}
