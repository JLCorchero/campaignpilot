import {linearTiming, TransitionSeries} from '@remotion/transitions';
import {AbsoluteFill, useVideoConfig} from 'remotion';
import {C} from './data';
import {Hook} from './scenes/Hook';
import {Cause} from './scenes/Cause';
import {Engine} from './scenes/Engine';
import {Bench} from './scenes/Bench';
import {Product} from './scenes/Product';
import {Close} from './scenes/Close';
import {pushThrough} from './transitions/remocn/push-through';
import {whipPan} from './transitions/remocn/whip-pan';

// Transiciones de remocn (MIT): alternan empuje en profundidad y barrido lateral.
// Cada corte cae a mitad de su transición, en los mismos segundos que antes
// (8, 17, 25, 28 y 41 s), así que cada escena suma T/2 por cada lado y el total sigue en 48 s.
const PUSH = 24;
const WHIP = 20;

export const Reel = () => {
  const {fps} = useVideoConfig();
  return (
    <AbsoluteFill style={{backgroundColor: C.bg}}>
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at 30% 20%, rgba(255,90,31,0.06), rgba(255,90,31,0) 55%), radial-gradient(ellipse at center, rgba(0,0,0,0) 60%, rgba(0,0,0,0.4) 100%)'}} />
      <TransitionSeries>
        <TransitionSeries.Sequence name="Gancho · CPA" durationInFrames={8 * fps + PUSH / 2}>
          <Hook />
        </TransitionSeries.Sequence>
        <TransitionSeries.Transition timing={linearTiming({durationInFrames: PUSH})} presentation={pushThrough({zoom: 2.2, blur: 12})} />
        <TransitionSeries.Sequence name="Causa" durationInFrames={9 * fps + PUSH / 2 + WHIP / 2}>
          <Cause />
        </TransitionSeries.Sequence>
        <TransitionSeries.Transition timing={linearTiming({durationInFrames: WHIP})} presentation={whipPan({direction: 'left', blur: 22})} />
        <TransitionSeries.Sequence name="Motor" durationInFrames={8 * fps + WHIP / 2 + PUSH / 2}>
          <Engine />
        </TransitionSeries.Sequence>
        <TransitionSeries.Transition timing={linearTiming({durationInFrames: PUSH})} presentation={pushThrough({zoom: 2.2, blur: 12})} />
        <TransitionSeries.Sequence name="Producto real" durationInFrames={3 * fps + PUSH / 2 + WHIP / 2}>
          <Product />
        </TransitionSeries.Sequence>
        <TransitionSeries.Transition timing={linearTiming({durationInFrames: WHIP})} presentation={whipPan({direction: 'right', blur: 22})} />
        <TransitionSeries.Sequence name="Benchmark" durationInFrames={13 * fps + WHIP / 2 + PUSH / 2}>
          <Bench />
        </TransitionSeries.Sequence>
        <TransitionSeries.Transition timing={linearTiming({durationInFrames: PUSH})} presentation={pushThrough({zoom: 2.2, blur: 12})} />
        <TransitionSeries.Sequence name="Cierre" durationInFrames={7 * fps + PUSH / 2}>
          <Close />
        </TransitionSeries.Sequence>
      </TransitionSeries>
    </AbsoluteFill>
  );
};
