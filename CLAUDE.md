# ⚠️ TENANT LOCK — OPEN ARMS ONLY

This project belongs to **Open Arms Consulting**. It must not touch the Zara
Injury Law tenant. A `.tenant` file in this directory activates a PreToolUse
guard that will hard-block crossing commands.

## Correct tenants
- GitHub org  : `openarmsconsult2026-stack`   (NEVER `Zaralaw2026`)
- Supabase org: `mjdhtzjhkljikbolpeto`        (NEVER `hryqsdxkkczagnbcytdp`)
- Vercel team : `open-arms-consults-projects`
- git author  : `openarmsconsult2026@gmail.com`

## Deploying
`vercel --prod` works here — the CLI is authed as this tenant. Deploys are
still required to be scope-explicit if the project is not yet linked.

## Rules
- Never store Zara client data, Clio/CTM exports, or Firm credentials in this
  repo. Zara work belongs in a `zara` tenant project.
- Every sub-agent brief for this project must include this block verbatim.

Check state any time with:  `tenant status`
