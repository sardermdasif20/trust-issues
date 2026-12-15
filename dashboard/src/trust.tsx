import { useState, type CSSProperties } from 'react'

export type TrustBand = { min: number; max: number; color: 'red' | 'amber' | 'magenta' | 'cyan' | 'green'; label: string }
export type TrustProgress = {
  rgb_enabled: boolean; quest_active: boolean; quest_count: number; last_reward: number
  quest_size: number; quest_reward: number
}

type Props = {
  device: string; score: number; bands: TrustBand[]; progress: TrustProgress
  colors: Readonly<Record<string, string>>; submit: (path: string, value: object) => Promise<void>
}

export function TrustControls({ device, score, bands, progress, colors, submit }: Props) {
  const [resetPrompt, setResetPrompt] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const currentBand = bands.find(band => score >= band.min && score <= band.max)

  async function act(action: string, options: object = {}) {
    setBusy(true)
    setError('')
    try {
      await submit('/api/trust/' + action, { device, ...options })
      setResetPrompt(false)
    } catch (reason) {
      setError((reason as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return <div className="trust-controls">
    <div className="trust-quest">
      <header><h3>Signal Quest</h3><span>+{progress.quest_reward} MAX</span></header>
      <p>Collect {progress.quest_size} verified readings in a row. A rejected packet restarts the streak.</p>
      <div className="quest-steps" aria-hidden="true">
        {Array.from({ length: progress.quest_size }, (_, step) => <i key={step} data-filled={step < progress.quest_count}/>)}
      </div>
      <div className="quest-status" role="status" data-testid="quest-progress">
        {progress.quest_active ? `${progress.quest_count}/${progress.quest_size} verified readings`
          : progress.last_reward ? `Quest complete · +${progress.last_reward} trust`
            : score === 100 ? 'Full integrity' : 'Ready to start'}
      </div>
      <button className="sub-button" onClick={() => act('quest')} disabled={busy || progress.quest_active || score === 100}>
        Start Signal Quest
      </button>
    </div>
    <div className="trust-rgb">
      <label className="trust-rgb-toggle">
        <input type="checkbox" checked={progress.rgb_enabled} disabled={busy}
          onChange={event => act('rgb', { enabled: event.target.checked })}/>
        <span>RGB follows trust score</span>
      </label>
      <p>{progress.rgb_enabled ? `Target color: ${currentBand?.color}. Manual and rule commands run first.`
        : 'Enable to send the tier color to the device.'}</p>
      <ul className="trust-bands" aria-label="Trust score RGB colors">
        {bands.map(band => <li key={band.min} aria-current={band === currentBand ? 'true' : undefined}
          style={{ '--band-color': colors[band.color] } as CSSProperties}>
          <span>{band.min}–{band.max}</span><strong>{band.color}</strong>
        </li>)}
      </ul>
    </div>
    {resetPrompt ? <div className="trust-reset" aria-label="Confirm trust reset">
      <p>Restore {device} to 100 and record it in Integrity events?</p>
      <button className="sub-button" onClick={() => act('reset')} disabled={busy}>Restore to 100</button>
      <button className="sub-button" onClick={() => setResetPrompt(false)} disabled={busy}>Cancel</button>
    </div> : <button className="sub-button" onClick={() => setResetPrompt(true)} disabled={busy || score === 100}>Reset trust score</button>}
    {error && <div role="alert" className="feedback error">{error}</div>}
  </div>
}
