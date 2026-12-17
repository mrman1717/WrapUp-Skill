#!/usr/bin/env node
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const http = require('node:http');
const {randomUUID} = require('node:crypto');
const {spawnSync} = require('node:child_process');
const {version} = require('../package.json');

const home = os.homedir();
const source = path.join(__dirname, '..', 'skill');
const targets = [
  ['claude-code', '.claude', 'claude'],
  ['codex', '.agents', 'codex'],
  ['kimi-code', '.kimi-code', 'kimi'],
].map(([agent, base, short]) => ({
  agent, short, base, dir: path.join(home, base, 'skills', 'wrapup'),
}));
const files = ['SKILL.md', 'qdrant_memory.py', 'agent.txt'];
const events = [
  ['SessionStart', 'startup|resume|clear|compact', 'brief --hook', 10],
  ['PreCompact', '*', 'pre-compact', 2],
  ['SessionEnd', '*', 'session-end', 2],
];
const usage = [
  'wrapup-skill ' + version,
  'Usage: wrapup-skill install|update|status|doctor|uninstall [options]',
  '  --claude --codex --kimi   Select one or more agents',
  '  --all                     Select all three agents',
  '  --dry-run                 Preview changes without writing',
  '  --no-hooks                Skip Claude hooks on install or update',
  '  --yes                     Confirm uninstall (preserves memories)',
  'Install detects existing profiles. Update and uninstall use installed copies only.',
].join('\n');

function python() {
  for (const exe of process.platform === 'win32' ? ['python', 'python3'] : ['python3', 'python']) {
    const probe = spawnSync(exe, ['-I', '-B', '-c', 'import sys; sys.exit(sys.version_info < (3,8))'],
      {stdio: 'ignore', timeout: 5000, windowsHide: true});
    if (probe.status === 0) return exe;
  }
}

function read(file) {
  try { return fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''); }
  catch (err) { if (err.code !== 'ENOENT') throw err; }
}

function installation(t) {
  const stat = file => fs.lstatSync(path.join(t.dir, file), {throwIfNoEntry: false});
  const marker = stat('agent.txt');
  if (marker) return marker.isFile() && read(path.join(t.dir, 'agent.txt'))?.trim() === t.agent
    ? 'managed' : 'unrecognised';

  // Pre-marker releases had no version requirement. Identify both files without running them.
  const prompt = stat(files[0]);
  const helper = stat(files[1]);
  if (!prompt && !helper) return 'absent';
  if (!prompt?.isFile() || !helper?.isFile()) return 'unrecognised';
  const text = read(path.join(t.dir, files[0])).replaceAll('\r\n', '\n');
  const header = text.match(/^---\n([\s\S]*?)\n---(?:\n|$)/)?.[1];
  if (!header || !/^name:[ \t]*wrapup[ \t]*$/m.test(header) || !text.includes('qdrant_memory.py'))
    return 'unrecognised';
  const code = read(path.join(t.dir, files[1]));
  return code.includes('session_wrapups') && /^def cmd_save\(/m.test(code) && /^def cmd_recall\(/m.test(code)
    ? 'legacy' : 'unrecognised';
}

function detected(t) {
  const base = t.agent === 'codex' ? '.codex' : t.base;
  return fs.existsSync(path.join(home, base)) ||
    (t.agent === 'codex' && fs.existsSync(path.join(home, '.agents', 'skills')));
}

function helperPath(t) {
  const value = path.join(t.dir, files[1]).split(path.sep).join('/');
  if (/["$\\\x60\r\n]/.test(value)) throw Error('Unsupported shell characters in profile path.');
  return value;
}

function render(t, exe) {
  const helper = helperPath(t);
  const claude = t.agent === 'claude-code';
  const invoke = t.agent === 'codex' ? '$wrapup' : '/wrapup';
  const text = read(path.join(source, files[0])).replaceAll('\r\n', '\n');
  const end = text.indexOf('\n---\n');
  if (end < 0 || !text.startsWith('---\n') || !text.includes('  version: "' + version + '"'))
    throw Error('Invalid template or mismatched release version.');
  const lines = [text.slice(0, end)];
  if (claude) lines.push('argument-hint: "[new | from-transcript | recent | recall | notes | prefs | setup | health]"',
    'allowed-tools: Bash(' + exe + ' "' + helper + '" *) Read');
  if (t.agent === 'kimi-code') lines.push('type: prompt',
    'whenToUse: When the user invokes /wrapup or /wrap up or asks to save or recall handoffs',
    'disableModelInvocation: false');
  lines.push('---');
  let keep = true;
  for (const line of text.slice(end + 5).split('\n')) {
    const match = line.match(/^<!-- if:([a-z-]+) -->$/);
    if (match) keep = match[1] === t.agent;
    else if (line === '<!-- source-note -->') keep = false;
    else if (line === '<!-- endif -->' || line === '<!-- end-source-note -->') keep = true;
    else if (keep) lines.push(line);
  }
  const prompt = lines.join('\n').replace(/\n{3,}/g, '\n\n')
    .replaceAll('python "{{HELPER}}"', exe + ' "{{HELPER}}"')
    .replaceAll('{{HELPER}}', () => helper).replaceAll('{{AGENT}}', t.agent)
    .replaceAll('{{INVOKE}}', invoke).replaceAll('{{SESSION}}', claude ? '$' + '{CLAUDE_SESSION_ID}' : '');
  if (/\{\{[A-Z]+\}\}/.test(prompt)) throw Error('Unresolved template placeholder.');
  return prompt.trimEnd() + '\n';
}

function settingsChange(t, exe, remove) {
  const file = path.join(home, '.claude', 'settings.json');
  const before = read(file);
  const data = JSON.parse(before?.trim() || '{}');
  if (!data || Array.isArray(data) || typeof data !== 'object') throw Error('Invalid Claude settings.');
  if (remove && !data.hooks) return;
  data.hooks ??= {};
  if (Array.isArray(data.hooks) || typeof data.hooks !== 'object') throw Error('Invalid Claude hooks.');
  const initial = JSON.stringify(data);
  for (const [event, matcher, args, timeout] of events) {
    const groups = data.hooks[event] ?? [];
    const own = '"' + helperPath(t) + '" ';
    const updated = [];
    for (const group of groups) {
      const hooks = group.hooks.filter(h => {
        const cmd = (h.command || '').replaceAll('\\', '/');
        return !['python ', 'python3 '].some(prefix =>
          cmd === prefix + own + args || (event === 'SessionStart' && cmd === prefix + own + 'brief'));
      });
      if (hooks.length === group.hooks.length) updated.push(group);
      else if (hooks.length) updated.push({...group, hooks});
    }
    if (!remove) updated.push({matcher, hooks: [{type: 'command', command: exe + ' ' + own + args, timeout}]});
    if (updated.length) data.hooks[event] = updated;
    else if (groups.length) delete data.hooks[event];
  }
  if (JSON.stringify(data) === initial) return;
  return {file, before, after: JSON.stringify(data, null, 2) + '\n'};
}

function put(file, content) {
  fs.mkdirSync(path.dirname(file), {recursive: true});
  const temp = file + '.' + randomUUID();
  fs.writeFileSync(temp, content, {flag: 'wx', mode: 0o600});
  try { fs.renameSync(temp, file); }
  catch (err) { fs.unlinkSync(temp); throw err; }
}

function checkServer() {
  return new Promise(resolve => {
    const url = new URL(process.env.WRAPUP_QDRANT_URL || 'http://127.0.0.1:6333');
    if (!['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname) || url.protocol !== 'http:' ||
        url.username || url.password) return resolve('custom endpoint (not probed)');
    const req = http.get(new URL('/healthz', url), res => {
      res.resume();
      resolve(res.statusCode === 200 ? 'reachable' : 'HTTP ' + res.statusCode);
    });
    req.on('error', () => resolve('offline (Markdown still works)'));
    req.setTimeout(2000, () => req.destroy());
  });
}

async function main([command, ...options]) {
  if (!command || ['--help', '-h', 'help'].includes(command)) return console.log(usage);
  if (['--version', '-v'].includes(command)) return console.log(version);
  const commands = ['install', 'update', 'uninstall', 'status', 'doctor'];
  const flags = ['--dry-run', '--no-hooks', '--yes', '--all', ...targets.map(t => '--' + t.short)];
  if (!commands.includes(command) || options.some(o => !flags.includes(o))) throw Error(usage);
  const has = option => options.includes(option);
  const explicit = targets.filter(t => has('--' + t.short));
  const remove = command === 'uninstall';
  const dry = has('--dry-run');
  if (has('--all') && explicit.length) throw Error('Choose --all or individual agents.');
  if (remove && has('--no-hooks')) throw Error('Uninstall removes matching Wrapup hooks.');
  const chosen = (explicit.length ? explicit : targets).map(t => ({...t, state: installation(t)}));
  if (command === 'status' || command === 'doctor') {
    for (const t of chosen) {
      let label = t.state;
      if (t.state === 'absent') label = 'not installed';
      if (t.state === 'legacy') label = 'legacy (run update to add agent.txt)';
      if (t.state === 'managed') {
        const prompt = read(path.join(t.dir, files[0]));
        label = prompt && fs.existsSync(path.join(t.dir, files[1]))
          ? prompt.match(/^  version: "([^"]+)"/m)?.[1] || 'installed' : 'incomplete';
      }
      console.log(t.agent + ': ' + label);
    }
    if (command === 'doctor') {
      const exe = python();
      console.log('Python: ' + (exe || 'Python 3.8+ required'));
      if (!exe) process.exitCode = 1;
      for (const tool of ['docker', 'ollama']) {
        const result = spawnSync(tool, ['--version'], {timeout: 5000, windowsHide: true});
        console.log(tool + ': ' + (result.status === 0 ? 'available' : 'not detected (optional)'));
      }
    }
    return console.log('Qdrant: ' + await checkServer());
  }
  const active = chosen.filter(t => {
    if (command === 'install') return explicit.length || has('--all') || detected(t);
    if (t.state === 'unrecognised')
      console.warn('Skipping ' + t.agent + ': check SKILL.md, qdrant_memory.py and agent.txt in ' + t.dir);
    if (remove && t.state === 'legacy')
      console.warn('Skipping ' + t.agent + ': uninstall requires a matching agent.txt.');
    return t.state === 'managed' || (!remove && t.state === 'legacy');
  });
  if (!active.length) throw Error(command === 'install' ?
    'No agent profiles detected. Choose --claude, --codex, --kimi or --all.' : 'No matching Wrapup installations.');
  if (remove && !dry && !has('--yes')) throw Error('Preview with --dry-run or confirm uninstall with --yes.');
  const exe = remove ? null : python();
  if (!remove && !exe) throw Error('Install Python 3.8+ as python or python3 first.');
  const plan = active.map(t => {
    if (fs.existsSync(t.dir) && fs.lstatSync(t.dir).isSymbolicLink())
      throw Error('Refusing to modify a linked Wrapup directory: ' + t.dir);
    if (t.state === 'unrecognised')
      throw Error('Unrecognised installation in ' + t.dir + '. No files changed.');
    const contents = remove ? [] : [render(t, exe), read(path.join(source, files[1])), t.agent + '\n'];
    if (!remove && !contents[1]) throw Error('Missing helper.');
    const hooks = t.agent === 'claude-code' && !has('--no-hooks') ? settingsChange(t, exe, remove) : null;
    return {t, contents, hooks};
  });
  for (const {t, contents, hooks} of plan) {
    console.log((dry ? 'Would ' : '') + command + ' ' + t.agent + ' in ' + t.dir +
      (t.state === 'legacy' ? ' (upgrade legacy copy and add agent.txt)' : '') + (hooks ? ' (update hooks)' : ''));
    if (dry) continue;
    if (!remove) files.forEach((f, i) => put(path.join(t.dir, f), contents[i]));
    if (hooks) {
      if (read(hooks.file) !== hooks.before) throw Error('Claude settings changed. Retry after reviewing.');
      if (hooks.before !== undefined) put(hooks.file + '.wrapup-bak', hooks.before);
      put(hooks.file, hooks.after);
    }
    if (remove) for (const f of files) {
      const file = path.join(t.dir, f);
      if (fs.existsSync(file)) fs.unlinkSync(file);
    }
  }
  if (!dry) console.log(remove ? 'Memories and database retained.' : 'Wrapup ' + version + ' installed.');
}

main(process.argv.slice(2)).catch(err => {
  console.error(err instanceof SyntaxError ? 'Invalid Claude settings JSON.' : err.message);
  process.exitCode = 1;
});
