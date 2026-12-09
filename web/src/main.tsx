import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import { App } from './App';
import { pickLang, STRINGS } from './lib/i18n';
import { parseSystem } from './lib/parse';
import { browserEnvironment, createLiveStore } from './lib/store';
import './styles.css';

const container = document.getElementById('root');
if (container === null) throw new Error('index.html has no #root element');
const root = createRoot(container);
const strings = STRINGS[pickLang(navigator.language)];
document.documentElement.lang = strings.locale.slice(0, 2);

async function boot(): Promise<void> {
  const response = await fetch(`${import.meta.env.BASE_URL}data/system.json`);
  if (!response.ok) throw new Error(`system.json: HTTP ${response.status}`);
  const system = parseSystem(await response.json());

  // The store is created and started here, outside React, so nothing React does (re-renders,
  // StrictMode's double effects) can make the page read the feed more often than it should.
  const store = createLiveStore(system, browserEnvironment());
  store.start();

  const dark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  root.render(
    <StrictMode>
      <App system={system} store={store} dark={dark} />
    </StrictMode>,
  );
}

boot().catch(() => {
  root.render(<p className="fatal">{strings.fatal}</p>);
});
