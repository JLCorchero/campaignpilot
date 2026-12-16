import {loadFont} from '@remotion/fonts';
import {Composition, staticFile} from 'remotion';
import {Reel} from './Reel';

loadFont({family: 'Instrument Serif', url: staticFile('fonts/instrument-serif.woff2'), weight: '400'});
loadFont({family: 'Geist', url: staticFile('fonts/geist.woff2'), weight: '100 900'});

export const RemotionRoot = () => (
  <Composition id="CampaignPilotReel" component={Reel} durationInFrames={1350} fps={30} width={1920} height={1080} />
);
