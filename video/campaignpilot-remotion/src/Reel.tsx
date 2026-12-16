import {Audio} from '@remotion/media';
import {AbsoluteFill, Sequence, Track, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {C} from './data';
import {IN, tw} from './anim';
import {Hook} from './scenes/Hook';
import {Cause} from './scenes/Cause';
import {Engine} from './scenes/Engine';
import {Bench} from './scenes/Bench';
import {Product} from './scenes/Product';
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
        <Sequence name="Corte 1" from={8 * fps - 7} durationInFrames={14}><CutFlash /></Sequence>
        <Sequence name="Corte 2" from={17 * fps - 7} durationInFrames={14}><CutFlash /></Sequence>
        <Sequence name="Corte 3" from={25 * fps - 7} durationInFrames={14}><CutFlash /></Sequence>
        <Sequence name="Corte 4" from={28 * fps - 7} durationInFrames={14}><CutFlash /></Sequence>
        <Sequence name="Corte 5" from={41 * fps - 7} durationInFrames={14}><CutFlash /></Sequence>
      </Track>
      {/* Micro-SFX sintetizados en local (scripts/sfx.py); el vídeo se entiende igual en mudo. */}
      <Track name="Sonido">
        {[8, 17, 25, 28, 41].map((s) => (
          <Sequence key={`w${s}`} name={`Whoosh ${s} s`} from={s * fps - 9} durationInFrames={18}>
            <Audio src={staticFile('sfx/whoosh.wav')} volume={0.32} />
          </Sequence>
        ))}
        <Sequence name="Tick 60,24 €" from={86} durationInFrames={6}>
          <Audio src={staticFile('sfx/tick.wav')} volume={0.5} />
        </Sequence>
        {[96, 108, 120, 132].map((f) => (
          <Sequence key={`p${f}`} name={`Pop ev ${f}`} from={17 * fps + f + 1} durationInFrames={6}>
            <Audio src={staticFile('sfx/pop.wav')} volume={0.4} />
          </Sequence>
        ))}
      </Track>
    </AbsoluteFill>
  );
};
