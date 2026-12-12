import type { Segment } from './types'

export function segmentDisplay(segment: Segment, showMarkers: boolean): string {
  if (!showMarkers || !segment.evidence_id) return segment.text
  return `{${segment.evidence_id}}`
}
