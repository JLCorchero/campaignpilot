import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {C, CPA_WEEKS, EV, F, es} from '../data';
import {EXPO, IN, INOUT, tw} from '../anim';

// Gráfico de CPA semanal de Meta: visible desde el primer fotograma.
const X0 = 150;
const X1 = 1520;
const Y0 = 900; // 0 €
const YMAX = 230; // 65 €
const VMAX = 65;
const N = CPA_WEEKS.length;
const px = (i: number) => X0 + ((X1 - X0) * i) / (N - 1);
const py = (v: number) => Y0 - ((Y0 - YMAX) * v) / VMAX;

const points = CPA_WEEKS.map((d, i) => [px(i), py(d.v)] as const);
const flatPath = points
  .slice(0, N - 1)
  .map(([x, y], i) => `${i === 0 ? 'M' : 'L'} ${x} ${y}`)
  .join(' ');
const [x47, y47] = points[N - 2];
const [x48, y48] = points[N - 1];

export const Hook = () => {
  const frame = useCurrentFrame();

  const flatDraw = tw(frame, 0, 45, 0.3, 1, EXPO);
  const spike = tw(frame, 70, 92, 0, 1, EXPO);
  const spikeX = x47 + (x48 - x47) * spike;
  const spikeY = y47 + (y48 - y47) * spike;
  const counter = 22.7 + (60.24 - 22.7) * spike;
  const shake = frame >= 88 && frame < 100 ? Math.sin(frame * 2.7) * (100 - frame) * 0.9 : 0;
  const punch = frame < 86 ? 1 : tw(frame, 86, 110, 1.06, 1, EXPO);
  const dim = tw(frame, 120, 140, 1, 0.35, INOUT);
  const exitZoom = tw(frame, 200, 240, 1, 5, IN);
  const exitFade = tw(frame, 222, 240, 1, 0, IN);

  const qShow = tw(frame, 122, 150, 0, 1);
  const qWords = ['¿Por', 'qué', 'subió', 'el', 'CPA', 'en', 'Meta?'];

  return (
    <AbsoluteFill style={{opacity: exitFade}}>
      <AbsoluteFill
        style={{
          scale: exitZoom * punch,
          transformOrigin: `${x48}px ${y48}px`,
          translate: `${shake}px ${shake * 0.4}px`,
        }}
      >
        <div
          style={{
            position: 'absolute',
            left: X0,
            top: 110,
            fontFamily: F.mono,
            fontSize: 30,
            letterSpacing: '0.12em',
            color: C.muted,
            opacity: dim,
          }}
        >
          CPA SEMANAL · META · W30 → W48
        </div>
        <svg width={1920} height={1080} style={{position: 'absolute', inset: 0, opacity: dim}}>
          {[0, 20, 40, 60].map((v) => (
            <g key={v}>
              <line x1={X0} x2={X1} y1={py(v)} y2={py(v)} stroke={C.line} strokeWidth={1.5} />
              <text x={X0 - 24} y={py(v) + 10} textAnchor="end" fill={C.muted} fontFamily={F.mono} fontSize={28}>
                {v} €
              </text>
            </g>
          ))}
          <path
            d={flatPath}
            fill="none"
            stroke={C.text}
            strokeWidth={5}
            strokeLinejoin="round"
            strokeLinecap="round"
            pathLength={1}
            strokeDasharray={1}
            strokeDashoffset={1 - flatDraw}
          />
          {spike > 0 ? (
            <line x1={x47} y1={y47} x2={spikeX} y2={spikeY} stroke={C.accent} strokeWidth={7} strokeLinecap="round" />
          ) : null}
          {flatDraw >= 1 ? <circle cx={x47} cy={y47} r={10} fill={C.text} /> : null}
          {spike > 0 ? (
            <>
              <circle cx={spikeX} cy={spikeY} r={60 * spike} fill={C.accent} opacity={0.18 * (1 - tw(frame, 92, 130, 0, 1))} />
              <circle cx={spikeX} cy={spikeY} r={14} fill={C.accent} />
            </>
          ) : null}
          <text x={x47} y={y47 + 60} textAnchor="middle" fill={C.muted} fontFamily={F.mono} fontSize={28} opacity={tw(frame, 40, 54, 0, 1)}>
            W47 · {EV.cpaPrev}
          </text>
        </svg>
        <div
          style={{
            position: 'absolute',
            right: 90,
            top: 160,
            textAlign: 'right',
            fontFamily: F.mono,
            fontWeight: 700,
            fontSize: 150,
            lineHeight: 1,
            color: spike > 0 ? C.accent : C.text,
            fontVariantNumeric: 'tabular-nums',
            opacity: tw(frame, 0, 12, 0.6, 1) * (0.35 + 0.65 * (1 - (1 - dim) * 0.6)),
          }}
        >
          {es(counter, 2)} €
          <div style={{fontSize: 30, fontWeight: 400, color: C.muted, marginTop: 14, letterSpacing: '0.08em'}}>
            {spike > 0.99 ? 'W48 · ev_1' : 'W47 · ev_2'}
          </div>
        </div>
      </AbsoluteFill>
      <div
        style={{
          position: 'absolute',
          left: 0,
          right: 0,
          top: 470,
          display: 'flex',
          justifyContent: 'center',
          gap: 34,
          fontFamily: F.serif,
          fontSize: 150,
          letterSpacing: '-0.03em',
          color: C.text,
          opacity: qShow * exitFade,
          overflow: 'hidden',
          height: 190,
        }}
      >
        {qWords.map((w, i) => (
          <span
            key={w}
            style={{
              display: 'inline-block',
              color: w === 'CPA' || w === 'Meta?' ? C.accent : C.text,
              translate: `0 ${tw(frame, 124 + i * 4, 150 + i * 4, 110, 0)}%`,
            }}
          >
            {w}
          </span>
        ))}
      </div>
    </AbsoluteFill>
  );
};
