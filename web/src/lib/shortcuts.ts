export interface SubmitShortcutEvent {
  key: string
  metaKey?: boolean
  ctrlKey?: boolean
  shiftKey?: boolean
  altKey?: boolean
  isComposing?: boolean
}

export function isSubmitShortcut(event: SubmitShortcutEvent): boolean {
  return (
    event.key === 'Enter'
    && Boolean(event.metaKey || event.ctrlKey)
    && !event.shiftKey
    && !event.altKey
    && !event.isComposing
  )
}
