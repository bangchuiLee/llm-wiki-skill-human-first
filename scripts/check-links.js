#!/usr/bin/env node
"use strict";
// Human First read-only integration of the pinned upstream wikilink parser.
const fs = require('node:fs');
const path = require('node:path');
const { parseWikilinks } = require('./lib/wikilink-parser');
const {extractFrontmatter,parseSourcesFrontmatter,evaluateSourceSignalEligibility} = require('./lib/source-signal-eligibility');

function scan(root) {
  root = fs.realpathSync(root);
  const files = [];
  function walk(directory) {
    for (const entry of fs.readdirSync(directory, {withFileTypes:true})) {
      if (entry.isSymbolicLink() || entry.name.startsWith('.') || ['node_modules','deps','templates'].includes(entry.name)) continue;
      const full = path.join(directory, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (entry.isFile()) files.push(path.relative(root, full).split(path.sep).join('/'));
    }
  }
  walk(root);
  files.sort();
  const markdown = files.filter(p => p.endsWith('.md'));
  const sources = markdown.filter(p => p === 'index.md' || p.startsWith('wiki/'));
  const groups = [], edges = [], occurrences = [];
  const portable = new Map();
  for (const file of files) {
    const key = file.normalize('NFC').toLowerCase();
    if (!portable.has(key)) portable.set(key, []);
    portable.get(key).push(file);
  }
  for (const candidates of portable.values()) if (candidates.length > 1) groups.push({code:'path_conflict',severity:'error',candidates});
  for (const source of sources) {
    const buffer=fs.readFileSync(path.join(root, source));
    const frontmatter=extractFrontmatter(buffer.toString('utf8')).frontmatter;
    const type=({entities:'entity',topics:'topic',sources:'source',comparisons:'comparison',synthesis:'synthesis',queries:'query'})[source.split('/')[1]];
    const signal=evaluateSourceSignalEligibility({pageType:type,frontmatter});
    if (!signal.eligible && signal.reason!=='not_applicable' && !source.endsWith('/README.md')) groups.push({code:signal.reason,severity:'info',source_path:source});
    const imageField=frontmatter.match(/^image_paths:[^\n]*(?:\n[ \t]+[^\n]*)*/m);
    if (imageField) {
      const images=parseSourcesFrontmatter(imageField[0].replace(/\r/g,'').replace(/^image_paths:/,'sources:'));
      if (!images.parsed) groups.push({code:'invalid_image_paths',severity:'info',source_path:source});
      else for (const image of images.sources) if (!files.includes(image)) groups.push({code:'missing_image',severity:'error',source_path:source,target:image});
    }
    const parsed = parseWikilinks(buffer, source);
    for (const item of parsed.occurrences) {
      if (item.link_kind === 'same_page_anchor') continue;
      let target = item.page_target.replace(/\\/g,'/');
      if (!target) continue;
      const wanted = item.link_kind === 'attachment_wikilink' || target.endsWith('.md') ? target : target + '.md';
      let candidates;
      if (target.includes('/')) {
        const rooted = path.posix.normalize(wanted);
        const relative = path.posix.normalize(path.posix.join(path.posix.dirname(source), wanted));
        // Vault-relative path first; ./ or ../ explicitly means source-relative.
        const choices = target.startsWith('.') ? [relative] : [rooted, relative];
        candidates = files.filter(file => choices.includes(file));
      } else candidates = files.filter(file => path.posix.basename(file) === wanted);
      const resolution = candidates.length === 1 ? 'resolved' : candidates.length ? 'ambiguous' : item.pending ? 'pending' : 'missing';
      occurrences.push({...item,resolution,candidates});
      if (resolution === 'resolved') edges.push({from:source,to:candidates[0]});
      else groups.push({code:resolution,severity:resolution === 'pending' ? 'info':'error',source_path:source,line:item.line,target,candidates});
    }
  }
  const incoming = new Set(edges.filter(edge=>edge.from!==edge.to).map(edge=>edge.to));
  const indexed = new Set(edges.filter(edge=>edge.from==='index.md').map(edge=>edge.to));
  for (const source of sources.filter(p=>/^wiki\/(entities|topics|sources)\//.test(p) && !p.endsWith('/README.md'))) {
    if (!incoming.has(source)) groups.push({code:'orphan',severity:'info',source_path:source});
    if (!indexed.has(source)) groups.push({code:'unindexed',severity:'info',source_path:source});
  }
  // Cross-platform comparison uses this Node runtime's NFC/case mapping, not
  // upstream's pinned Unicode 17 portability database. Do not claim parity.
  return {pages:sources,groups,edges,occurrences};
}

if (require.main === module) {
  const args = process.argv.slice(2);
  if (!args[0] || args.slice(1).some(x=>!['--json','--strict'].includes(x))) {console.error('Usage: node scripts/check-links.js <wiki-root> [--json] [--strict]');process.exit(1);}
  try {
    const result = scan(args[0]);
    if (args.includes('--json')) process.stdout.write(JSON.stringify(result,null,2)+'\n');
    else {
      console.log(`Wikilinks: ${result.pages.length} pages, ${result.groups.length} findings`);
      for (const finding of result.groups) console.log(`${finding.severity}: ${finding.code} ${finding.source_path||''}:${finding.line||''} ${finding.target||''} ${(finding.candidates||[]).join(', ')}`);
    }
    if (args.includes('--strict') && result.groups.some(x=>x.severity==='error')) process.exitCode=2;
  } catch (error) {console.error('ERROR: '+error.message);process.exitCode=1;}
}
module.exports={scan};
