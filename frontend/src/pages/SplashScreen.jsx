import mark from '../assets/brand/omniteckno-mark.png';
import { Spinner } from '../components/ui/icons';

export default function SplashScreen() {
  return (
    <div className="flex min-h-full flex-col items-center justify-center gap-4 bg-canvas" role="status">
      <img src={mark} alt="" className="h-12 w-12" />
      <div className="flex items-center gap-2 text-sm text-muted">
        <Spinner />
        <span>Loading OmniHR…</span>
      </div>
    </div>
  );
}
