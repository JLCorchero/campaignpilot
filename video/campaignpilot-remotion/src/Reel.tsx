import {AbsoluteFill, Sequence, Track, useCurrentFrame, useVideoConfig} from 'remotion';
import {C} from './data';
import {IN, tw} from './anim';
import {Hook} from './scenes/Hook';
import {Cause} from './scenes/Cause';
import {Engine} from './scenes/Engine';
import {Bench} from './scenes/Bench';
import {Close} from './scenes/Close';

// Destello bermellón en cada corte.
const CutFlash = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(100deg, rgba(255,90,31,0) 30%, rgba(255,90,31,0.45) 48%, rgba(244,239,230,0.6) 50%, rgba(255,90,31,0.45) 52%, rgba(255,90,31,0) 70%)`,
        translate: `${tw(frame, 0, 14, -100, 100, IN)}% 0`,
        mixBlendMode: 'screen',
      }}
    />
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
        <Sequence name="Benchmark" from={25 * fps} durationInFrames={13 * fps}>
          <Bench />
        </Sequence>
        <Sequence name="Cierre" from={38 * fps} durationInFrames={7 * fps}>
          <Close />
        </Sequence>
      </Track>
      <Track name="Cortes">
        <Sequence name="Corte 1" from={8 * fps - 7} durationInFrames={14}><CutFlash /></Sequence>
        <Sequence name="Corte 2" from={17 * fps - 7} durationInFrames={14}><CutFlash /></Sequence>
        <Sequence name="Corte 3" from={25 * fps - 7} durationInFrames={14}><CutFlash /></Sequence>
        <Sequence name="Corte 4" from={38 * fps - 7} durationInFrames={14}><CutFlash /></Sequence>
      </Track>
    </AbsoluteFill>
  );
};
