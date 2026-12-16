import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {C, EV, F} from '../data';
import {EXPO, IN, tw} from '../anim';

// El LLM escribe marcadores; las herramientas ponen las cifras y el verificador las comprueba.
type Seg = {t: string} | {ev: string; v: string};
const SENTENCE: Seg[] = [
  {t: 'El CPA de Meta en 2026-W48 aumentó a '},
  {ev: 'ev_1', v: EV.cpaNow},
  {t: ' frente a '},
  {ev: 'ev_2', v: EV.cpaPrev},
  {t: ', con una caída de conversiones de '},
  {ev: 'ev_11', v: EV.convDelta},
  {t: ' y del CVR de '},
  {ev: 'ev_19', v: EV.cvrDelta},
  {t: '.'},
];

const STEPS = ['detect_anomalies', 'compare_periods ×2', 'verificador'];

const Chip = ({ev, v, at}: {ev: string; v: string; at: number}) => {
  const frame = useCurrentFrame();
  const flip = tw(frame, at, at + 10, 0, 1, EXPO);
  const showValue = flip >= 0.5;
  // Micro-pop táctil al girar a ✓.
  const pop = frame < at + 10 ? tw(frame, at + 2, at + 10, 1, 1.07, EXPO) : tw(frame, at + 10, at + 20, 1.07, 1, EXPO);
  return (
    <span
      style={{
        display: 'inline-block',
        margin: '0 6px',
        padding: '0 12px',
        borderRadius: 8,
        fontFamily: F.mono,
        fontWeight: 700,
        color: showValue ? C.text : C.accent,
        background: showValue ? 'rgba(34,197,94,0.12)' : 'rgba(255,90,31,0.14)',
        borderBottom: `3px solid ${showValue ? C.ok : C.accent}`,
        rotate: `x ${showValue ? (1 - flip) * 180 : flip * 180}deg`,
        scale: pop,
      }}
    >
      {showValue ? v : `{${ev}}`}
      {showValue ? <span style={{color: C.ok, marginLeft: 10, fontSize: '0.8em'}}>✓</span> : null}
    </span>
  );
};

export const Engine = () => {
  const frame = useCurrentFrame();
  const out = tw(frame, 222, 240, 1, 0, IN);
  const chipAt = [96, 108, 120, 132];
  let chip = 0;

  return (
    <AbsoluteFill style={{opacity: out, perspective: 1600}}>
      <div style={{position: 'absolute', left: 120, top: 96, fontFamily: F.mono, fontSize: 30, letterSpacing: '0.12em', color: C.muted, opacity: tw(frame, 0, 12, 0, 1)}}>
        CÓMO RESPONDE EL AGENTE
      </div>
      <div style={{position: 'absolute', left: 120, top: 140, height: 140, overflow: 'hidden', fontFamily: F.serif, fontSize: 120, letterSpacing: '-0.03em', color: C.text, whiteSpace: 'nowrap'}}>
        <span style={{display: 'inline-block', translate: `0 ${tw(frame, 2, 28, 110, 0)}%`}}>
          <span style={{color: C.accent}}>Ninguna cifra</span> sale del LLM
        </span>
      </div>

      {/* Traza real de sc_007: detect_anomalies, compare_periods dos veces y el verificador */}
      <div style={{position: 'absolute', left: 120, top: 330, display: 'flex', alignItems: 'center', gap: 18}}>
        {STEPS.map((s, i) => {
          const at = 20 + i * 14;
          const isVer = s === 'verificador';
          return (
            <div key={`${s}-${i}`} style={{display: 'flex', alignItems: 'center', gap: 18, opacity: tw(frame, at, at + 10, 0, 1), translate: `${tw(frame, at, at + 16, -30, 0)}px 0`}}>
              <div
                style={{
                  padding: '16px 24px',
                  borderRadius: 10,
                  border: `2px solid ${isVer ? C.ok : C.line}`,
                  background: C.surface,
                  fontFamily: F.mono,
                  fontSize: 32,
                  color: isVer ? C.ok : C.text,
                }}
              >
                {isVer ? '✓ verificador' : s}
              </div>
              {i < STEPS.length - 1 ? <div style={{width: 40, height: 3, background: C.accent, scale: `${tw(frame, at + 8, at + 16, 0, 1)} 1`, transformOrigin: 'left'}} /> : null}
            </div>
          );
        })}
      </div>

      {/* Frase del agente con marcadores que se convierten en cifras verificadas */}
      <div
        style={{
          position: 'absolute',
          left: 120,
          top: 480,
          width: 1680,
          padding: '40px 48px',
          borderRadius: 16,
          border: `1px solid ${C.line}`,
          background: C.surface,
          fontFamily: F.sans,
          fontSize: 50,
          lineHeight: 1.6,
          color: C.text,
          opacity: tw(frame, 70, 84, 0, 1),
          rotate: `x ${tw(frame, 70, 96, 25, 0)}deg`,
        }}
      >
        {SENTENCE.map((s, i) => {
          if ('t' in s) return <span key={i}>{s.t}</span>;
          const at = chipAt[chip++];
          return <Chip key={i} ev={s.ev} v={s.v} at={at} />;
        })}
      </div>

      <div
        style={{
          position: 'absolute',
          left: 120,
          top: 880,
          padding: '14px 26px',
          border: `4px solid ${C.warn}`,
          borderRadius: 10,
          fontFamily: F.mono,
          fontWeight: 700,
          fontSize: 36,
          color: C.warn,
          rotate: '-2deg',
          opacity: tw(frame, 160, 170, 0, 1),
          scale: tw(frame, 160, 176, 1.6, 1),
        }}
      >
        REVISAR LA LANDING EN META · REQUIERE APROBACIÓN HUMANA
      </div>
    </AbsoluteFill>
  );
};
