import { Soc, useLab } from './soc'
import { DeviceSprite, DisplaySettings } from './appearance'
import { TrustControls, type TrustBand, type TrustProgress } from './trust'
import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import './pixel.css'

const COLORS = ['off', 'red', 'green', 'blue', 'amber', 'cyan', 'magenta', 'white'] as const
type Color = typeof COLORS[number]
const palette: Record<Color, string> = {
  off: '#384353', red: '#fb666c', green: '#68db9d', blue: '#7fa7ff', amber: '#f4bf66',
  cyan: '#66dfe4', magenta: '#e992f9', white: '#edf3ff',
}
type Metric = 'temp_c' | 'humidity' | 'light' | 'motion'
type Sample = {
  at: number; seq: number; temp_c: number | null; humidity: number | null; light: number
  motion: boolean | null; adc: number; oled: number | null; led: Color
}
type Device = { id: string; source: 'hardware' | 'simulator'; online: boolean; seq: number; last_seen: number | null; trust: number }
type Command = {
  id: string; color: Color; source: string; status: 'queued' | 'sent' | 'completed' | 'expired'
  created: number; ack_seq: number | null; ack_at: number | null
}
type Rule = { kind: 'dark' | 'motion'; enabled: number; threshold: number; color: Color; active: number }
type Entry = { id: number; at: number; reason: string; detail: string; delta: number; score: number | null; device: string }
type DemoControls = { dark: boolean; motion: boolean; paused: boolean }
type Session = { mode: 'demo' | 'usb' | 'manual'; port: string | null; usb: string | null; usb_device?: string | null; demo: DemoControls | null }
type Snapshot = {
  devices: Device[]; selected: string | null; history: Sample[]; commands: Command[]
  rules: Rule[]; events: Entry[]; offline_seconds: number; recent_rejections?: number; session: Session
  trust_bands: TrustBand[]; trust_progress: TrustProgress
}
type IconName = 'shield' | 'temp_c' | 'humidity' | 'light' | 'motion' | 'activity' | 'bulb' | 'rules' | 'history'

const metrics = {
  temp_c: { label: 'Temperature', color: '#096755', unit: '°C', detail: 'DHT11 · GPIO4' },
  humidity: { label: 'Humidity', color: '#224db1', unit: '% RH', detail: 'DHT11 · GPIO4' },
  light: { label: 'Relative light', color: '#9b510e', unit: '%', detail: 'Analog input · GPIO5' },
  motion: { label: 'Motion', color: '#683b96', unit: '', detail: 'PIR sensor · GPIO10' },
}
const metricKeys = Object.keys(metrics) as Metric[]
const clock = (at: number) => new Date(at * 1000).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
const displayReading = (key: Metric, sample: Sample | undefined) => {
  const value = sample?.[key]
  if (value == null) return key === 'motion' && sample ? 'Warming' : '—'
  if (typeof value === 'boolean') return value ? 'Detected' : 'Clear'
  return key === 'light' ? String(value) : value.toFixed(1)
}

function Icon({ name }: { name: IconName }) {
  const icons: Record<IconName, ReactNode> = {
    shield: <><path d="M12 2.8 20 6v5.1c0 4.4-2.9 7.7-8 10-5.1-2.3-8-5.6-8-10V6l8-3.2Z"/><path d="m8.6 11.6 2.3 2.3 4.6-4.8"/></>,
    temp_c: <><path d="M9 14.5V6a3 3 0 0 1 6 0v8.5a5 5 0 1 1-6 0Z"/><path d="M12 10v7"/></>,
    humidity: <path d="M12 3.2c2.8 4 6 7.2 6 11a6 6 0 0 1-12 0c0-3.8 3.2-7 6-11Z"/>,
    light: <><circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/></>,
    motion: <><path d="M3 9a13 13 0 0 1 18 0M6 13a8.6 8.6 0 0 1 12 0m-9 4a4.2 4.2 0 0 1 6 0"/><circle cx="12" cy="20" r=".7"/></>,
    activity: <path d="M2 12h5l3-7 4 14 3-7h5"/>,
    bulb: <><path d="M8 16c0-2-3-3-3-7a7 7 0 1 1 14 0c0 4-3 5-3 7Zm1 3h6m-5 3h4"/></>,
    rules: <><path d="M6 3v18m6-18v18m6-18v18"/><path d="M4 8h4m2 8h4m2-6h4" strokeWidth="3"/></>,
    history: <><path d="M4 7a9 9 0 1 1-1 8M4 3v5h5m3-2v6l4 2"/></>,
  }
  return <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{icons[name]}</svg>
}

async function submit(path: string, value: object) {
  const response = await fetch(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Trust-Dashboard': '1' },
    body: JSON.stringify(value),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === 'string' ? error.detail : `Request failed (HTTP ${response.status}).`)
  }
}

function PanelTitle({ icon, title, action }: { icon: IconName; title: string; action?: ReactNode }) {
  return <div className="panel-title"><h2><Icon name={icon}/>{title}</h2>{action}</div>
}

function Chart({ history, metric, markers }: { history: Sample[]; metric: Metric; markers: { at: number; title: string; lab?: boolean }[] }) {
  const [cursor, setCursor] = useState<number | null>(null)
  const { color, label, unit } = metrics[metric]
  const points = history.map(sample => {
    const raw = sample[metric]
    return { at: sample.at, value: typeof raw === 'boolean' ? Number(raw) : raw }
  })
  const values = points.flatMap(point => point.value === null ? [] : [point.value])
  if (!values.length) return <div className="chart-empty">Waiting for verified {label.toLowerCase()} readings.</div>
  const motion = metric === 'motion'
  const min = motion ? 0 : metric === 'light' ? 0 : Math.floor(Math.min(...values) / 2) * 2 - 2
  const max = motion ? 1 : metric === 'light' ? 100 : Math.ceil(Math.max(...values) / 2) * 2 + 2
  const ticks = motion ? [1, 0] : [max, (max + min) / 2, min]
  const left = 51, width = 633, top = 23, height = 152
  const first = points[0].at
  const span = Math.max(0.1, points.at(-1)!.at - first)
  const x = (t: number) => left + (t - first) / span * width
  const y = (v: number) => top + (max - v) / (max - min) * height
  let previous: number | null = null
  let line = ''
  for (const point of points) {
    if (point.value === null) {
      previous = null
      continue
    }
    const position = `${x(point.at)} ${y(point.value)}`
    line += previous === null ? `M${position} ` : motion ? `H${x(point.at)} V${y(point.value)} ` : `L${position} `
    previous = point.value
  }
  const chosen = cursor === null ? undefined : points[cursor]
  return <div className="chart">
    <div className="chart-probe" style={{ color }} aria-live="off">
      {chosen?.value != null ? `${clock(chosen.at)} · ${motion ? (chosen.value ? 'Detected' : 'Clear') : `${chosen.value} ${unit}`}` : '\u00a0'}
    </div>
    <svg viewBox="0 0 703 209" role="img" aria-label={`${label} history, ${values.length} available readings`}
      onPointerLeave={() => setCursor(null)}
      onPointerMove={event => {
        const bounds = event.currentTarget.getBoundingClientRect()
        const ideal = (event.clientX - bounds.left) / bounds.width * 703
        let nearest = 0
        points.forEach((point, index) => {
          if (Math.abs(x(point.at) - ideal) < Math.abs(x(points[nearest].at) - ideal)) nearest = index
        })
        setCursor(nearest)
      }}>
      {markers.filter(marker => marker.at >= first && marker.at <= first + span).map((marker, index) =>
        <line key={index} x1={x(marker.at)} x2={x(marker.at)} y1={top} y2={top + height}
          stroke={marker.lab ? '#ae8cff' : '#f39262'} strokeWidth="2" strokeDasharray="4 4">
          <title>{marker.title}</title>
        </line>)}
      {ticks.map(tick => <g key={tick}>
        <line x1={left} x2={left + width} y1={y(tick)} y2={y(tick)} className="chart-grid"/>
        <text x={left - 10} y={y(tick) + 4} textAnchor="end">{motion ? (tick ? 'Motion' : 'Clear') : tick}</text>
      </g>)}
      <path d={line} fill="none" stroke={color} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"/>
      {points.map((point, index) => point.value != null &&
        <circle key={index} cx={x(point.at)} cy={y(point.value)} r={values.length < 21 || index === cursor ? 2.8 : 1} fill={color}/>)}
      {chosen && <line x1={x(chosen.at)} x2={x(chosen.at)} y1={top} y2={top + height} className="chart-guide"/>}
      {(points.length === 1 ? [0] : [0, 0.5, 1]).map(fraction =>
        <text key={fraction} x={left + width * fraction} y="202"
          textAnchor={fraction === 0 ? 'start' : fraction === 1 ? 'end' : 'middle'}>
          {clock(first + fraction * span)}
        </text>)}
    </svg>
  </div>
}

function RuleEditor({ rule, device }: { rule: Rule; device: string }) {
  const [enabled, setEnabled] = useState(Boolean(rule.enabled))
  const [threshold, setThreshold] = useState(rule.threshold)
  const [color, setColor] = useState<Color>(rule.color)
  const [status, setStatus] = useState('')
  const [saving, setSaving] = useState(false)
  const dark = rule.kind === 'dark'
  async function save(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setStatus('')
    try {
      await submit('/api/rules', { device, kind: rule.kind, enabled, threshold, color })
      setStatus('Saved')
    } catch (error) {
      setStatus((error as Error).message)
    } finally { setSaving(false) }
  }
  return <form className="rule" onSubmit={save} aria-label={dark ? 'Low light rule' : 'Motion rule'}>
    <header><div><h3>{dark ? 'Low light' : 'Motion detected'}</h3>
      <p>{dark ? 'Triggers when light enters the threshold.' : 'Triggers when the PIR changes to motion.'}</p></div>
      <label className="switch"><input type="checkbox" checked={enabled} onChange={event => setEnabled(event.target.checked)}
        aria-label={dark ? 'Enable low light rule' : 'Enable motion rule'}/><span/></label>
    </header>
    <div className="rule-fields">
      {dark && <label>At or below (%)<input type="number" min="0" max="100" required value={threshold}
        onChange={event => setThreshold(event.target.valueAsNumber)}/></label>}
      <label>Set LED color<select value={color} onChange={event => setColor(event.target.value as Color)}>
        {COLORS.map(option => <option key={option}>{option}</option>)}
      </select></label>
      <button className="sub-button" disabled={saving}>Save rule</button>
    </div>
    <div className="rule-status" role="status">{status || (rule.enabled ? (rule.active ? 'Condition active' : 'Armed') : 'Disabled')}</div>
  </form>
}

function TrustPanel({ device, model }: { device: Device | undefined; model: Snapshot | undefined }) {
  const score = device?.trust ?? 0
  const band = model?.trust_bands.find(band => score >= band.min && score <= band.max)
  return <section className="panel trust" id="trust-score">
    <PanelTitle icon="shield" title="Integrity score"/>
    <div className="trust-body">
      <div className="ring" role="img" aria-label={device ? `Integrity ${score} out of 100` : 'No device integrity score'}>
        <svg viewBox="0 0 106 106" aria-hidden="true">
          <circle cx="53" cy="53" r="45" fill="none" stroke="var(--line)" strokeWidth="7"/>
          <circle cx="53" cy="53" r="45" fill="none" stroke={band ? palette[band.color] : 'var(--line)'} strokeWidth="7"
            transform="rotate(-90 53 53)" pathLength="100" strokeDasharray={`${score} 100`} strokeLinecap="round"/>
        </svg>
        <div><strong>{device ? score : '—'}</strong><span>/ 100</span></div>
      </div>
      <div><strong>{!device ? 'No device selected' : band?.label}</strong>
        <p>Invalid signatures, replays and malformed signed readings lower the score.</p></div>
    </div>
    {device && model && <TrustControls key={device.id} device={device.id} score={score} bands={model.trust_bands}
      progress={model.trust_progress} colors={palette} submit={submit}/>}
  </section>
}

function LEDPanel({ device, sample, commands }: { device: Device | undefined; sample?: Sample; commands: Command[] }) {
  const [color, setColor] = useState<Color>('cyan')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  async function send() {
    if (!device) return
    setSending(true)
    setError('')
    try {
      await submit('/api/led', { device: device.id, color })
    } catch (reason) { setError((reason as Error).message) }
    finally { setSending(false) }
  }
  const latest = commands[0]
  return <section className="panel led">
    <PanelTitle icon="bulb" title="RGB LED control"/>
      <div className="led-state" data-testid="reported-led"><span>{device?.source === 'simulator' ? 'Virtual LED' : 'Reported color'}</span><strong>
      <i className="color-dot" style={{ background: palette[sample?.led ?? 'off'] }}/>{sample?.led ?? '—'}</strong></div>
    <div className="swatches" aria-label="LED color">
      {COLORS.map(option => <button key={option} title={option} aria-label={option} aria-pressed={option === color}
        onClick={() => setColor(option)} style={{ background: palette[option] }}>{option === 'off' ? '×' : ''}</button>)}
    </div>
    <button className="primary" onClick={send} disabled={!device?.online || sending}>
      {sending ? 'Sending…' : `Send ${color}`}
    </button>
    {error && <div role="alert" className="feedback error">{error}</div>}
    <div className="command-summary" aria-live="polite">
      {latest ? <><span className={`status ${latest.status}`}>{latest.status}</span>
        <span>{latest.ack_seq ? `ACK #${latest.ack_seq}` : latest.status === 'expired' ? '30 s deadline elapsed' : 'Awaiting device ACK'}</span>
      </> : <span>No commands sent</span>}
    </div>
  </section>
}

const reasons: Record<string, string> = {
  pir_detected: 'PIR motion onset', pir_cleared: 'PIR cleared', invalid_signature: 'Invalid signature', replay: 'Replay rejected', invalid_payload: 'Invalid payload',
  unknown_device: 'Unknown device', body_too_large: 'Oversized request', ignored_ack: 'ACK ignored',
  rule_triggered: 'Rule triggered',
  trust_reset: 'Trust score reset', trust_quest_completed: 'Signal Quest completed',
  lab_board_signal: 'Simulated board alert',
}

function DemoPanel({ demo }: { demo: DemoControls }) {
  const [message, setMessage] = useState('')
  async function act(action: string) {
    setMessage('')
    try {
      await submit('/api/demo/' + action, {})
    } catch (error) {
      setMessage((error as Error).message)
    }
  }
  return <section className="bench" aria-label="Simulator controls">
    <div className="bench-heading">
      <span className="bench-symbol"><Icon name="rules"/></span>
      <div><h2>Simulate the hardware</h2><p>{demo.paused ? 'Resume the simulator to update readings.' : 'Changes apply to demo-node’s virtual sensors and LED.'}</p></div>
    </div>
    <div className="bench-buttons">
      <button onClick={() => act('dark')} aria-pressed={demo.dark}><Icon name="light"/>{demo.dark ? 'Uncover light sensor' : 'Cover light sensor'}</button>
      <button onClick={() => act('motion')} aria-pressed={demo.motion}><Icon name="motion"/>Trigger motion</button>
      <button onClick={() => act('replay')}>Replay sample</button>
      <button onClick={() => act('tamper')}>Tamper with sample</button>
      <button onClick={() => act('pause')} aria-pressed={demo.paused}>{demo.paused ? 'Resume device' : 'Pause device'}</button>
    </div>
    {message && <div role="alert" className="feedback error">{message}</div>}
  </section>
}

const rejectedReasons = new Set(['invalid_signature', 'replay', 'invalid_payload', 'body_too_large', 'unknown_device'])

function SecurityPanel({ model, device }: { model?: Snapshot; device?: Device }) {
  const events = model?.events ?? []
  const rejected = events.filter(event => rejectedReasons.has(event.reason))
  const ack = model?.commands.find(command => command.status === 'completed')
  function exportEvidence() {
    const evidence = {
      captured_at: new Date().toISOString(),
      device: device?.id ?? null,
      source: device?.source ?? null,
      accepted_sequence: device?.seq || null,
      integrity_score: device?.trust ?? null,
      trust_progress: model?.trust_progress,
      event_window_limit: 20,
      events: events.map(({ at, reason, delta, score }) => ({ at, reason, delta, score })),
    }
    const url = URL.createObjectURL(new Blob([JSON.stringify(evidence, null, 2)], { type: 'application/json' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'trust-issues-integrity.json'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <section className="panel security">
    <PanelTitle icon="shield" title="Security evidence"
      action={<button className="sub-button" onClick={exportEvidence} disabled={!device}>Export JSON</button>}/>
    <dl className="security-checks">
      <div><dt>Telemetry authentication</dt><dd>HMAC-SHA256</dd><small>Gateway verifies the packet before accepting sensor readings.</small></div>
      <div><dt>Replay protection</dt><dd>{device?.seq ? `Accepted #${device.seq}` : 'Waiting for telemetry'}</dd><small>The gateway rejects a sequence at or below the last accepted one.</small></div>
      <div><dt>LED command acknowledgment</dt><dd>{ack?.ack_seq ? `Verified #${ack.ack_seq}` : 'Waiting for a completed command'}</dd><small>{device?.source === 'simulator'
        ? 'The simulator reports its virtual LED color in a signed sample.'
        : 'The ESP32 reports the command ID and applied color in a signed sample.'}</small></div>
    </dl>
    <p>{rejected.length} rejected packets among the latest {events.length} integrity events. HMAC verifies authenticity and integrity. USB telemetry is readable by software with serial access.</p>
  </section>
}

function Operations({ model, device, sample }: { model?: Snapshot; device?: Device; sample?: Sample }) {
  const count = model?.recent_rejections ?? 0
  const motion = !device?.online ? 'Awaiting live telemetry' : sample?.motion == null ? 'Awaiting PIR reading' : sample.motion ? 'Motion detected' : 'Clear'
  const motionEvent = model?.events.find(event => event.reason === 'pir_detected')
  return <section className="ops" aria-label="Security operations">
    <article className="panel ops-card">
      <span className="ops-label"><Icon name="shield"/> TELEMETRY DEFENSE</span>
      <h2>{count >= 3 ? 'Rejection burst' : count ? 'Rejected telemetry' : 'No recent rejections'}</h2>
      <p>{count} rejected packets attributed to this device in 60 seconds. Three or more flag a burst. The gateway drops invalid signatures and stale sequences.</p>
    </article>
    <article className="panel ops-card">
      <span className="ops-label"><Icon name="motion"/> PHYSICAL SENSOR</span>
      <h2>{motion}</h2>
      <p>{motionEvent ? `Last recorded onset: ${clock(motionEvent.at)}. ` : ''}The HC-SR501 senses changes in infrared radiation. Its digital output feeds GPIO10, and the ESP32 sends that state in signed telemetry.</p>
    </article>
    <article className="panel ops-card">
      <span className="ops-label"><Icon name="activity"/> DEVICE LIVENESS</span>
      <h2>{!device?.last_seen ? 'Waiting for first sample' : device.online ? 'Heartbeat current' : 'Heartbeat overdue'}</h2>
      <p>The gateway flags an overdue heartbeat after {model?.offline_seconds ?? 12} seconds without accepted telemetry. PIR motion indicates activity in view. It cannot identify a person.</p>
    </article>
  </section>
}

function App() {
  const controls = useLab()
  const [requested, setRequested] = useState('')
  const [model, setModel] = useState<Snapshot>()
  const [live, setLive] = useState(false)
  const [rejectedOnly, setRejectedOnly] = useState(false)
  const [metric, setMetric] = useState<Metric>('temp_c')
  useEffect(() => {
    const connection = new EventSource('/api/events' + (requested ? '?device=' + encodeURIComponent(requested) : ''))
    connection.onopen = () => setLive(true)
    connection.onmessage = event => {
      setModel(JSON.parse(event.data) as Snapshot)
      setLive(true)
    }
    connection.onerror = () => setLive(false)
    return () => connection.close()
  }, [requested])
  const active = model?.devices.find(device => device.id === model.selected)
  const visibleEvents = (model?.events ?? []).filter(event => !rejectedOnly || rejectedReasons.has(event.reason))
  const sample = model?.history.at(-1)
  const session = model?.session
  const demo = session?.mode === 'demo'
  const demoDevice = demo ? model?.devices.find(device => device.source === 'simulator') : undefined
  const usb = session?.mode === 'usb'
  const connected = usb && session.usb === 'connected' && session.usb_device
    ? model?.devices.find(device => device.id === session.usb_device && device.source === 'hardware') : undefined
  const linkDevice = usb ? connected : demo && active?.source === 'simulator' ? active : undefined
  const verified = !!(live && linkDevice?.online)
  const linkLabel = !live ? 'Gateway feed unavailable' : !session ? 'Waiting for gateway'
    : demo ? (verified ? 'Simulator' : 'Simulator idle')
      : usb ? (verified ? 'ESP32 connected' : session.usb === 'connected'
        ? (connected ? 'Heartbeat overdue' : 'USB open · awaiting telemetry') : 'USB disconnected') : 'Local session'
  const address = sample?.oled == null ? '—' : '0x' + sample.oled.toString(16).toUpperCase()
  return <>
    <header className="top"><div className="shell top-inner">
      <a className="brand" href="#device-link">
        <div className="brand-mark"><Icon name="shield"/></div>
        <div><strong>Trust Issues</strong><span>SIGNAL EDITION</span></div>
      </a>
      <nav className="console-nav" aria-label="Dashboard sections">
        <a href="#device-link">Device</a><a href="#telemetry">Telemetry</a><a href="#trust-score">Trust score</a><a href="#security-lab">Security lab</a>
      </nav>
      <div className="header-controls">
        <div className={`connection ${live ? 'good' : ''}`}><i/>{live ? 'Gateway live' : 'Connecting…'}</div>
        <DisplaySettings/>
      </div>
    </div></header>
    <main className="shell">
      <section className="console-hero panel" id="device-link" aria-label="Trust Issues device connection">
        <div className="console-title">
          <div className="session-tag">{demo ? 'LOCAL SIMULATOR' : usb ? 'NATIVE USB TELEMETRY' : 'LOCAL GATEWAY'}</div>
          <h1>Trust Issues<br/>Pixel Console</h1>
          <p>Signed sensor readings, live device controls, and security events.</p>
        </div>
        <DeviceSprite active={verified}/>
        <div className="link-readout">
          <div className="link-identity">
            <span className={`link-indicator ${verified ? 'verified' : ''}`} data-testid="device-link-state"><i/>{linkLabel}</span>
            <strong data-testid="device-link-id">{linkDevice?.id || (usb ? 'Awaiting device identity' : '—')}</strong>
          </div>
          <dl>
            <div><dt>Transport</dt><dd>{usb ? session.port || 'USB serial' : demo ? 'Local fixture' : 'Local gateway'}</dd></div>
            <div><dt>Last verified sample</dt><dd>{linkDevice?.last_seen ? clock(linkDevice.last_seen) : '—'}</dd></div>
            <div><dt>Sequence</dt><dd>{linkDevice?.seq ? `#${linkDevice.seq}` : '—'}</dd></div>
          </dl>
        </div>
      </section>
      <section className="console-section" id="telemetry">
        <div><h2>Device telemetry</h2><p>Readings and controls for the selected device.</p></div>
        <label className="device-select">View device
          <select aria-label="Device" value={requested || active?.id || ''} onChange={event => setRequested(event.target.value)}>
            {!active && <option value="">No device enrolled</option>}
            {model?.devices.map(device => <option key={device.id} value={device.id}>{device.id}</option>)}
          </select>
        </label>
      </section>
      <section className="device-bar" aria-label="Device status">
        <div><span className={`connection ${active?.online ? 'good' : ''}`}><i/>
          {active?.online ? 'Online' : active ? 'Offline' : 'Waiting for device'}</span>
          {active && <span className="source">{active.source === 'hardware' ? 'Physical ESP32' : 'Simulator'}</span>}
          {usb && <span className="source">{session.port ?? 'USB'} · {session.usb === 'connected' ? 'port open' : 'waiting for port'}</span>}</div>
        <dl><div><dt>Last heartbeat</dt><dd>{active?.last_seen ? clock(active.last_seen) : '—'}</dd></div>
          <div><dt>Sequence</dt><dd>{active?.seq || '—'}</dd></div>
          <div><dt>OLED</dt><dd>{address}</dd></div></dl>
      </section>
      {session?.demo && active?.source === 'simulator' && <DemoPanel demo={session.demo}/>}
      {demoDevice && active?.source !== 'simulator' && <section className="bench" aria-label="Live simulator">
        <div className="bench-heading"><div><h2>Viewing saved device readings</h2><p>Select the live simulator to test the light sensor and virtual LED.</p></div></div>
        <div className="bench-buttons"><button onClick={() => setRequested(demoDevice.id)}>View live simulator</button></div>
      </section>}
      <div className="metrics" aria-label="Latest accepted sensor readings">
        {metricKeys.map(key => <button className="metric panel" key={key} aria-pressed={metric === key}
          data-testid={key === 'light' ? 'relative-light' : undefined}
          onClick={() => setMetric(key)} style={{ '--metric': metrics[key].color } as React.CSSProperties}>
          <div className="metric-label"><Icon name={key}/>{metrics[key].label}</div>
          <div className="metric-value">{displayReading(key, sample)}<span>{sample?.[key] != null && metrics[key].unit}</span></div>
          <div className="metric-detail">{key === 'light' && sample ? `ADC ${sample.adc} / 4095` : metrics[key].detail}</div>
        </button>)}
      </div>
      <SecurityPanel model={model} device={active}/>
      <div className="main-grid">
        <div className="stack">
          <section className="panel history">
            <PanelTitle icon="activity" title="Sensor history" action={<span className="hint">Last {model?.history.length ?? 0} samples</span>}/>
            <div className="chart-tabs" aria-label="History metric">
              {metricKeys.map(key => <button key={key} aria-pressed={metric === key} onClick={() => setMetric(key)}>{metrics[key].label}</button>)}
            </div>
            <Chart key={metric + (active?.id ?? '')} history={model?.history ?? []} metric={metric} markers={[
              ...(model?.events ?? []).filter(event => rejectedReasons.has(event.reason) || event.reason === 'pir_detected')
                .map(event => ({ at: event.at, title: reasons[event.reason] ?? event.reason })),
              ...(controls.lab?.events ?? []).filter(event => event.action.includes('dropped'))
                .map(event => ({ at: event.at, title: 'Lab fixture: ' + event.vector, lab: true })),
            ]}/>
            <p className="soc-chart-key">Chart markers · orange live incident or PIR onset · purple lab observation</p>
          </section>
          <section className="panel log">
            <PanelTitle icon="shield" title="Integrity events" action={<button className="sub-button" aria-pressed={rejectedOnly} onClick={() => setRejectedOnly(!rejectedOnly)}>Rejected only</button>}/>
            {!visibleEvents.length ? <p className="empty">{rejectedOnly ? "No rejected packets in the latest events." : "No integrity events recorded."}</p> :
              <div className="table-scroll"><table><thead><tr><th>TIME</th><th>EVENT</th><th>SCORE CHANGE</th></tr></thead>
                <tbody>{visibleEvents.map(event => <tr key={event.id}>
                  <td>{clock(event.at)}</td><td><strong>{reasons[event.reason] ?? event.reason}</strong>
                    <span>{event.reason === 'unknown_device' ? `${event.device} · ` : ''}{event.detail}</span></td>
                  <td className={event.delta < 0 ? 'loss' : event.delta > 0 ? 'gain' : undefined}>
                    {event.score === null ? '—' : `${event.delta > 0 ? '+' : ''}${event.delta} · ${event.score}/100`}
                  </td>
                </tr>)}</tbody></table></div>}
          </section>
        </div>
        <aside className="stack">
          <TrustPanel device={!requested || requested === model?.selected ? active : undefined} model={model}/>
          <LEDPanel key={active?.id ?? ''} device={active} sample={sample} commands={model?.commands ?? []}/>
          <section className="panel automation">
            <PanelTitle icon="rules" title="Automation rules"/>
            {active && model?.rules.length
              ? model.rules.map(rule => <RuleEditor key={`${active.id}/${rule.kind}/${rule.enabled}/${rule.threshold}/${rule.color}`} rule={rule} device={active.id}/>)
              : <p className="empty">Enroll a device to configure rules.</p>}
          </section>
        </aside>
      </div>
      <section className="panel log command-log" id="command-history">
        <PanelTitle icon="history" title="Command history" action={<span className="hint">Latest 15</span>}/>
        {!model?.commands.length ? <p className="empty">No LED commands recorded.</p> :
          <div className="table-scroll"><table><thead><tr><th>QUEUED</th><th>COLOR</th><th>ORIGIN</th><th>STATUS</th><th>ACKNOWLEDGMENT</th></tr></thead>
            <tbody>{model.commands.map(command => <tr key={command.id}>
              <td>{clock(command.created)}</td><td>{command.color}</td><td>{command.source}</td>
              <td><span className={`status ${command.status}`}>{command.status}</span></td>
              <td>{command.ack_at && command.ack_seq ? `#${command.ack_seq} · ${clock(command.ack_at)}` : '—'}</td>
            </tr>)}</tbody></table></div>}
      </section>
      <section className="console-section" id="security-lab"><div><h2>Security operations</h2><p>Review live device observations and run isolated lab scenarios.</p></div></section>
      <Operations model={model} device={active} sample={sample}/>
      <Soc active={model?.devices.filter(device => device.online).length ?? 0} liveRejections={model?.recent_rejections ?? 0}
        controls={controls} usbMode={usb} usbBoard={live && connected?.online ? connected.id : undefined} onViewBoard={setRequested}/>
      <footer>MD Asif Sarder <span>·</span> University Politehnica of Bucharest</footer>
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)
