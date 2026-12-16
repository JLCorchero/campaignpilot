import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {C, F} from '../data';
import {EXPO, INOUT, tw} from '../anim';

// Cierre: logo {∿} dibujado, nombre del proyecto y firma.
export const Close = () => {
  const frame = useCurrentFrame();
  const draw = tw(frame, 4, 30, 1, 0, INOUT);
  const pulse = tw(frame, 20, 40, 1, 0, EXPO);
  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center'}}>
      <div style={{display: 'flex', alignItems: 'center', gap: 48, marginTop: -120}}>
        <svg viewBox="0 0 48 48" width={220} height={220} style={{scale: tw(frame, 0, 30, 1.4, 1)}}>
          <path d="M14 11c-2.6 0-3.5 1.8-3.5 4.4v5c0 1.6-1.1 2.6-2.7 3.1 1.6.5 2.7 1.5 2.7 3.1v5C10.5 34.2 11.4 36 14 36" fill="none" stroke={C.text} strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.6} pathLength={1} strokeDasharray={1} strokeDashoffset={draw} opacity={frame >= 4 ? 1 : 0} />
          <path d="M34 11c2.6 0 3.5 1.8 3.5 4.4v5c0 1.6 1.1 2.6 2.7 3.1-1.6.5-2.7 1.5-2.7 3.1v5C37.5 34.2 36.6 36 34 36" fill="none" stroke={C.text} strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.6} pathLength={1} strokeDasharray={1} strokeDashoffset={draw} opacity={frame >= 4 ? 1 : 0} />
          <path d="M15 24h3.5l2.5-7 4 14 2.5-7H33" fill="none" stroke={C.accent} strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} pathLength={1} strokeDasharray={1} strokeDashoffset={pulse} opacity={frame >= 20 ? 1 : 0} />
        </svg>
        <div style={{fontFamily: F.serif, fontSize: 190, lineHeight: 1.15, letterSpacing: '-0.025em', color: C.text, clipPath: `inset(-10% ${tw(frame, 26, 52, 100, 0)}% -25% 0)`}}>
          Campaign<span style={{color: C.accent}}>Pilot</span>
        </div>
      </div>
      <div style={{position: 'absolute', top: 700, width: '100%', textAlign: 'center', overflow: 'hidden', height: 70}}>
        <span style={{display: 'inline-block', fontFamily: F.sans, fontSize: 52, color: C.text, translate: `0 ${tw(frame, 56, 80, 110, 0)}%`}}>
          Jose Luis Corchero <span style={{color: C.accent}}>·</span> AI/ML Engineer
        </span>
      </div>
      <div style={{position: 'absolute', top: 790, width: '100%', textAlign: 'center', overflow: 'hidden', height: 60}}>
        <span style={{display: 'inline-block', fontFamily: F.mono, fontSize: 40, color: C.muted, translate: `0 ${tw(frame, 66, 90, 110, 0)}%`}}>
          <span style={{color: C.text}}>campaingpilot.vercel.app</span> <span style={{color: C.accent}}>·</span> github.com/JLCorchero
        </span>
      </div>
    </AbsoluteFill>
  );
};
