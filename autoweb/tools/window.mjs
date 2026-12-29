import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { check, AutoWebError } from '../engine/transport.mjs';

export async function windowControl({ action = 'probe', title, name, approved = false } = {}) {
  check(process.platform === 'win32', 'Platform', 'Windows UI Automation requires Windows');
  check(['probe','find','invoke'].includes(action) && (action === 'probe' || title && name),
    'Options', 'Choose probe, find or invoke and supply exact window and control names');
  check(action !== 'invoke' || approved === true, 'Approval', 'Invocation requires explicit approval');
  return new Promise((resolve, reject) => {
    const script = fileURLToPath(new URL('./window.ps1', import.meta.url));
    const child = execFile('powershell.exe', ['-NoProfile','-NonInteractive','-File',script],
      { timeout:10000, windowsHide:true }, (error, output) => {
        if (error) return reject(new AutoWebError('Accessibility', 'Check Windows policy and unique visible control names'));
        try { resolve(JSON.parse(output)); } catch { reject(new AutoWebError('Accessibility', 'Unexpected Windows response')); }
      });
    child.stdin.on('error', reject);
    child.stdin.end(JSON.stringify({ action, title, name, approved })
      .replace(/[\u0080-\uFFFF]/g, ch => '\\u' + ch.charCodeAt(0).toString(16).padStart(4, '0')) + '\n');
  });
}
