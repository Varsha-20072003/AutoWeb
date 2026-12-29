import { lstatSync, realpathSync, statSync, existsSync } from 'node:fs';
import { resolve, dirname, basename, join } from 'node:path';
import { check } from '../engine/transport.mjs';

export function originOf(url) {
  let parsed;
  try { parsed = new URL(url); } catch {}
  check(parsed && ['http:', 'https:'].includes(parsed.protocol) &&
    !parsed.username && !parsed.password, 'Origin', 'Expected HTTP(S) URL without credentials');
  return parsed.origin;
}

function directory(path) {
  if (!path) return;
  const real = realpathSync(path);
  check(statSync(real).isDirectory(), 'File', 'Expected an existing directory');
  return real;
}

export class Policy {
  constructor(options) {
    this.origins = options.origins?.map(originOf);
    this.approvals = options.approvals ?? {};
    this.strict = Boolean(options.strict);
    check(!this.strict || this.origins?.length,'Options','Strict mode requires explicit origins');
    this.dryRun = Boolean(options.dryRun);
    this.uploadDir = directory(options.uploadDir);
    this.downloads = new Set();
    this.downloadDir = directory(options.downloadDir);
    this.artifactDir = directory(options.artifactDir);
    this.log = options.log || undefined;
    this.preview = [];
  }

  verify(url) {
    const origin = originOf(url);
    check(!this.origins || this.origins.includes(origin), 'Origin', 'Origin outside allowed list');
    return origin;
  }

  permit(url, action, approval) {
    const origin = this.verify(url);
    const event = { action, origin, dryRun: this.dryRun };
    this.log?.(event);
    if (this.dryRun) {
      this.preview.push(event);
      return false;
    }
    if (this.strict && !['hover','scroll','scrollBy'].includes(action)) {
      check(approval != null,'Approval','Strict mode requires a named approval');
    }
    if (approval != null) {
      const names = this.approvals[origin];
      check(typeof approval === 'string' && approval && Array.isArray(names) && names.includes(approval),
        'Approval', 'Named action requires approval for this origin');
    }
    return true;
  }

  downloadTarget(name) {
    const path=this.file('download',name);
    check(!lstatSync(path,{throwIfNoEntry:false}),'File','Choose an unused download name');
    return path;
  }

  file(kind, name) {
    const root = this[kind + 'Dir'];
    check(root && typeof name === 'string' && name === basename(name) &&
      !/[\\/:*?"<>|\x00-\x1f]|[. ]$/.test(name) && name &&
      !/^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(name),
      'File', 'Choose a simple file name and configure its directory');
    const path = join(root, name);
    if (kind === 'upload') {
      check(existsSync(path) && realpathSync(path) === resolve(path) &&
        dirname(realpathSync(path)) === root && statSync(path).isFile(),
        'File', 'Upload must be a regular file inside uploadDir');
    }
    return path;
  }
}
