import { useEffect, useState } from 'react'

export type LabEvent = {
  at: number; node: string; ip: string; vector: string; severity: string
  verification: string; action: string; detail: string; rate: number; latency_ms: number | null
}
export type LabState = {
  mode: 'legacy' | 'hardened'; blocked: number; events: LabEvent[]
  quarantined: Record<string, string>; latency_ms: number | null
}
type BoardSignal = { device: string; score: number; delta: number; color: string }

const scenarios = [
  ['normal', 'Signed baseline'], ['spoof', 'Sensor anomaly'], ['malformed', 'Malformed payload'],
  ['burst', 'Broker-rate fixture'], ['unknown', 'Unknown identity'], ['replay', 'Stale session'],
  ['downgrade', 'Transport downgrade'], ['integrity', 'Signature mismatch'],
]

export function useLab() {
  const [lab, setLab] = useState<LabState>()
  const [feedError, setFeedError] = useState('')
  const [actionError, setActionError] = useState('')
  const [signal, setSignal] = useState<BoardSignal>()
  useEffect(() => {
    const controller = new AbortController()
    async function refresh() {
      try {
        const response = await fetch('/api/soc', { signal: controller.signal, cache: 'no-store' })
        if (!response.ok) throw new Error('Lab feed unavailable')
        const result: LabState = await response.json()
        if (!controller.signal.aborted) {
          setLab(result)
          setFeedError('')
        }
      } catch {
        if (!controller.signal.aborted) setFeedError('Lab feed unavailable.')
      }
    }
    void refresh()
    const timer = window.setInterval(refresh, 1200)
    return () => { controller.abort(); window.clearInterval(timer) }
  }, [])
  const [busy, setBusy] = useState(false)
  async function act(path: string, board?: string) {
    setBusy(true)
    setSignal(undefined)
    setActionError('')
    try {
      const target = board ? '?board=' + encodeURIComponent(board) : ''
      const response = await fetch('/api/soc/' + path + target, { method: 'POST', headers: { 'X-Trust-Dashboard': '1' } })
      const result = await response.json().catch(() => null)
      if (!response.ok || !result) {
        throw new Error(typeof result?.detail === 'string' ? result.detail : 'Lab action failed. Check the local gateway connection.')
      }
      setLab(result)
      setSignal(result.board_signal)
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : 'Lab action failed.')
    } finally { setBusy(false) }
  }
  return { lab, busy, error: actionError || feedError, signal, act }
}

export function Soc({ active, liveRejections, controls, usbMode, usbBoard, onViewBoard }: {
  active: number; liveRejections: number; controls: ReturnType<typeof useLab>; usbMode: boolean; usbBoard?: string
  onViewBoard: (device: string) => void
}) {
  const { lab, busy, error, signal, act } = controls
  const [filter, setFilter] = useState('all')
  const [labBoard, setLabBoard] = useState<string>()
  const targetBoard = usbBoard === labBoard ? usbBoard : undefined
  const quarantined = Object.entries(lab?.quarantined ?? {})
  const threat = liveRejections >= 3 || quarantined.length >= 2 ? 'Critical' : liveRejections || quarantined.length ? 'Elevated' : 'Normal'
  const rows = (lab?.events ?? []).filter(row => filter === 'all' || (filter === 'blocked' ? row.action.includes('dropped') : row.verification === filter))
  return <section className="soc" aria-label="Security operations center">
    <div className="soc-kpis">
      {[
        ['Active nodes', String(active)], ['Threat level', threat], ['Blocked · lab', String(lab?.blocked ?? 0)],
        ['Decision latency · lab', lab?.latency_ms == null ? '—' : lab.latency_ms + ' ms'],
        ['USB protection', 'HMAC · readable'],
      ].map(([label, value]) => <div className="panel soc-stat" key={label}><span>{label}</span><strong>{value}</strong></div>)}
    </div>
    <div className="panel soc-lab">
      <div className="soc-header">
        <div><h2>Threat simulation lab</h2><p>Fixed in-memory observations with reserved IP addresses. The USB device uses its existing security settings.</p></div>
        <label>Lab policy <select value={lab?.mode ?? 'hardened'} disabled={!lab || busy} onChange={event => void act('mode/' + event.target.value)}>
          <option value="hardened">Hardened</option><option value="legacy">Legacy · checks bypassed</option>
        </select></label>
      </div>
      {usbMode && <div className="soc-board-signal">
        <label><input type="checkbox" checked={!!targetBoard} disabled={!usbBoard || busy}
          onChange={event => setLabBoard(event.target.checked ? usbBoard : undefined)}/> Show lab alerts on ESP32 RGB</label>
        <p>{usbBoard ? <>Board <code>{usbBoard}</code>. A blocked fixture lowers its demo score by up to 25 points and enables score-based RGB.</>
          : 'Wait for the connected ESP32 to send a verified reading.'}</p>
        {signal && signal.device === usbBoard && <p role="status" className="soc-board-result">
          {signal.score}/100 · {signal.color} RGB target.{' '}
          <a href="#command-history" onClick={() => onViewBoard(signal.device)}>Check the signed USB ACK</a>.
        </p>}
      </div>}
      <div className="soc-buttons">
        {scenarios.map(([key, title]) => <button key={key} className="sub-button" disabled={!lab || busy}
          onClick={() => void act('scenario/' + key, targetBoard)}>{title}</button>)}
        <button className="sub-button" disabled={!lab || busy} onClick={() => void act('reset')}>Reset lab</button>
      </div>
      <div className="soc-quarantine"><strong>Quarantine</strong>
        {quarantined.length === 0 && <span>No lab nodes blocked.</span>}
        {quarantined.map(([node, ip]) => <div key={node}><code>{node} · {ip}</code> <button className="sub-button" disabled={busy} onClick={() => void act('release/' + node)}>Release {node}</button></div>)}
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="soc-header"><h3>Lab forensic stream</h3><select aria-label="Filter forensic events" value={filter} onChange={event => setFilter(event.target.value)}>
        <option value="all">All observations</option><option value="blocked">Blocked only</option><option value="VERIFIED">Verified HMAC</option><option value="REJECTED">Rejected HMAC or identity</option><option value="BYPASSED">Policy bypass</option>
      </select></div>
      <div className="table-scroll"><table><thead><tr><th>TIME</th><th>SOURCE</th><th>VECTOR</th><th>SEVERITY</th><th>INTEGRITY</th><th>ACTION</th></tr></thead>
        <tbody>{rows.map((event, index) => <tr key={event.at + '/' + index}>
          <td>{new Date(event.at * 1000).toLocaleTimeString()}</td><td><code>{event.node}<br/>{event.ip}</code></td>
          <td>{event.vector} · {event.rate}/s</td><td>{event.severity}</td><td>{event.verification}</td><td>{event.action}<small>{event.detail}</small></td>
        </tr>)}</tbody></table>{!rows.length && <p className="empty">Run a fixture to see its detection and response here.</p>}</div>
    </div>
  </section>
}
