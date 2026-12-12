<p align="center">
  <a href="https://github.com/grethel-labs/opstend">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/opstend-logo-dark.svg">
      <img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/opstend-logo-light.svg" alt="OpsTend" width="340">
    </picture>
  </a>
</p>

<p align="center"><b>A fleet of Linux machines that looks after itself, across all your sites.</b><br>
<a href="https://github.com/grethel-labs/opstend">github.com/grethel-labs/opstend</a> · <a href="https://grethel-labs.github.io/opstend/demo/">Online demo</a> · <a href="https://grethel-labs.github.io/opstend/">Documentation</a></p>

- **Repairs and updates itself.** Every update is rehearsed on a copy of the data first; a failure brings back the old version.
- **Runs any software through adapters**, drafted by your model or by fixed rules, tried in a sealed sandbox, approved by you.
- **Seals every application in:** its own user namespace and network, and no internet unless you allow it.
- **Finds vulnerabilities** in hosts and images, ranked by CISA KEV, EPSS and what is reachable from outside.
- **Sees the whole network** across routers, switches, Proxmox and WireGuard, and explains why two devices do or do not reach each other.
- **Zorec, the infrastructure agent**, explains and prepares jobs; everything else works without AI.
- **You decide.** Every change is a job with a preview, your approval, a check of the result and a way back.

## Services

Services for a fleet run by OpsTend: each belongs to one of its slots, and workstation is an application. The diagram shows which are connected.

<table>
<tr><td><a href="https://github.com/grethel-labs/storage"><img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/icons/storage.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/storage"><b>storage</b></a><br>Capacity planner for a shared, replicated storage pool. The planner is tested; the service around it is a design.</td></tr>
<tr><td><a href="https://github.com/grethel-labs/gateway"><img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/icons/gateway.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/gateway"><b>gateway</b></a><br>Remote access for a fleet, with NetBird (WireGuard). Today the network contract for hosts behind your own VPN, and a scaffold.</td></tr>
<tr><td><a href="https://github.com/grethel-labs/workstation"><img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/icons/workstation.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/workstation"><b>workstation</b></a><br>Linux workstation VMs on Proxmox VE with a virtual GPU (VirGL, Venus) and a streamed desktop (KasmVNC, or Sunshine for Moonlight). Released as 0.1.0.</td></tr>
<tr><td><a href="https://github.com/grethel-labs/identity"><img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/icons/identity.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/identity"><b>identity</b></a><br>One sign-in for web applications and VPN, with authentik. Today a scaffold with a service contract.</td></tr>
<tr><td><a href="https://github.com/grethel-labs/directory"><img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/icons/directory.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/directory"><b>directory</b></a><br>Linux identities, internal DNS and certificates, with FreeIPA. Today a scaffold with a service contract.</td></tr>
<tr><td><a href="https://github.com/grethel-labs/inference"><img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/icons/inference.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/inference"><b>inference</b></a><br>Local language models behind one OpenAI-compatible API, with a gateway for subscriptions and cloud APIs. 1.0.0.</td></tr>
<tr><td><a href="https://github.com/grethel-labs/advisories"><img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/icons/advisories.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/advisories"><b>advisories</b></a><br>Which known vulnerabilities affect these packages? An OSV-compatible API over a local mirror, with CISA KEV and EPSS. 1.0.0.</td></tr>
</table>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/diagrams/slots-dark.svg">
  <img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/diagrams/slots-light.svg" alt="inference fills OpsTend's AI model slot and advisories its Vulnerability data slot, both through adapters in OpsTend's catalog; gateway, identity, directory and storage have no adapter for Remote access, Users and sign-in, Certificates and DNS and Shared storage; workstation is an application without adapter" width="100%">
</picture>

## Tools

<table>
<tr><td><a href="https://github.com/grethel-labs/excaliplant"><img src="https://raw.githubusercontent.com/grethel-labs/excaliplant/main/assets/brand/icon.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/excaliplant"><b>excaliplant</b></a><br>Render PlantUML as editable, hand-drawn Excalidraw diagrams, SVG and PNG. Pure JavaScript, no Java or server. It draws the diagrams on this page.</td></tr>
<tr><td><a href="https://github.com/grethel-labs/excaliplant-obsidian"><img src="https://raw.githubusercontent.com/grethel-labs/excaliplant/main/assets/brand/icon.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/excaliplant-obsidian"><b>excaliplant-obsidian</b></a><br>excaliplant for Obsidian: PlantUML code blocks as hand-drawn diagrams. A release mirror; source and issues are in excaliplant.</td></tr>
<tr><td><a href="https://github.com/grethel-labs/repo-guard"><img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/icons/repo-guard.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/repo-guard"><b>repo-guard</b></a><br>Keeps the dependencies of your repositories current and safe: Renovate, its own tests, review agents and auto-merge by policy.</td></tr>
<tr><td><a href="https://github.com/grethel-labs/quality-guard"><img src="https://raw.githubusercontent.com/grethel-labs/.github/main/profile/assets/icons/quality-guard.svg" alt="" width="40" height="40"></a></td><td><a href="https://github.com/grethel-labs/quality-guard"><b>quality-guard</b></a><br>One house standard for repository structure, logic structure and code rules, checked in every pull request.</td></tr>
</table>

## Contributing

Open an issue in the matching repository for bugs and ideas; small, focused pull requests are welcome. Logos, theme and backgrounds: the [brand kit](https://github.com/grethel-labs/.github/tree/main/brand-kit).

<!-- profile/check_profile.mjs checks that every public repository is linked here. Diagrams: profile/diagrams/*.puml, rendered by scripts/render-diagrams.sh. -->
