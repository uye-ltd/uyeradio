import '@/app/styles/global.css';

import { createRoot } from 'react-dom/client';

import { Scene } from './scenes';

const container = document.getElementById('root');
if (container !== null) {
  const scene = new URLSearchParams(window.location.search).get('scene') ?? 'index-anon';
  createRoot(container).render(<Scene scene={scene} />);
}
