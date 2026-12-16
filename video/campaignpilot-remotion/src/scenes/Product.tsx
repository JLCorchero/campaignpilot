import {AbsoluteFill, Img, staticFile, useCurrentFrame} from 'remotion';
import {C, F} from '../data';
import {EXPO, IN, tw} from '../anim';

// Destello de producto (3 s): capturas reales de la app, Analista y luego Benchmark, en perspectiva suave.
const Shot = ({src, at}: {src: string; at: number}) => {
  const frame = useCurrentFrame();
  const enter = tw(frame, at, at + 22, 0, 1, EXPO);
  return (
    <Img
      src={staticFile(src)}
      style={{
        position: 'absolute',
        left: 260,
        top: 200,
        width: 1400,
        borderRadius: 18,
        border: `1px solid ${C.line}`,
        boxShadow: '0 60px 120px rgba(0,0,0,0.55), 0 0 0 1px rgba(255,90,31,0.08)',
        opacity: enter,
        translate: `${(1 - enter) * 520}px ${(1 - enter) * 40}px ${(1 - enter) * -300}px`,
        rotate: `y ${-14 + tw(frame, at, at + 90, 4, 0)}deg`,
      }}
    />
  );
};

export const Product = () => {
  const frame = useCurrentFrame();
  const out = tw(frame, 78, 90, 1, 0, IN);
  // La primera captura retrocede cuando entra la segunda.
  const back = tw(frame, 44, 66, 0, 1, EXPO);
  return (
    <AbsoluteFill style={{opacity: out, perspective: 2200}}>
      <div style={{position: 'absolute', left: 120, top: 96, fontFamily: F.mono, fontSize: 30, letterSpacing: '0.12em', color: C.muted, opacity: tw(frame, 0, 10, 0, 1)}}>
        LA APP REAL · <span style={{color: C.text}}>CAMPAINGPILOT.VERCEL.APP</span>
      </div>
      <AbsoluteFill style={{transformStyle: 'preserve-3d', scale: tw(frame, 0, 90, 1, 1.04)}}>
        <div style={{position: 'absolute', inset: 0, transformStyle: 'preserve-3d', opacity: 1 - back * 0.65, translate: `${-back * 220}px ${-back * 30}px ${-back * 260}px`}}>
          <Shot src="ui/02_resultado.png" at={0} />
        </div>
        <Shot src="ui/05_bench.png" at={44} />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
