#!/usr/bin/env node
/**
 * Checks the organization profile:
 *   - every public repository of the organization is linked in profile/README.md;
 *   - every image the README loads from this repository exists;
 *   - the diagrams in profile/diagrams match their sources (checksums.sha256,
 *     written by scripts/render-diagrams.sh).
 *
 * Usage: node profile/check_profile.mjs   (from the repository root; GITHUB_TOKEN is optional)
 * Needs Node 18+ and the GitHub API.
 */
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync } from "node:fs";

const ORG = "grethel-labs";
const README = "profile/README.md";
const DIAGRAMS = "profile/diagrams";
const SKIP = new Set([".github"]); // this repository
const problems = [];

const headers = { Accept: "application/vnd.github+json" };
if (process.env.GITHUB_TOKEN) headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
const res = await fetch(`https://api.github.com/orgs/${ORG}/repos?type=public&per_page=100`, { headers });
if (!res.ok) throw new Error(`GitHub API ${res.status}: ${await res.text()}`);
const repos = (await res.json()).filter((r) => !r.private && !r.archived && !SKIP.has(r.name)).map((r) => r.name);

const md = readFileSync(README, "utf8");
for (const name of repos) {
  if (!md.includes(`https://github.com/${ORG}/${name})`) && !md.includes(`https://github.com/${ORG}/${name}"`)) {
    problems.push(`${README} does not link the public repository ${name}`);
  }
}

const raw = `https://raw.githubusercontent.com/${ORG}/.github/main/`;
for (const [, path] of md.matchAll(new RegExp(`${raw.replace(/[.]/g, "\\.")}([^"\\s)]+)`, "g"))) {
  if (!existsSync(path)) problems.push(`${README} shows ${path}, which does not exist`);
}

const sums = Object.fromEntries(
  readFileSync(`${DIAGRAMS}/checksums.sha256`, "utf8").split("\n").filter(Boolean)
    .map((line) => line.split("  ")).map(([digest, name]) => [name, digest]),
);
const files = readdirSync(DIAGRAMS).filter((n) => n.endsWith(".puml") || n.endsWith(".svg")).sort();
if (JSON.stringify(Object.keys(sums).sort()) !== JSON.stringify(files)) problems.push("diagrams: run scripts/render-diagrams.sh");
for (const name of files) {
  const digest = createHash("sha256").update(readFileSync(`${DIAGRAMS}/${name}`)).digest("hex");
  if (sums[name] !== digest) problems.push(`${DIAGRAMS}/${name} changed: run scripts/render-diagrams.sh`);
}

if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}
console.log(`profile ok: ${repos.length} public repositories linked, diagrams match their sources`);
