// CodeMirror 6 setup for SysML v2: highlighting, diagnostics pushed from Launch's analyser, completion of keywords,
// names in the workspace, ISQ value types and units, and an API the studio uses to reveal and replace text.
import { EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection } from '@codemirror/view'
import { EditorState, Compartment } from '@codemirror/state'
import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands'
import { StreamLanguage, syntaxHighlighting, HighlightStyle, bracketMatching, indentOnInput, foldGutter, foldKeymap } from '@codemirror/language'
import { lintGutter, setDiagnostics, type Diagnostic } from '@codemirror/lint'
import { autocompletion, type CompletionContext, completionKeymap, closeBrackets } from '@codemirror/autocomplete'
import { searchKeymap, highlightSelectionMatches } from '@codemirror/search'
import { tags as t } from '@lezer/highlight'

export const KEYWORDS = ['package', 'import', 'private', 'public', 'protected', 'part', 'attribute', 'port', 'item', 'connection', 'interface', 'action',
  'state', 'requirement', 'constraint', 'calc', 'use', 'case', 'analysis', 'verification', 'allocation', 'occurrence', 'enum', 'flow', 'view',
  'viewpoint', 'concern', 'metadata', 'def', 'abstract', 'ref', 'in', 'out', 'inout', 'end', 'connect', 'to', 'from', 'bind', 'satisfy', 'verify',
  'allocate', 'by', 'subject', 'actor', 'objective', 'require', 'assume', 'assert', 'include', 'perform', 'exhibit', 'first', 'then', 'succession',
  'transition', 'accept', 'send', 'via', 'entry', 'exit', 'do', 'if', 'else', 'while', 'loop', 'until', 'merge', 'decide', 'fork', 'join', 'return',
  'doc', 'comment', 'about', 'alias', 'for', 'specializes', 'subsets', 'redefines', 'references', 'defined', 'true', 'false', 'null', 'and', 'or',
  'not', 'xor', 'implies', 'variation', 'variant', 'individual', 'snapshot', 'timeslice', 'event', 'message', 'of', 'new', 'default', 'frame', 'render', 'expose', 'filter']
const KW = new Set(KEYWORDS)
export const UNITS = ['kg', 'g', 'm', 'mm', 'um', 'km', 's', 'ms', 'us', 'min', 'h', 'N', 'kN', 'N*m', 'kN*m', 'N*m/rad', 'W', 'kW', 'J', 'kJ', 'Hz', 'kHz',
  'rad', 'deg', 'mrad', 'rad/s', 'rpm', 'm/s', 'm/s^2', 'kg*m^2', 'Pa', 'kPa', 'MPa', 'GPa', 'bar', 'V', 'A', 'mA', 'K', "'°C'", 'W/K', 'J/K', 'L', '%']
export const VALUE_TYPES = ['MassValue', 'LengthValue', 'DurationValue', 'SpeedValue', 'ForceValue', 'TorqueValue', 'PowerValue', 'EnergyValue',
  'FrequencyValue', 'AngularVelocityValue', 'MomentOfInertiaValue', 'PressureValue', 'ThermodynamicTemperatureValue', 'ElectricCurrentValue',
  'ElectricPotentialValue', 'HeatCapacityValue', 'ThermalConductanceValue', 'Real', 'Integer', 'Boolean', 'String']

type St = { comment: boolean; afterDef: boolean }
const sysml = StreamLanguage.define<St>({
  name: 'sysml',
  startState: () => ({ comment: false, afterDef: false }),
  token(stream, st) {
    if (st.comment) { if (stream.skipTo('*/')) { stream.match('*/'); st.comment = false } else stream.skipToEnd(); return 'comment' }
    if (stream.eatSpace()) return null
    if (stream.match('//') && !stream.match('*', false)) { stream.skipToEnd(); return 'lineComment' }
    if (stream.match('/*') || stream.match('//*')) { st.comment = true; if (stream.skipTo('*/')) { stream.match('*/'); st.comment = false } else stream.skipToEnd(); return 'comment' }
    if (stream.match(/^<'[^']*'>/) || stream.match(/^<[A-Za-z_][\w.-]*>/)) return 'meta'
    if (stream.match(/^"(?:[^"\\]|\\.)*"/)) return 'string'
    if (stream.match(/^'(?:[^'\\]|\\.)*'/)) { const w = st.afterDef; st.afterDef = false; return w ? 'typeName' : 'variableName' }
    if (stream.match(/^\[[^\]\d*.][^\]]*\]/)) return 'unit'
    if (stream.match(/^(\d+\.\d+|\d+|\.\d+)([eE][+-]?\d+)?/)) return 'number'
    const w = stream.match(/^[A-Za-z_]\w*/) as RegExpMatchArray | null
    if (w) {
      const s = w[0]
      if (KW.has(s)) { st.afterDef = s === 'def'; return 'keyword' }
      if (st.afterDef) { st.afterDef = false; return 'typeName' }
      return /^[A-Z]/.test(s) ? 'typeName' : 'variableName'
    }
    if (stream.match(/^(:>>|:>|::>|::|:=|==|!=|<=|>=|->|\.\.)/)) return 'operator'
    stream.next(); return 'punctuation'
  },
  tokenTable: { unit: t.unit, meta: t.meta, lineComment: t.lineComment },
  languageData: { commentTokens: { line: '//', block: { open: '/*', close: '*/' } }, closeBrackets: { brackets: ['(', '[', '{', '"'] } },
})

const style = HighlightStyle.define([
  { tag: t.keyword, color: 'var(--sx-kw, #8a3ffc)', fontWeight: '600' },
  { tag: t.typeName, color: 'var(--sx-type, #0f6b5c)' },
  { tag: t.variableName, color: 'var(--ink)' },
  { tag: [t.comment, t.lineComment], color: 'var(--ink-3)', fontStyle: 'italic' },
  { tag: t.string, color: '#b35c00' },
  { tag: t.number, color: '#1f5fbf' },
  { tag: t.unit, color: '#1f5fbf', fontWeight: '600' },
  { tag: t.meta, color: '#c2185b' },
  { tag: t.operator, color: 'var(--ink-2)' },
])

const theme = EditorView.theme({
  '&': { height: '100%', fontSize: '12.5px', background: 'var(--surface)' },
  '.cm-scroller': { fontFamily: 'var(--mono)', lineHeight: '1.55' },
  '.cm-gutters': { background: 'var(--surface-2)', color: 'var(--ink-4)', border: 'none' },
  '.cm-activeLine': { background: 'color-mix(in srgb, var(--accent-soft) 60%, transparent)' },
  '.cm-activeLineGutter': { background: 'var(--surface-3)' },
  '.cm-content': { caretColor: 'var(--ink)' },
  '.cm-flash': { background: 'color-mix(in srgb, #e8b94a 45%, transparent)' },
})

export type Sym = { label: string; kind: string }

export function makeEditor(parent: HTMLElement, doc: string, opts: { onChange: (s: string) => void; onSave: () => void; symbols: () => Sym[]; readOnly?: boolean; onCursor?: (line: number, col: number) => void }) {
  const ro = new Compartment()
  const complete = (ctx: CompletionContext) => {
    const unit = ctx.matchBefore(/\[[^\]\s]*/)
    if (unit) return { from: unit.from + 1, options: UNITS.map(u => ({ label: u, type: 'constant', detail: 'unit' })) }
    const w = ctx.matchBefore(/[A-Za-z_]\w*/)
    if (!w || (w.from === w.to && !ctx.explicit)) return null
    const syms = opts.symbols()
    return {
      from: w.from, validFor: /^\w*$/,
      options: [
        ...KEYWORDS.map(k => ({ label: k, type: 'keyword' })),
        ...syms.map(s => ({ label: s.label, type: s.kind.includes('def') ? 'type' : 'variable', detail: s.kind })),
        ...VALUE_TYPES.map(v => ({ label: v, type: 'type', detail: 'ISQ' })),
      ],
    }
  }
  const view = new EditorView({
    parent,
    state: EditorState.create({
      doc,
      extensions: [
        lineNumbers(), highlightActiveLineGutter(), foldGutter(), history(), drawSelection(), indentOnInput(), bracketMatching(), closeBrackets(),
        highlightActiveLine(), highlightSelectionMatches(), lintGutter(), sysml, syntaxHighlighting(style), theme,
        autocompletion({ override: [complete], activateOnTyping: true }),
        keymap.of([{ key: 'Mod-s', preventDefault: true, run: () => { opts.onSave(); return true } }, indentWithTab, ...defaultKeymap, ...historyKeymap, ...foldKeymap, ...completionKeymap, ...searchKeymap]),
        ro.of(EditorState.readOnly.of(!!opts.readOnly)),
        EditorView.updateListener.of(u => {
          if (u.docChanged) opts.onChange(u.state.doc.toString())
          if (u.selectionSet && opts.onCursor) { const p = u.state.selection.main.head; const l = u.state.doc.lineAt(p); opts.onCursor(l.number, p - l.from + 1) }
        }),
      ],
    }),
  })
  return {
    view,
    setText(s: string) { if (s !== view.state.doc.toString()) view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: s } }) },
    text: () => view.state.doc.toString(),
    setDiagnostics(ds: { line: number; col: number; endLine: number; endCol: number; severity: string; message: string }[]) {
      const doc = view.state.doc
      const off = (l: number, c: number) => { const ln = doc.line(Math.max(1, Math.min(l, doc.lines))); return Math.min(ln.from + Math.max(0, c - 1), ln.to) }
      const out: Diagnostic[] = ds.map(d => {
        let from = off(d.line, d.col), to = off(d.endLine, d.endCol)
        if (to <= from) to = Math.min(doc.length, from + 1)
        return { from, to, severity: d.severity === 'error' ? 'error' : d.severity === 'warning' ? 'warning' : 'info', message: d.message }
      })
      view.dispatch(setDiagnostics(view.state, out))
    },
    reveal(line: number, select?: [number, number]) {
      const doc = view.state.doc
      const ln = doc.line(Math.max(1, Math.min(line, doc.lines)))
      const sel = select ? { anchor: Math.min(select[0], doc.length), head: Math.min(select[1], doc.length) } : { anchor: ln.from }
      view.dispatch({ selection: sel, effects: EditorView.scrollIntoView(sel.anchor, { y: 'center' }) })
      view.focus()
    },
    setReadOnly(v: boolean) { view.dispatch({ effects: ro.reconfigure(EditorState.readOnly.of(v)) }) },
    destroy() { view.destroy() },
  }
}
export type Editor = ReturnType<typeof makeEditor>
