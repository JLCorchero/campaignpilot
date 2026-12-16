import {AbsoluteFill, Sequence, useCurrentFrame} from 'remotion';
import {BENCH, C, F, es} from '../data';
import {EXPO, IN, INOUT, tw} from '../anim';

// Parte 1 (0-210): A/B/C con Haiku 5.5, test n = 70. Parte 2 (200-390): frontera coste-acierto, n = 30.
const BAR_X = 520;
const BAR_W = 1000;
const COLORS: Record<string, string> = {A: C.accent, B: C.blue, C: '#6B625A'};

const Bars = () => {
  const frame = useCurrentFrame();
  const out = tw(frame, 196, 212, 1, 0, IN);
  const refX = BAR_X + (BAR_W * 47.1) / 100;
  const aX = BAR_X + (BAR_W * 77.1) / 100;
  return (
    <AbsoluteFill style={{opacity: out}}>
      <div style={{position: 'absolute', left: 120, top: 96, fontFamily: F.mono, fontSize: 30, letterSpacing: '0.12em', color: C.muted}}>
        BENCHMARK · 70 ESCENARIOS DE TEST · CLAUDE HAIKU 5.5
      </div>
      <div style={{position: 'absolute', left: 120, top: 140, height: 140, overflow: 'hidden', fontFamily: F.serif, fontSize: 116, letterSpacing: '-0.03em', color: C.text, whiteSpace: 'nowrap'}}>
        <span style={{display: 'inline-block', translate: `0 ${tw(frame, 0, 26, 110, 0)}%`}}>
          Resuelve más <span style={{color: C.accent}}>sin inventar cifras</span>
        </span>
      </div>
      {BENCH.bars.map((b, i) => {
        const y = 380 + i * 150;
        const grow = tw(frame, 20 + i * 5, 70 + i * 5, 0, 1, EXPO);
        const w = (BAR_W * b.rate * grow) / 100;
        return (
          <div key={b.sys}>
            <div style={{position: 'absolute', left: 120, top: y + 4, width: 390, fontFamily: F.sans, fontSize: 32, color: C.text}}>
              <span style={{fontFamily: F.mono, fontWeight: 700, marginRight: 14}}>{b.sys}</span>
              {b.label}
            </div>
            <div style={{position: 'absolute', left: BAR_X, top: y, width: BAR_W, height: 56, borderRadius: 8, background: C.raised}} />
            <div style={{position: 'absolute', left: BAR_X, top: y, width: w, height: 56, borderRadius: 8, background: COLORS[b.sys]}} />
            <div style={{position: 'absolute', left: BAR_X + w + 20, top: y - 2, fontFamily: F.mono, fontWeight: 700, fontSize: 50, color: C.text, fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap'}}>
              {es(b.rate * grow, 1)} %
            </div>
            <div
              style={{
                position: 'absolute',
                left: 1640,
                top: y + 2,
                padding: '6px 16px',
                border: `3px solid ${b.ok ? C.ok : C.warn}`,
                borderRadius: 8,
                fontFamily: F.mono,
                fontWeight: 700,
                fontSize: 34,
                color: b.ok ? C.ok : C.warn,
                opacity: tw(frame, 110 + i * 8, 120 + i * 8, 0, 1),
                scale: tw(frame, 110 + i * 8, 124 + i * 8, 1.6, 1),
                whiteSpace: 'nowrap',
              }}
            >
              {b.ok ? '✓' : '!'} {b.err}
            </div>
          </div>
        );
      })}
      <div style={{position: 'absolute', left: 1640, top: 330, fontFamily: F.mono, fontSize: 28, letterSpacing: '0.1em', color: C.muted, opacity: tw(frame, 104, 114, 0, 1)}}>
        ERROR FÁCTICO
      </div>
      {/* Diferencia A − C con su intervalo */}
      <svg width={1920} height={1080} style={{position: 'absolute', inset: 0}}>
        <line x1={refX} x2={refX} y1={360} y2={830} stroke={C.muted} strokeWidth={2} strokeDasharray="8 8" opacity={tw(frame, 76, 90, 0, 1)} />
        <path
          d={`M ${refX} 860 L ${refX} 880 L ${aX} 880 L ${aX} 860`}
          fill="none"
          stroke={C.accent}
          strokeWidth={4}
          pathLength={1}
          strokeDasharray={1}
          strokeDashoffset={tw(frame, 84, 104, 1, 0, INOUT)}
        />
      </svg>
      <div style={{position: 'absolute', left: BAR_X, top: 900, fontFamily: F.mono, fontSize: 38, color: C.text, opacity: tw(frame, 98, 110, 0, 1), whiteSpace: 'nowrap'}}>
        <b style={{color: C.accent}}>{BENCH.r1.diff}</b> A frente a C · {BENCH.r1.ci}
      </div>
      <div style={{position: 'absolute', left: BAR_X, top: 956, fontFamily: F.mono, fontSize: 34, color: C.muted, opacity: tw(frame, 118, 130, 0, 1), whiteSpace: 'nowrap'}}>
        A: <b style={{color: C.text}}>{BENCH.costA}</b> por tarea resuelta
      </div>
    </AbsoluteFill>
  );
};

// Frontera coste-acierto (escala logarítmica de coste total de la ejecución).
const PX0 = 260;
const PX1 = 1640;
const PY0 = 900;
const PY1 = 290;
const LMIN = Math.log10(0.02);
const LMAX = Math.log10(20);
const cx = (c: number) => PX0 + ((PX1 - PX0) * (Math.log10(c) - LMIN)) / (LMAX - LMIN);
const cy = (r: number) => PY0 - ((PY0 - PY1) * r) / 100;
const front = BENCH.pareto.filter((p) => p.front);
const STORY = ['gpt-oss · C', 'Haiku · A', 'Opus · A'];
// Coste con las cifras justas para no confundir 0,0278 $ con 0,0300 $.
const usd = (c: number) => `${es(c, c < 0.1 ? 3 : 2)} $`;
const frontPath = front.map((p, i) => `${i === 0 ? 'M' : 'L'} ${cx(p.cost)} ${cy(p.rate)}`).join(' ');

const Pareto = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{opacity: tw(frame, 0, 12, 0, 1) * tw(frame, 170, 190, 1, 0, IN)}}>
      <div style={{position: 'absolute', left: 120, top: 96, fontFamily: F.mono, fontSize: 30, letterSpacing: '0.12em', color: C.muted}}>
        FRONTERA COSTE-ACIERTO · 30 ESCENARIOS · 3 MODELOS
      </div>
      <div style={{position: 'absolute', left: 120, top: 140, height: 140, overflow: 'hidden', fontFamily: F.serif, fontSize: 116, letterSpacing: '-0.03em', color: C.text, whiteSpace: 'nowrap'}}>
        <span style={{display: 'inline-block', translate: `0 ${tw(frame, 2, 28, 110, 0)}%`}}>
          En la frontera: <span style={{color: C.accent}}>el agente A</span>
        </span>
      </div>
      <svg width={1920} height={1080} style={{position: 'absolute', inset: 0}}>
        {[0, 25, 50, 75, 100].map((r) => (
          <g key={r}>
            <line x1={PX0} x2={PX1} y1={cy(r)} y2={cy(r)} stroke={C.line} strokeWidth={1.5} />
            <text x={PX0 - 20} y={cy(r) + 10} textAnchor="end" fill={C.muted} fontFamily={F.mono} fontSize={28}>
              {r} %
            </text>
          </g>
        ))}
        {[0.1, 1, 10].map((c) => (
          <text key={c} x={cx(c)} y={PY0 + 46} textAnchor="middle" fill={C.muted} fontFamily={F.mono} fontSize={28}>
            {es(c, c < 1 ? 1 : 0)} $
          </text>
        ))}
        <text x={PX1} y={PY0 + 92} textAnchor="end" fill={C.muted} fontFamily={F.mono} fontSize={28}>
          coste total de la ejecución (escala log)
        </text>
        <path d={`${frontPath} L ${cx(BENCH.pareto[6].cost)} ${PY0} L ${cx(front[0].cost)} ${PY0} Z`} fill={C.accent} opacity={0.1 * tw(frame, 70, 100, 0, 1)} />
        <path d={frontPath} fill="none" stroke={C.accent} strokeWidth={4} pathLength={1} strokeDasharray={1} strokeDashoffset={tw(frame, 50, 90, 1, 0, INOUT)} />
        {BENCH.pareto.map((p, i) => {
          const at = 14 + i * 4;
          const isA = p.id.endsWith('A');
          const r = tw(frame, at, at + 14, 0, 1, EXPO);
          const label = `${p.id} · ${es(p.rate, 1)} % · ${usd(p.cost)}`;
          const right = cx(p.cost) > 1300;
          const cached = 'cached' in p && p.cached;
          return (
            <g key={p.id} opacity={p.front ? 1 : 0.5}>
              <circle cx={cx(p.cost)} cy={cy(p.rate)} r={(p.front ? 16 : 11) * r} fill={cached ? 'none' : isA ? C.accent : p.id.endsWith('B') ? C.blue : '#8A8076'} stroke={cached ? C.blue : 'none'} strokeWidth={3} strokeDasharray={cached ? '4 4' : undefined} />
              {cached ? (
                <text x={cx(p.cost) + 20} y={cy(p.rate) - 14} fill={C.warn} fontFamily={F.mono} fontWeight={700} fontSize={30} opacity={r}>
                  *
                </text>
              ) : null}
              {STORY.includes(p.id) ? (
                <text
                  x={cx(p.cost) + (right ? -26 : 26)}
                  y={cy(p.rate) - 22}
                  textAnchor={right ? 'end' : 'start'}
                  fill={C.text}
                  fontFamily={F.mono}
                  fontWeight={700}
                  fontSize={32}
                  opacity={tw(frame, 90 + i * 3, 104 + i * 3, 0, 1)}
                >
                  {label}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
      {/* Aviso de caché en la zona vacía del gráfico (coste alto, acierto bajo) */}
      <div style={{position: 'absolute', right: 1920 - PX1 + 20, top: 730, textAlign: 'right', fontFamily: F.mono, fontSize: 26, lineHeight: 1.45, color: C.muted, opacity: tw(frame, 110, 124, 0, 1)}}>
        <span style={{color: C.warn}}>*</span> gpt-oss · B ({es(BENCH.pareto[0].rate, 1)} % · {usd(BENCH.pareto[0].cost)}): coste infravalorado
        <br />
        por reutilizar la caché; no se traza en la frontera (ver BENCHMARK.md)
      </div>
    </AbsoluteFill>
  );
};

export const Bench = () => (
  <AbsoluteFill>
    <Sequence name="A/B/C" durationInFrames={212} layout="none">
      <Bars />
    </Sequence>
    <Sequence name="Frontera" from={200} layout="none">
      <Pareto />
    </Sequence>
  </AbsoluteFill>
);
