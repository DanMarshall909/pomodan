Invoke the `/daily-reflect` skill in generate mode for {{ user_short_name }}.

Today is {{ today_long }}. Current time: {{ now_hm }}.

Useful context for the scan:

- Plan file: `{{ plan_file }}`
- Code dir: `{{ code_dir }}`
- Claude projects dir: `{{ claude_projects_dir }}`

Active Claude projects (with their JSONL session dirs, pre-computed):

{{ code_projects }}

Recently active sessions (last 90 minutes):

{{ recent_sessions }}

## What `/daily-reflect` does

Reads today's session transcripts under `{{ claude_projects_dir }}`, today's git commits across `{{ code_dir }}/*/.git`, and today's appends to `ralph/backlog-prd.json` (new backlog stories, including rt gaps) / `tasks/automation-opportunities.md`. Synthesises a retrospective with proposed rule changes and blog candidates. Writes a draft to `C:\code\ai-rules\drafts\daily-reflect-{{ today_long }}.md` (the skill picks the date format).

## Pomodan-specific additions

In addition to the skill's three default signals, **also read `{{ plan_file }}`** — today's DAILY-PLAN.md from pomodan. Compare planned blocks vs the work that actually happened (visible in the transcripts and git log). Where the plan and reality diverge, surface that as a Friction or "Worked well" item with the specific block(s) cited. Quadrant labels (Q1/Q2/Q3/Q4) on log entries are signal too — frequent Q3/Q4 drift is a friction pattern; sustained Q2 is a "worked well".

After the skill writes its draft, **append exactly one line** to the `## Pomodoro Log` section of `{{ plan_file }}`:

```
- **{{ now_hm }}** — daily-reflect draft written to `<absolute draft path>`. Review tomorrow via `/daily-reflect review`.
```

(Use the actual draft path the skill produced — it's printed by Step 3 of the skill.)

## Step — Briefing

After the draft is written and DAILY-PLAN.md is updated, output ONE short paragraph (under 80 words) summarising the draft for the popup:

- Dominant theme of the day (one phrase)
- Number of proposed rule changes
- Number of blog candidates
- One headline friction or win

No preamble, no "I've written the draft:" header — just the prose summary. This is what {{ user_short_name }} sees in the wind-down popup at 17:00.
