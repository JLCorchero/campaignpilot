import {AbsoluteFill, Sequence, Track, useCurrentFrame, useVideoConfig} from 'remotion';
import {C} from './data';
import {EXPO, tw} from './anim';
import {Hook} from './scenes/Hook';
import {Cause} from './scenes/Cause';
import {Engine} from './scenes/Engine';
import {Bench} from './scenes/Bench';
import {Product} from './scenes/Product';
import {Close} from './scenes/Close';

// Cortinilla: barras diagonales escalonadas que tapan el corte y lo destapan.
// Alterna la dirección en cada corte para marcar el ritmo.
const WIPE = 14; // fotogramas; el corte cae en el centro
const BARS = 7;
const Wipe = ({dir}: {dir: 1 | -1}) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      {Array.from({length: BARS}, (_, i) => {
        const d = Math.abs(i - (BARS - 1) / 2); // el centro va primero
        const x = frame < WIPE / 2 ? tw(frame, d * 0.8, WIPE / 2, -130, 0, EXPO) : tw(frame, WIPE / 2 + d * 0.4, WIPE, 0, 130, EXPO);
        const mid = i === (BARS - 1) / 2;
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: -300,
              width: 2520,
              top: (i * 1080) / BARS - 110,
              height: 1080 / BARS + 120,
              background: mid ? C.accent : i % 2 ? C.raised : C.surface,
              borderRight: mid ? undefined : `10px solid ${C.accent}`,
              borderLeft: mid ? undefined : `10px solid ${C.accent}`,
              rotate: '-8deg',
              translate: `${x * dir}% 0`,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

export const Reel = () => {
  const {fps} = useVideoConfig();
  return (
    <AbsoluteFill style={{backgroundColor: C.bg}}>
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at 30% 20%, rgba(255,90,31,0.06), rgba(255,90,31,0) 55%), radial-gradient(ellipse at center, rgba(0,0,0,0) 60%, rgba(0,0,0,0.4) 100%)'}} />
      <Track name="Escenas">
        <Sequence name="Gancho · CPA" durationInFrames={8 * fps}>
          <Hook />
        </Sequence>
        <Sequence name="Causa" from={8 * fps} durationInFrames={9 * fps}>
          <Cause />
        </Sequence>
        <Sequence name="Motor" from={17 * fps} durationInFrames={8 * fps}>
          <Engine />
        </Sequence>
        <Sequence name="Producto real" from={25 * fps} durationInFrames={3 * fps}>
          <Product />
        </Sequence>
        <Sequence name="Benchmark" from={28 * fps} durationInFrames={13 * fps}>
          <Bench />
        </Sequence>
        <Sequence name="Cierre" from={41 * fps} durationInFrames={7 * fps}>
          <Close />
        </Sequence>
      </Track>
      <Track name="Cortes">
        <Sequence name="Corte 1" from={8 * fps - WIPE / 2} durationInFrames={WIPE}><Wipe dir={1} /></Sequence>
        <Sequence name="Corte 2" from={17 * fps - WIPE / 2} durationInFrames={WIPE}><Wipe dir={-1} /></Sequence>
        <Sequence name="Corte 3" from={25 * fps - WIPE / 2} durationInFrames={WIPE}><Wipe dir={1} /></Sequence>
        <Sequence name="Corte 4" from={28 * fps - WIPE / 2} durationInFrames={WIPE}><Wipe dir={-1} /></Sequence>
        <Sequence name="Corte 5" from={41 * fps - WIPE / 2} durationInFrames={WIPE}><Wipe dir={1} /></Sequence>
      </Track>
    </AbsoluteFill>
  );
};
