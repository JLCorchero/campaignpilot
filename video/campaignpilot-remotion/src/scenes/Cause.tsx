import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {C, CONV_WEEKS, CVR, EV, F, es} from '../data';
import {EXPO, IN, INOUT, tw} from '../anim';

// Diagnóstico: las conversiones se hunden en W48; el CPC apenas se mueve.
const BX = 120;
const BW = 64;
const GAP = 22;
const BASE = 900;
const HMAX = 470; // 320 conversiones
const h = (v: number) => (HMAX * v) / 320;

export const Cause = () => {
  const frame = useCurrentFrame();
  const out = tw(frame, 250, 270, 1, 0, IN);
  const lastDrop = tw(frame, 60, 84, 0, 116, EXPO);

  // CVR: pendiente de 1,9 % a 0,8 %.
  const sx0 = 1160;
  const sx1 = 1720;
  const sy = (v: number) => 820 - v * 200;
  const slope = tw(frame, 110, 140, 0, 1, INOUT);

  return (
    <AbsoluteFill style={{opacity: out}}>
      <div style={{position: 'absolute', left: BX, top: 96, fontFamily: F.mono, fontSize: 30, letterSpacing: '0.12em', color: C.muted, opacity: tw(frame, 0, 12, 0, 1)}}>
        DIAGNÓSTICO DEL AGENTE · sc_007
      </div>
      <div style={{position: 'absolute', left: BX, top: 140, height: 130, overflow: 'hidden', fontFamily: F.serif, fontSize: 110, letterSpacing: '-0.03em', color: C.text, whiteSpace: 'nowrap'}}>
        <span style={{display: 'inline-block', translate: `0 ${tw(frame, 4, 30, 110, 0)}%`}}>
          No es el clic: <span style={{color: C.accent}}>se hunde la conversión</span>
        </span>
      </div>

      {/* Conversiones semanales W40-W48 */}
      <svg width={1920} height={1080} style={{position: 'absolute', inset: 0}}>
        <line x1={BX} x2={BX + CONV_WEEKS.length * (BW + GAP)} y1={BASE} y2={BASE} stroke={C.line} strokeWidth={2} />
        {CONV_WEEKS.map((d, i) => {
          const last = i === CONV_WEEKS.length - 1;
          const grow = last ? 1 : tw(frame, 10 + i * 4, 40 + i * 4, 0, 1);
          const v = last ? lastDrop : d.v;
          const hh = h(v) * grow;
          const x = BX + i * (BW + GAP);
          return (
            <g key={d.wk}>
              <rect x={x} y={BASE - hh} width={BW} height={hh} rx={6} fill={last ? C.accent : '#4A423B'} />
              <text x={x + BW / 2} y={BASE + 40} textAnchor="middle" fill={C.muted} fontFamily={F.mono} fontSize={26}>
                {d.wk}
              </text>
            </g>
          );
        })}
        <text x={BX + 8 * (BW + GAP) + BW / 2} y={BASE - h(lastDrop) - 24} textAnchor="middle" fill={C.text} fontFamily={F.mono} fontWeight={700} fontSize={34} opacity={tw(frame, 70, 84, 0, 1)}>
          {Math.round(lastDrop)}
        </text>
      </svg>
      <div style={{position: 'absolute', left: BX, top: 990, fontFamily: F.mono, fontSize: 30, color: C.muted, opacity: tw(frame, 30, 44, 0, 1)}}>
        CONVERSIONES SEMANALES · META
      </div>
      <div
        style={{
          position: 'absolute',
          left: 760,
          top: 380,
          padding: '14px 24px',
          border: `3px solid ${C.accent}`,
          borderRadius: 12,
          background: C.surface,
          fontFamily: F.mono,
          fontWeight: 700,
          fontSize: 48,
          color: C.accent,
          opacity: tw(frame, 84, 96, 0, 1),
          scale: tw(frame, 84, 100, 1.5, 1),
        }}
      >
        {EV.convDelta}
        <span style={{fontSize: 28, fontWeight: 400, color: C.muted, marginLeft: 14}}>ev_11</span>
      </div>

      {/* CVR */}
      <div style={{position: 'absolute', left: sx0, top: 330, fontFamily: F.mono, fontSize: 30, letterSpacing: '0.12em', color: C.muted, opacity: tw(frame, 100, 112, 0, 1)}}>
        CVR · W47 → W48
      </div>
      <svg width={1920} height={1080} style={{position: 'absolute', inset: 0, opacity: tw(frame, 100, 112, 0, 1)}}>
        <line x1={sx0} y1={sy(CVR.prev)} x2={sx0 + (sx1 - sx0) * slope} y2={sy(CVR.prev) + (sy(CVR.now) - sy(CVR.prev)) * slope} stroke={C.accent} strokeWidth={6} strokeLinecap="round" />
        <circle cx={sx0} cy={sy(CVR.prev)} r={14} fill={C.text} />
        {slope >= 1 ? <circle cx={sx1} cy={sy(CVR.now)} r={14} fill={C.accent} /> : null}
        <text x={sx0} y={sy(CVR.prev) - 34} fill={C.text} fontFamily={F.mono} fontWeight={700} fontSize={44}>
          {es(CVR.prev, 1)} %
        </text>
        <text x={sx1} y={sy(CVR.now) + 64} textAnchor="end" fill={C.accent} fontFamily={F.mono} fontWeight={700} fontSize={44} opacity={tw(frame, 136, 146, 0, 1)}>
          {es(CVR.now, 1)} %
        </text>
      </svg>
      <div style={{position: 'absolute', left: 1440, top: 470, fontFamily: F.mono, fontWeight: 700, fontSize: 48, color: C.accent, opacity: tw(frame, 146, 158, 0, 1)}}>
        {EV.cvrDelta}
        <span style={{fontSize: 28, fontWeight: 400, color: C.muted, marginLeft: 14}}>ev_19</span>
      </div>

      {/* CPC: apenas cambia */}
      <div
        style={{
          position: 'absolute',
          left: sx0,
          top: 820,
          width: 600,
          padding: '20px 26px',
          border: `1px solid ${C.line}`,
          borderRadius: 12,
          background: C.surface,
          opacity: tw(frame, 170, 184, 0, 1),
          translate: `0 ${tw(frame, 170, 190, 30, 0)}px`,
        }}
      >
        <div style={{fontFamily: F.mono, fontSize: 28, color: C.muted, letterSpacing: '0.1em'}}>CPC · ev_14 → ev_13</div>
        <div style={{marginTop: 10, fontFamily: F.mono, fontWeight: 700, fontSize: 46, color: C.text}}>
          {EV.cpcPrev} → {EV.cpcNow}
        </div>
        <div style={{marginTop: 6, fontFamily: F.sans, fontSize: 32, color: C.muted}}>solo explica una parte</div>
      </div>
    </AbsoluteFill>
  );
};
