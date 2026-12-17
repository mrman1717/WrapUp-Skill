'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const os = require('node:os');
const fs = require('node:fs');
const {spawnSync} = require('node:child_process');
const {version} = require('./package.json');

function sandbox(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wrapup profile '));
  t.after(() => fs.rmSync(dir, {recursive: true, force: true}));
  const file = name => path.join(dir, name);
  const write = (name, text) => {
    fs.mkdirSync(path.dirname(file(name)), {recursive:true});
    fs.writeFileSync(file(name), text);
  };
  function run(args, expected=0) {
    const result = spawnSync(process.execPath, [path.join(__dirname, 'bin/wrapup-skill.cjs'), ...args.split(' ')], {
      env: {...process.env, HOME: dir, USERPROFILE: dir, WRAPUP_QDRANT_URL:'http://localhost:1'},
      encoding:'utf8', timeout:30000,
    });
    assert.equal(result.status, expected, result.stderr);
    return result.stdout;
  }
  const read = name => fs.readFileSync(file(name), 'utf8');
  return {run, read, write, file};
}

test('detects profiles, previews and installs a scoped agent', t => {
  const {run, file, read, write} = sandbox(t);
  assert.equal(run('--version').trim(), version);
  run('install', 1);
  write('.codex/example', 'keep');
  run('install --dry-run');
  assert.ok(!fs.existsSync(file('.agents')));
  run('install');
  const skill = read('.agents/skills/wrapup/SKILL.md');
  assert.ok(skill.includes('$wrapup') && !skill.includes('--compacted'));
  assert.ok(!fs.existsSync(file('.claude')));
  assert.match(run('doctor'), /Python: python/);
  assert.match(run('status'), /codex: \d/);
});

test('all prompts, repeat updates and uninstall preserve unrelated settings and memories', t => {
  const {run, file, read, write} = sandbox(t);
  const original = {theme:'dark',hooks:{SessionStart:[{matcher:'foo',hooks:[{command:'other'}]}]}};
  write('.claude/settings.json', JSON.stringify(original));
  write('handoffs/keep.md', 'keep');
  run('install --all');
  const config = read('.claude/settings.json');
  assert.equal(JSON.parse(config).hooks.SessionStart.length, 2);
  assert.ok(JSON.parse(config).hooks.PreCompact);
  for (const base of ['.claude', '.agents', '.kimi-code']) {
    const text = read(base + '/skills/wrapup/SKILL.md');
    assert.ok(!text.includes('{{') && text.includes('version: "' + version + '"'));
    assert.equal(text.includes('CLAUDE_SESSION_ID'), base === '.claude');
    assert.equal(text.includes('type: prompt'), base === '.kimi-code');
    assert.ok(fs.existsSync(file(base + '/skills/wrapup/qdrant_memory.py')));
  }
  run('update');
  assert.equal(read('.claude/settings.json'), config);
  write('.claude/skills/wrapup/extra.md', 'local');
  run('uninstall', 1);
  run('uninstall --dry-run');
  assert.equal(read('.claude/settings.json'), config);
  run('uninstall --yes');
  assert.deepEqual(JSON.parse(read('.claude/settings.json')), original);
  assert.equal(read('.claude/skills/wrapup/extra.md'), 'local');
  assert.equal(read('handoffs/keep.md'), 'keep');
  assert.ok(!fs.existsSync(file('.agents/skills/wrapup/SKILL.md')));
});

test('invalid settings and unrecognised files are protected', t => {
  const {run, file, write, read} = sandbox(t);
  write('.claude/settings.json', '{');
  run('install --all', 1);
  assert.ok(!fs.existsSync(file('.agents')));
  run('install --claude --no-hooks');
  assert.equal(read('.claude/settings.json'), '{');
  write('.agents/skills/wrapup/SKILL.md', 'mine');
  run('install --codex', 1);
  assert.equal(read('.agents/skills/wrapup/SKILL.md'), 'mine');
  run('install --typo', 1);
});
