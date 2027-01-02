// Shared with the lightweight Studio readiness probe.
import { existsSync } from 'node:fs';
import { join } from 'node:path';

const win = process.platform === 'win32';

export function detect() {
  const dirs = ['ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA']
    .map(key => process.env[key]).filter(Boolean);
  const first = paths => paths.find(path => existsSync(path));
  return {
    chrome: first(win ? dirs.map(d => join(d, 'Google/Chrome/Application/chrome.exe')) :
      ['/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome']),
    edge: first(win ? dirs.map(d => join(d, 'Microsoft/Edge/Application/msedge.exe')) :
      ['/usr/bin/microsoft-edge', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge']),
    chromium: first(['/usr/bin/chromium', '/usr/bin/chromium-browser'])
  };
}
