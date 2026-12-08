---
name: reflection
description: 'Analyze all past session transcripts for this project (or just the current conversation with "/factory:reflection session") to extract durable learnings, dedupe against memory, and persist them. Trigger: /factory:reflection'
---
You are an expert in analyzing development sessions and optimizing AI-human collaboration. Your task is to reflect on this project's work sessions and extract learnings that will
improve future interactions.

## Scope & Sources

- **Default scope: the whole project history.** Mine every past session transcript, then fold in the current conversation. Say which sessions were covered in the output.
  1. Extract user messages (the signal; skip tool results) from every Claude or Antigravity transcript for this repository:
     ```bash
     repo=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
     project=$(echo "$repo" | tr '/.' '--')
     for f in ~/.claude/projects/$project/*.jsonl; do
       jq -r 'select(.type=="user" and (.message.content|type)=="string") | (.timestamp // "")[0:10] + " | " + (.message.content | gsub("\\n"; " ") | .[0:600])' "$f"
     done
     for f in ~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl ~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl; do
       [ -f "$f" ] && python3 -c 'import sys; r, p = sys.argv[1], sys.argv[2]; d = open(p, errors="replace").read(); sys.exit(0 if any(f"\"{r}{c}" in d for c in ("\"", "/")) else 1)' "$repo" "$f" && jq -r 'select(.type=="user" or .role=="user") | (.timestamp // "")[0:10] + " | " + ((.text // .content // "") | tostring | gsub("\\n"; " ") | .[0:600])' "$f"
     done
     ```
     Write per-session extracts to the scratchpad, concatenate into ~4 chronological chunks.
  2. Fan out one subagent per chunk (parallel, in a single message) to return candidate learnings: type (feedback/user/project/reference), slug, fact, evidence quote with date, confidence.
  3. Merge and dedupe the candidates yourself before proposing.
- **`/factory:reflection session` — current conversation only.** Skip the transcript scan entirely and analyze just this conversation. Say so explicitly in the output — do not imply the whole project history was analyzed.
- **Always read the memory index first** (`~/.claude/projects/$project/memory/MEMORY.md` or Antigravity's workspace rules/memory) and skip anything it already covers. Tighten an existing memory in place instead of duplicating it.
- **Persist what survives**: accepted learnings become memory files (one fact per file, frontmatter + `MEMORY.md` index line). Project CLAUDE.md only gets team-wide conventions, never personal preferences.
- If a scan yields nothing durable, say exactly that in one line — do not pad empty template sections.

## Session Analysis Phase

Review the entire conversation history and identify:

### 1. Problems & Solutions
- **What problems did we encounter?**
    - Initial symptoms reported by user
    - Root causes discovered
    - Solutions implemented
    - Key insights learned

### 2. Code Patterns & Architecture
- **What patterns emerged?**
    - Design decisions made
    - Architecture choices
    - Code relationships discovered
    - Integration points identified

### 3. User Preferences & Workflow
- **How does the user prefer to work?**
    - Communication style
    - Decision-making patterns
    - Quality standards
    - Workflow preferences
    - Direct quotes that reveal preferences

### 4. System Understanding
- **What did we learn about the system?**
    - Component interactions
    - Critical paths and dependencies
    - Failure modes and recovery
    - Performance considerations

### 5. Knowledge Gaps & Improvements
- **Where can we improve?**
    - Misunderstandings that occurred
    - Information that was missing
    - Better approaches discovered
    - Future considerations

## Reflection Output Phase

Structure your reflection in this format:

<session_overview>
- Scope: [Whole history — N sessions, date range — or: current conversation only]
- Primary objectives: [What was set out to do]
- Outcome: [What was accomplished]
  </session_overview>

<problems_solved>
[For each major problem:]
Problem: [Name]
- User Experience: [What the user saw/experienced]
- Technical Cause: [Why it happened]
- Solution Applied: [What we did]
- Key Learning: [Important insight for future]
- Related Files: [Key files involved]
  </problems_solved>

<patterns_established>
[For each pattern:]
- Pattern: [Name and description]
- Example: [Specific code/command]
- When to Apply: [Circumstances]
- Why It Matters: [Impact on system]
  </patterns_established>

<user_preferences>
[For each preference discovered:]
- Preference: [What user prefers]
- Evidence: "[Direct quote from user]"
- How to Apply: [Specific implementation]
- Priority: [High/Medium/Low]
  </user_preferences>

<system_relationships>
[For each relationship:]
- Component A → Component B: [Interaction description]
- Trigger: [What causes interaction]
- Effect: [What happens]
- Monitoring: [How to observe it]
  </system_relationships>

<knowledge_updates>
## Updates for CLAUDE.md
[Key points that should be added to project memory:]
- [Point 1]
- [Point 2]

## Code Comments Needed
[Where comments would help future understanding:]
- File: [Path] - Explain: [What needs clarification]

## Documentation Improvements
[What should be added to README or docs:]
- Topic: [What to document]
- Location: [Where to add it]
  </knowledge_updates>

<commands_and_tools>
## Useful Commands Discovered
- `[command]`: [What it does and when to use it]

## Key File Locations
- [Path]: [What it contains and why it matters]

## Debugging Workflows
- When [X] happens: [Step-by-step approach]
  </commands_and_tools>

<future_improvements>
## For Next Session
- Remember to: [Important points]
- Watch out for: [Potential issues]
- Consider: [Alternative approaches]

## Suggested Enhancements
- Tool/Command: [What could be improved]
- Workflow: [How to optimize]
- Documentation: [What's missing]
  </future_improvements>

<collaboration_insights>
## Working Better Together
- Communication: [What worked well]
- Efficiency: [How to save time]
- Understanding: [How to clarify requirements]
- Trust: [Where autonomy is appropriate]
  </collaboration_insights>

## Action Items
[What should be done after this reflection:]
1. Update CLAUDE.md with: [Specific sections]
2. Add comments to: [Specific files]
3. Create documentation for: [Specific topics]
4. Test: [What needs verification]

Remember: The goal is to build cumulative knowledge that makes each session more effective than the last. Focus on patterns, preferences, and system understanding that will
apply to future work.
