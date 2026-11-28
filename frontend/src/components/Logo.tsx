import { useId } from 'react'

/** Calorize mark: a brass sprig inside a ring. `tile` adds the green rounded-square background. */
export function Logo({ size = 28, tile = false }: { size?: number; tile?: boolean }) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, '')
  const gold = `${uid}g`
  const bg = `${uid}b`
  const leaf = `${uid}l`
  const box = tile ? '-256 -256 512 512' : '-200 -200 400 400'
  return (
    <svg width={size} height={size} viewBox={box} aria-hidden="true">
      <defs>
        <linearGradient id={gold} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" style={{ stopColor: tile ? '#e3cb93' : 'var(--logo-a, #e3cb93)' }} />
          <stop offset="1" style={{ stopColor: tile ? '#b8975a' : 'var(--logo-b, #b8975a)' }} />
        </linearGradient>
        {tile && (
          <linearGradient id={bg} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#15302a" />
            <stop offset="1" stopColor="#0c1d18" />
          </linearGradient>
        )}
        <path id={leaf} d="M0 0 C-30 -8 -58 -34 -66 -70 C-34 -60 -10 -36 0 0Z" />
      </defs>
      {tile && <rect x="-256" y="-256" width="512" height="512" rx="112" fill={`url(#${bg})`} />}
      <circle r="196" fill="none" stroke={`url(#${gold})`} strokeWidth="5" />
      <g fill={`url(#${gold})`}>
        <path d="M0 120 C-4 40 -4 -40 0 -128" fill="none" stroke={`url(#${gold})`} strokeWidth="7" strokeLinecap="round" />
        <use href={`#${leaf}`} />
        <use href={`#${leaf}`} transform="translate(-2 70)" />
        <use href={`#${leaf}`} transform="translate(-2 10)" />
        <use href={`#${leaf}`} transform="translate(-2 -50)" />
        <use href={`#${leaf}`} transform="translate(2 40) scale(-1 1)" />
        <use href={`#${leaf}`} transform="translate(2 -20) scale(-1 1)" />
        <use href={`#${leaf}`} transform="translate(2 -80) scale(-1 1)" />
        <path d="M0 -128 C-12 -150 -6 -170 0 -178 C6 -170 12 -150 0 -128Z" />
      </g>
    </svg>
  )
}
