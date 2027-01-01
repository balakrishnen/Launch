// Little illustrations of what each Modelica component stands for, drawn in a 64 x 48 box. The picture is chosen
// from the instance name and comment first (dut, air, wall, coupling, gear, probe...) and the class second, so a
// HeatCapacitor called "air" shows air and one called "dut" shows the actuator it models.
import type { JSX } from 'react'

export const THUMB_DEFS = <>
  <linearGradient id="th-metal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#f7f9fc" /><stop offset=".5" stopColor="#cfd6e0" /><stop offset="1" stopColor="#8e99aa" /></linearGradient>
  <linearGradient id="th-metalH" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#8e99aa" /><stop offset=".35" stopColor="#f4f6fa" /><stop offset="1" stopColor="#7d889a" /></linearGradient>
  <linearGradient id="th-dark" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#5d6879" /><stop offset="1" stopColor="#2c3340" /></linearGradient>
  <linearGradient id="th-screen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#123447" /><stop offset="1" stopColor="#0a1c28" /></linearGradient>
  <linearGradient id="th-copper" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffc9a1" /><stop offset=".5" stopColor="#e0874e" /><stop offset="1" stopColor="#a4532a" /></linearGradient>
  <linearGradient id="th-brass" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#fff0b3" /><stop offset=".5" stopColor="#e2b43c" /><stop offset="1" stopColor="#a87b12" /></linearGradient>
  <linearGradient id="th-blue" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#9cc4ff" /><stop offset="1" stopColor="#3b6fd8" /></linearGradient>
  <linearGradient id="th-red" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffb199" /><stop offset="1" stopColor="#e24b24" /></linearGradient>
  <radialGradient id="th-disc" cx=".4" cy=".35" r=".75"><stop offset="0" stopColor="#ffffff" /><stop offset=".55" stopColor="#c7cfdb" /><stop offset="1" stopColor="#7b8698" /></radialGradient>
  <radialGradient id="th-flame" cx=".5" cy=".8" r=".8"><stop offset="0" stopColor="#fff4b0" /><stop offset=".45" stopColor="#ffb02e" /><stop offset="1" stopColor="#ff4d1f" /></radialGradient>
</>

const S = { stroke: '#4a5466', strokeWidth: 1, strokeLinejoin: 'round' as const, strokeLinecap: 'round' as const }
const shadow = <ellipse cx={32} cy={44} rx={22} ry={2.6} fill="rgba(0,0,0,.16)" />

const gearPath = (cx: number, cy: number, r: number, teeth: number, depth = 3) => {
  let d = ''
  for (let i = 0; i < teeth * 2; i++) { const a0 = (i / (teeth * 2)) * Math.PI * 2, a1 = ((i + 1) / (teeth * 2)) * Math.PI * 2; const rr = i % 2 ? r - depth : r
    d += `${i ? 'L' : 'M'}${(cx + rr * Math.cos(a0)).toFixed(2)},${(cy + rr * Math.sin(a0)).toFixed(2)} L${(cx + rr * Math.cos(a1)).toFixed(2)},${(cy + rr * Math.sin(a1)).toFixed(2)} ` }
  return d + 'Z'
}
const screen = (wave: string, color = '#5cf2a8') => <g>{shadow}
  <rect x={8} y={8} width={48} height={33} rx={5} fill="url(#th-metal)" {...S} />
  <rect x={12} y={12} width={30} height={22} rx={2.5} fill="url(#th-screen)" />
  <path d="M14 23 L40 23" stroke="#1f4d63" strokeWidth={0.6} />
  <path d={wave} fill="none" stroke={color} strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" />
  <circle cx={49} cy={17} r={3} fill="url(#th-dark)" /><circle cx={49} cy={28} r={2.2} fill="#ff6b3d" stroke="#a33a18" strokeWidth={0.6} />
</g>

export const THUMBS: Record<string, () => JSX.Element> = {
  flywheel: () => <g>{shadow}
    <rect x={4} y={21} width={56} height={6} rx={2} fill="url(#th-metal)" {...S} />
    <ellipse cx={32} cy={24} rx={11} ry={19} fill="#7b8698" {...S} />
    <ellipse cx={30} cy={24} rx={11} ry={19} fill="url(#th-disc)" {...S} />
    <ellipse cx={30} cy={24} rx={6} ry={10.5} fill="none" stroke="#8e99aa" strokeWidth={1.2} />
    <ellipse cx={30} cy={24} rx={2.6} ry={4.5} fill="url(#th-dark)" />
  </g>,
  drum: () => <g>{shadow}
    <rect x={2} y={21} width={14} height={6} rx={2} fill="url(#th-metal)" {...S} />
    <rect x={14} y={6} width={40} height={36} rx={5} fill="url(#th-blue)" {...S} />
    {[20, 27, 34, 41, 48].map(x => <rect key={x} x={x} y={9} width={3} height={30} rx={1.5} fill="rgba(255,255,255,.35)" />)}
    <ellipse cx={54} cy={24} rx={5} ry={18} fill="#2f5bbf" {...S} />
    <ellipse cx={54} cy={24} rx={2} ry={5} fill="url(#th-dark)" />
  </g>,
  motor: () => <g>{shadow}
    <rect x={44} y={21} width={17} height={6} rx={2} fill="url(#th-metal)" {...S} />
    <rect x={8} y={9} width={38} height={30} rx={6} fill="url(#th-dark)" {...S} />
    {[13, 18, 23, 28, 33, 38].map(x => <rect key={x} x={x} y={11} width={2.4} height={26} rx={1.2} fill="rgba(255,255,255,.22)" />)}
    <rect x={44} y={12} width={5} height={24} rx={2} fill="url(#th-metal)" {...S} />
    <rect x={16} y={3} width={14} height={8} rx={2} fill="url(#th-metal)" {...S} />
    <circle cx={23} cy={7} r={1.6} fill="#ff6b3d" />
  </g>,
  coupling: () => <g>{shadow}
    <rect x={2} y={21} width={16} height={6} rx={2} fill="url(#th-metal)" {...S} /><rect x={46} y={21} width={16} height={6} rx={2} fill="url(#th-metal)" {...S} />
    <rect x={15} y={10} width={15} height={28} rx={3} fill="url(#th-metal)" {...S} />
    <rect x={34} y={10} width={15} height={28} rx={3} fill="url(#th-metal)" {...S} />
    <rect x={28} y={12} width={8} height={24} rx={2} fill="#ff8a3d" {...S} />
    <path d="M28 18 L36 18 M28 24 L36 24 M28 30 L36 30" stroke="#b34f12" strokeWidth={1} />
    <circle cx={22} cy={16} r={1.3} fill="#4a5466" /><circle cx={42} cy={32} r={1.3} fill="#4a5466" />
  </g>,
  shaft: () => <g>{shadow}
    <rect x={3} y={19} width={58} height={10} rx={3} fill="url(#th-metal)" {...S} />
    <rect x={10} y={17} width={5} height={14} rx={1.5} fill="url(#th-metal)" {...S} /><rect x={49} y={17} width={5} height={14} rx={1.5} fill="url(#th-metal)" {...S} />
    <path d="M26 21 L38 21" stroke="#fff" strokeWidth={1.4} strokeLinecap="round" opacity={0.8} />
    <path d="M22 10 A10 6 0 0 1 42 10" fill="none" stroke="#3f7cff" strokeWidth={2} strokeLinecap="round" /><path d="M42 10 L38 7 M42 10 L38.5 12.5" stroke="#3f7cff" strokeWidth={2} strokeLinecap="round" />
  </g>,
  gear: () => <g>{shadow}
    <path d={gearPath(24, 24, 16, 12, 3.2)} fill="url(#th-brass)" {...S} /><circle cx={24} cy={24} r={5} fill="url(#th-dark)" />
    <path d={gearPath(46, 30, 10, 9, 2.6)} fill="url(#th-metal)" {...S} /><circle cx={46} cy={30} r={3} fill="url(#th-dark)" />
  </g>,
  spring: () => <g>{shadow}
    <rect x={3} y={14} width={5} height={20} rx={1.5} fill="url(#th-metal)" {...S} /><rect x={56} y={14} width={5} height={20} rx={1.5} fill="url(#th-metal)" {...S} />
    <path d="M8 24 L12 24 C14 10 17 10 18 24 C19 38 22 38 24 24 C26 10 29 10 30 24 C31 38 34 38 36 24 C38 10 41 10 42 24 C43 38 46 38 48 24 C50 10 52 10 52 24 L56 24" fill="none" stroke="#5f6b80" strokeWidth={3.6} strokeLinecap="round" />
    <path d="M8 24 L12 24 C14 10 17 10 18 24 C19 38 22 38 24 24 C26 10 29 10 30 24 C31 38 34 38 36 24 C38 10 41 10 42 24 C43 38 46 38 48 24 C50 10 52 10 52 24 L56 24" fill="none" stroke="#d9dfe8" strokeWidth={1.6} strokeLinecap="round" />
  </g>,
  damper: () => <g>{shadow}
    <rect x={4} y={21} width={14} height={6} rx={2} fill="url(#th-metal)" {...S} />
    <rect x={16} y={12} width={30} height={24} rx={4} fill="url(#th-dark)" {...S} />
    <rect x={19} y={15} width={14} height={18} rx={2} fill="#3f7cff" opacity={0.55} />
    <rect x={44} y={21} width={17} height={6} rx={2} fill="url(#th-metal)" {...S} />
  </g>,
  torquecell: () => <g>{shadow}
    <rect x={2} y={20} width={60} height={8} rx={2.5} fill="url(#th-metal)" {...S} />
    <rect x={18} y={8} width={28} height={32} rx={5} fill="url(#th-blue)" {...S} />
    <rect x={22} y={13} width={20} height={9} rx={2} fill="url(#th-screen)" />
    <text x={32} y={20.3} textAnchor="middle" fontSize={6.5} fontWeight={700} fill="#5cf2a8" fontFamily="ui-monospace, monospace">Nm</text>
    <path d="M32 40 C32 45 40 45 44 46" fill="none" stroke="#2c3340" strokeWidth={2} strokeLinecap="round" />
  </g>,
  thermometer: () => <g>{shadow}
    <rect x={27} y={3} width={10} height={32} rx={5} fill="#ffffff" {...S} />
    <rect x={30} y={14} width={4} height={22} rx={2} fill="url(#th-red)" />
    <circle cx={32} cy={38} r={6.5} fill="url(#th-red)" {...S} />
    {[9, 14, 19, 24, 29].map(y => <path key={y} d={`M37 ${y} L41 ${y}`} stroke="#4a5466" strokeWidth={1} strokeLinecap="round" />)}
  </g>,
  room: () => <g>{shadow}
    <path d="M8 22 L32 6 L56 22 L56 42 L8 42 Z" fill="#fff7ef" {...S} />
    <path d="M5 23 L32 4 L59 23" fill="none" stroke="#ff6b3d" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" />
    <rect x={14} y={26} width={13} height={10} rx={1.5} fill="#bfe3ff" {...S} /><path d="M20.5 26 L20.5 36 M14 31 L27 31" stroke="#4a5466" strokeWidth={0.8} />
    <rect x={38} y={20} width={6} height={17} rx={3} fill="#fff" {...S} /><rect x={40} y={27} width={2} height={9} rx={1} fill="url(#th-red)" /><circle cx={41} cy={37} r={3} fill="url(#th-red)" />
  </g>,
  air: () => <g>{shadow}
    <path d="M14 34 A8 8 0 0 1 16 18 A11 11 0 0 1 37 13 A9 9 0 0 1 52 22 A7 7 0 0 1 50 34 Z" fill="#eaf6ff" {...S} />
    <path d="M18 26 C22 23 26 29 30 26 C34 23 38 29 42 26" fill="none" stroke="#18b4ec" strokeWidth={2} strokeLinecap="round" />
    <path d="M22 31 C26 28 30 34 34 31 C38 28 42 34 46 31" fill="none" stroke="#ff6b3d" strokeWidth={2} strokeLinecap="round" />
  </g>,
  wall: () => <g>{shadow}
    <rect x={10} y={6} width={44} height={36} rx={2} fill="#f2c9a8" {...S} />
    {[6, 15, 24, 33].map((y, r) => <g key={y}><path d={`M10 ${y + 9} L54 ${y + 9}`} stroke="#c9825a" strokeWidth={1} />
      {[0, 1, 2, 3].map(k => { const x = 10 + (r % 2 ? 5.5 : 0) + k * 11; return x > 10 && x < 54 ? <path key={k} d={`M${x} ${y} L${x} ${y + 9}`} stroke="#c9825a" strokeWidth={1} /> : null })}</g>)}
    <path d="M2 18 L8 18 M2 26 L8 26 M2 34 L8 34" stroke="#ff6b3d" strokeWidth={2} strokeLinecap="round" /><path d="M56 22 L62 22 M56 30 L62 30" stroke="#ff6b3d" strokeWidth={2} strokeLinecap="round" opacity={0.55} />
  </g>,
  block: () => <g>{shadow}
    <path d="M12 18 L32 9 L52 18 L52 34 L32 43 L12 34 Z" fill="url(#th-copper)" {...S} />
    <path d="M12 18 L32 27 L52 18 M32 27 L32 43" fill="none" {...S} />
    <path d="M12 18 L32 9 L52 18 L32 27 Z" fill="#ffd6b8" {...S} />
  </g>,
  bar: () => <g>{shadow}
    <path d="M6 20 L14 14 L58 14 L58 24 L50 30 L6 30 Z" fill="url(#th-copper)" {...S} />
    <path d="M6 20 L50 20 L58 14 M50 20 L50 30" fill="none" {...S} />
    <path d="M14 38 L26 38 M22 35 L26 38 L22 41" stroke="#ff6b3d" strokeWidth={2} fill="none" strokeLinecap="round" strokeLinejoin="round" />
    <path d="M34 38 L46 38 M42 35 L46 38 L42 41" stroke="#ff6b3d" strokeWidth={2} fill="none" strokeLinecap="round" strokeLinejoin="round" opacity={0.6} />
  </g>,
  flame: () => <g>{shadow}
    <rect x={12} y={34} width={40} height={7} rx={2.5} fill="url(#th-dark)" {...S} />
    <path d="M32 4 C40 14 46 20 44 28 C43 34 38 36 32 36 C26 36 21 34 20 28 C19 22 24 20 26 14 C28 19 30 20 32 20 C31 14 30 9 32 4 Z" fill="url(#th-flame)" stroke="#c4401a" strokeWidth={1} />
    <path d="M32 22 C36 26 37 30 35 33 C33 35 30 35 29 33 C28 30 30 27 32 22 Z" fill="#fff4b0" />
  </g>,
  hvac: () => <g>{shadow}
    <rect x={6} y={8} width={52} height={32} rx={5} fill="url(#th-metal)" {...S} />
    <circle cx={22} cy={24} r={11} fill="url(#th-dark)" {...S} />
    {[0, 90, 180, 270].map(a => <ellipse key={a} cx={22} cy={18} rx={2.8} ry={5.5} fill="#cfd6e0" transform={`rotate(${a + 20} 22 24)`} />)}
    <circle cx={22} cy={24} r={2} fill="#fff" />
    <rect x={38} y={13} width={15} height={7} rx={1.5} fill="url(#th-screen)" /><text x={45.5} y={18.6} textAnchor="middle" fontSize={5.5} fontWeight={700} fill="#5cf2a8" fontFamily="ui-monospace, monospace">40°</text>
    <circle cx={41} cy={29} r={3} fill="#3f7cff" /><circle cx={50} cy={29} r={3} fill="#ff6b3d" />
  </g>,
  drive: () => <g>{shadow}
    <rect x={14} y={5} width={36} height={37} rx={4} fill="url(#th-dark)" {...S} />
    {[11, 15, 19].map(y => <path key={y} d={`M19 ${y} L45 ${y}`} stroke="#8e99aa" strokeWidth={1.4} strokeLinecap="round" />)}
    <path d="M34 22 L27 32 L32 32 L29 40 L38 29 L33 29 L36 22 Z" fill="#ffc233" stroke="#c98c00" strokeWidth={0.8} />
  </g>,
  ground: () => <g>{shadow}
    <rect x={8} y={28} width={48} height={12} rx={2} fill="url(#th-dark)" {...S} />
    {[12, 20, 28, 36, 44, 52].map(x => <path key={x} d={`M${x} 40 L${x - 5} 46`} stroke="#4a5466" strokeWidth={1.2} strokeLinecap="round" />)}
    <rect x={28} y={8} width={8} height={21} rx={2} fill="url(#th-metal)" {...S} />
    <circle cx={32} cy={9} r={5} fill="url(#th-metal)" {...S} />
  </g>,
  fgen_sine: () => screen('M14 23 C18 13 21 13 24 23 C27 33 30 33 33 23 C36 13 38 13 40 23'),
  fgen_pulse: () => screen('M14 29 L18 29 L18 16 L24 16 L24 29 L30 29 L30 16 L36 16 L36 29 L40 29', '#ffc233'),
  fgen_step: () => screen('M14 29 L24 29 L24 16 L40 16', '#8ec5ff'),
  knob: () => <g>{shadow}
    <rect x={10} y={10} width={44} height={30} rx={6} fill="url(#th-metal)" {...S} />
    <circle cx={32} cy={25} r={11} fill="url(#th-dark)" {...S} />
    <circle cx={32} cy={25} r={8} fill="url(#th-disc)" />
    <path d="M32 25 L37 19" stroke="#ff6b3d" strokeWidth={2.4} strokeLinecap="round" />
    {[-60, -30, 0, 30, 60].map(a => <path key={a} d="M32 11 L32 13.5" stroke="#4a5466" strokeWidth={1.2} strokeLinecap="round" transform={`rotate(${a} 32 25)`} />)}
  </g>,
  controller: () => <g>{shadow}
    <rect x={8} y={7} width={48} height={34} rx={5} fill="url(#th-metal)" {...S} />
    <rect x={12} y={11} width={26} height={16} rx={2} fill="url(#th-screen)" />
    <path d="M14 24 C17 24 18 13 22 14 C25 15 25 20 28 19 C31 18 33 18 36 18" fill="none" stroke="#5cf2a8" strokeWidth={1.6} strokeLinecap="round" />
    <path d="M14 18 L36 18" stroke="#ffc233" strokeWidth={0.8} strokeDasharray="2 1.5" />
    <text x={47} y={21} textAnchor="middle" fontSize={7} fontWeight={800} fill="#4a5466" fontFamily="ui-rounded, system-ui, sans-serif">PID</text>
    {[15, 23, 31].map(x => <rect key={x} x={x} y={31} width={6} height={5} rx={1.5} fill="url(#th-dark)" />)}
  </g>,
  chip: () => <g>{shadow}
    {[14, 20, 26, 32, 38, 44, 50].map(x => <g key={x}><rect x={x - 1} y={5} width={2.2} height={6} fill="#b8c0cc" /><rect x={x - 1} y={37} width={2.2} height={6} fill="#b8c0cc" /></g>)}
    <rect x={9} y={10} width={46} height={28} rx={4} fill="url(#th-dark)" {...S} />
    <path d="M15 32 C20 18 26 16 49 16" fill="none" stroke="#c6a2ff" strokeWidth={2} strokeLinecap="round" />
    <circle cx={14} cy={15} r={1.6} fill="#8e99aa" />
  </g>,
  amp: () => <g>{shadow}
    <path d="M12 6 L54 24 L12 42 Z" fill="url(#th-blue)" {...S} />
    <text x={26} y={28} textAnchor="middle" fontSize={12} fontWeight={800} fill="#fff" fontFamily="ui-rounded, system-ui, sans-serif">k</text>
  </g>,
  sum: () => <g>{shadow}
    <circle cx={32} cy={24} r={16} fill="url(#th-metal)" {...S} />
    <path d="M32 15 L32 33 M23 24 L41 24" stroke="#9b5cff" strokeWidth={3.4} strokeLinecap="round" />
  </g>,
  resistor: () => <g>{shadow}
    <path d="M2 24 L14 24 M50 24 L62 24" stroke="#b8c0cc" strokeWidth={2.2} />
    <rect x={13} y={15} width={38} height={18} rx={8} fill="#f2d6a6" {...S} />
    {[20, 27, 34, 43].map((x, i) => <rect key={x} x={x} y={15} width={3} height={18} fill={['#8b4513', '#111', '#ff3b30', '#d4a017'][i]} />)}
  </g>,
  capacitor: () => <g>{shadow}
    <rect x={20} y={8} width={24} height={30} rx={6} fill="url(#th-blue)" {...S} />
    <rect x={20} y={8} width={6} height={30} rx={3} fill="rgba(255,255,255,.35)" />
    <path d="M27 38 L27 45 M37 38 L37 45" stroke="#b8c0cc" strokeWidth={2} />
  </g>,
  coil: () => <g>{shadow}
    <rect x={10} y={16} width={44} height={16} rx={4} fill="url(#th-dark)" {...S} />
    {[14, 20, 26, 32, 38, 44].map(x => <ellipse key={x} cx={x + 3} cy={24} rx={3.2} ry={10} fill="none" stroke="url(#th-copper)" strokeWidth={2.6} />)}
  </g>,
  battery: () => <g>{shadow}
    <rect x={10} y={12} width={42} height={24} rx={4} fill="url(#th-dark)" {...S} /><rect x={52} y={19} width={4} height={10} rx={1} fill="url(#th-metal)" {...S} />
    <rect x={10} y={12} width={16} height={24} rx={4} fill="#ffc233" />
    <path d="M38 24 L46 24 M42 20 L42 28" stroke="#fff" strokeWidth={2.2} strokeLinecap="round" />
  </g>,
  fan: () => <g>{shadow}
    <circle cx={32} cy={24} r={18} fill="url(#th-metal)" {...S} />
    {[0, 72, 144, 216, 288].map(a => <path key={a} d="M32 24 C30 16 33 9 38 8 C38 14 36 20 32 24 Z" fill="#18b4ec" transform={`rotate(${a} 32 24)`} />)}
    <circle cx={32} cy={24} r={3} fill="url(#th-dark)" />
  </g>,
  piston: () => <g>{shadow}
    <rect x={6} y={12} width={30} height={24} rx={4} fill="url(#th-metal)" {...S} />
    <rect x={34} y={21} width={18} height={6} rx={2} fill="url(#th-metal)" {...S} />
    <path d="M50 16 L60 24 L50 32 Z" fill="#18b4ec" {...S} />
  </g>,
  box: () => <g>{shadow}
    <path d="M14 17 L32 9 L50 17 L50 33 L32 41 L14 33 Z" fill="url(#th-metal)" {...S} />
    <path d="M14 17 L32 25 L50 17 M32 25 L32 41" fill="none" {...S} />
  </g>,
}

export function thumbKind(name: string, cls: string, comment = ''): string {
  const n = (name + ' ' + comment).toLowerCase(), c = (cls || '').split('.').pop() || ''
  const full = cls || ''
  if (/Fixed$|Ground$/.test(c)) return 'ground'
  if (/TorqueSensor/.test(c) || /\bttx\b|_ttx|torque ?(cell|transducer|sensor)/.test(n)) return 'torquecell'
  if (/TemperatureSensor/.test(c) || /probe|thermocouple|rtd\b/.test(n)) return /lag|filter/.test(n) ? 'chip' : 'thermometer'
  if (/SpeedSensor|AngleSensor/.test(c)) return 'torquecell'
  if (/Sine|Cosine/.test(c)) return 'fgen_sine'
  if (/Pulse|Square|Trapezoid/.test(c)) return 'fgen_pulse'
  if (/^Step$|Ramp/.test(c)) return 'fgen_step'
  if (/PID|^PI$|LimPID/.test(c)) return 'controller'
  if (/FirstOrder|SecondOrder|Filter|TransferFunction|Derivative/.test(c)) return 'chip'
  if (/Constant/.test(c)) return 'knob'
  if (/Gain/.test(c)) return 'amp'
  if (/Add|Feedback|Sum|Product/.test(c)) return 'sum'
  if (/Spring/.test(c) && /hold|mount|stiff/.test(n)) return 'spring'
  if (/ThermalConductor|ThermalResistor|Convection/.test(c) && !/wall|insulat|panel|skin/.test(n)) return /Convection/.test(c) ? 'fan' : 'bar'
  if (/dut|rotor|motor|actuator/.test(n) && !/gear|cpl|coupl|loss/.test(n)) return 'motor'
  if (/gear|reducer|harmonic/.test(n) || /IdealGear/.test(c)) return 'gear'
  if (/\bcpl|_cpl|coupl/.test(n)) return 'coupling'
  if (/shaft/.test(n)) return 'shaft'
  if (/load|absorber|dyno|brake/.test(n)) return 'drum'
  if (/wall|insulat|panel|skin/.test(n)) return 'wall'
  if (/\bair\b|cabin|chamber|enclosure/.test(n) || /^air/.test(name.toLowerCase())) return 'air'
  if (/lab|room|ambient|environment/.test(n) && !/sine|swing/.test(c.toLowerCase())) return 'room'
  if (/condition|hvac|chiller|cooler|heater/.test(n)) return 'hvac'
  if (/loss|dissipat/.test(n) || /PrescribedHeatFlow|FixedHeatFlow/.test(c)) return 'flame'
  if (/excit|drive|inverter|servo/.test(n) || /^Torque$|^Force$/.test(c)) return 'drive'
  if (/PrescribedTemperature|FixedTemperature/.test(c)) return 'room'
  if (/Inertia/.test(c)) return 'flywheel'
  if (/^Mass$/.test(c)) return 'block'
  if (/SpringDamper|^Spring$|Elasto/.test(c)) return 'spring'
  if (/Damper/.test(c)) return 'damper'
  if (/HeatCapacitor/.test(c)) return 'block'
  if (/ThermalConductor|ThermalResistor/.test(c)) return 'bar'
  if (/Convection|BodyRadiation/.test(c)) return 'fan'
  if (/Resistor/.test(c)) return 'resistor'
  if (/Capacitor/.test(c) && /Electrical/.test(full)) return 'capacitor'
  if (/Inductor/.test(c)) return 'coil'
  if (/Voltage|Battery|Current/.test(c) && /Sources/.test(full)) return 'battery'
  if (/EMF|DC_|Machine|Motor/.test(c)) return 'motor'
  if (/Pump|Fan/.test(c)) return 'fan'
  if (/Position|Accelerate|Move/.test(c)) return 'piston'
  return 'box'
}

export function Thumb({ kind }: { kind: string }) { return (THUMBS[kind] || THUMBS.box)() }
