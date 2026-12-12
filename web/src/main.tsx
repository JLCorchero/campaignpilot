import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { resolveInitialTheme, THEME_STORAGE_KEY } from './lib/theme'
import './index.css'
import App from './App.tsx'

let storedTheme: string | null = null
try {
  storedTheme = window.localStorage.getItem(THEME_STORAGE_KEY)
} catch {
  // La preferencia del sistema se usa si el almacenamiento no está disponible.
}
const initialTheme = resolveInitialTheme(storedTheme, window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? null)
document.documentElement.classList.toggle('dark', initialTheme === 'dark')
document.documentElement.style.colorScheme = initialTheme

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
