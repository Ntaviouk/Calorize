export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="-200 -200 400 400" aria-hidden="true">
      <circle r="190" fill="#ea6a0a" />
      <circle r="168" fill="#0a0a0a" />
      <circle r="152" fill="#ea6a0a" />
      <g stroke="#1c1c1e" strokeWidth="16" strokeLinecap="round">
        <line x1="0" y1="-148" x2="0" y2="148" />
        <line x1="-128" y1="-74" x2="128" y2="74" />
        <line x1="-128" y1="74" x2="128" y2="-74" />
      </g>
      <circle r="26" fill="#1c1c1e" />
    </svg>
  )
}
