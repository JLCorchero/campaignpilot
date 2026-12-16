interface BrandMarkProps {
  size?: number
  className?: string
}

export function BrandMark({ size = 19, className }: BrandMarkProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      <path
        d="M7 5C5.5 5 5 6 5 7.5v2.8c0 .9-.6 1.4-1.5 1.7.9.3 1.5.8 1.5 1.7v2.8C5 18 5.5 19 7 19"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M17 5c1.5 0 2 1 2 2.5v2.8c0 .9.6 1.4 1.5 1.7-.9.3-1.5.8-1.5 1.7v2.8c0 1.5-.5 2.5-2 2.5"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M7.5 12h2l1.4-3.8 2.2 7.6 1.4-3.8h2"
        stroke="var(--accent)"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
