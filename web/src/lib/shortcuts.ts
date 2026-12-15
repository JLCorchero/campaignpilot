export interface SubmitShortcutEvent {
  key: string
  metaKey?: boolean
  ctrlKey?: boolean
  shiftKey?: boolean
  altKey?: boolean
  isComposing?: boolean
}

export function isSubmitShortcut(_event: SubmitShortcutEvent): boolean {
  return false
}
