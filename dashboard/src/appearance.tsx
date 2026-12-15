import { useEffect, useState } from 'react'

const themes = [
  ['neon', 'Neon Grid'], ['arcade', 'Arcade Shock'], ['terminal', 'Phosphor Terminal'],
  ['amber', 'Amber CRT'], ['ice', 'Ice Station'], ['violet', 'Violet City'], ['day', 'Paper Circuit'],
] as const
const fonts = [
  ['pixel', 'Pixel Arcade'], ['crt', 'CRT Terminal'], ['mono', 'Space Mono'], ['readable', 'System Sans'],
] as const

function preference(key: string, choices: readonly (readonly [string, string])[], fallback: string) {
  try {
    const saved = localStorage.getItem(key)
    return choices.some(([value]) => value === saved) ? saved! : fallback
  } catch { return fallback }
}

export function DisplaySettings() {
  const [theme, setTheme] = useState(() => preference('trust-pixel-theme', themes, 'neon'))
  const [font, setFont] = useState(() => preference('trust-pixel-font', fonts, 'pixel'))
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    document.documentElement.dataset.font = font
    try {
      localStorage.setItem('trust-pixel-theme', theme)
      localStorage.setItem('trust-pixel-font', font)
    } catch { /* The active display settings still apply for this session. */ }
  }, [theme, font])
  return <details className="display-settings">
    <summary>Display <span aria-hidden="true">▾</span></summary>
    <div className="display-popover">
      <label>Theme<select value={theme} onChange={event => setTheme(event.target.value)}>
        {themes.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </select></label>
      <label>Typeface<select value={font} onChange={event => setFont(event.target.value)}>
        {fonts.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </select></label>
    </div>
  </details>
}

const sprite = [
  '.....aaaaaaaaaaaa.....',
  '.....abbbbbbbbbba.....',
  '..p..ab.tttttt.ba..p..',
  '..p..ab.tteett.ba..p..',
  '..p..ab.tetttt.ba..p..',
  '..p..ab.tttttt.ba..p..',
  '..p..ab........ba..p..',
  '..p..ab.qqqqqq.ba..p..',
  '..p..ab.qqccqq.ba..p..',
  '..p..ab.qqccqq.ba..p..',
  '..p..ab.qqqqqq.ba..p..',
  '..p..ab..d..dd.ba..p..',
  '..p..ab........ba..p..',
  '.....aaaahhhhaaaa.....',
  '.........hhhh.........',
]

export function DeviceSprite({ active }: { active: boolean }) {
  return <div className={'device-art' + (active ? ' device-art-active' : '')} aria-hidden="true">
    <div className="art-reticle left" /><div className="art-reticle right" />
    <div className="device-sprite">
      {sprite.flatMap((row, y) => Array.from(row, (color, x) => color === '.' ? null :
        <i key={y + ':' + x} className={'pixel-' + color} style={{ gridRow: y + 1, gridColumn: x + 1 }}/>)
      )}
    </div>
  </div>
}
