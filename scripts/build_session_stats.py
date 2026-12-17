"""Summarise the Claude Code session transcript into evidence/00_build_process/session_stats.json.
Only counts, timestamps and sub-agent task names are kept: no prompts, paths or personal data."""
import json, sys, collections, os
src = sys.argv[1]
tools, agents, ts, prompts, cmds = collections.Counter(), [], [], 0, collections.Counter()
for line in open(src):
    try: d = json.loads(line)
    except Exception: continue
    if d.get("timestamp"): ts.append(d["timestamp"])
    m = d.get("message") or {}
    if d.get("type") == "user" and isinstance(m.get("content"), str): prompts += 1
    if d.get("type") == "assistant" and isinstance(m.get("content"), list):
        for c in m["content"]:
            if c.get("type") != "tool_use": continue
            name = c["name"].replace("mcp__chrome-devtools__", "browser:")
            tools[name] += 1
            if c["name"] == "Agent":
                agents.append({"started_utc": d.get("timestamp"), "task": c["input"].get("description")})
            if c["name"] == "Bash":
                cmd = c["input"].get("command", "")
                for k in ["bundle deploy", "bundle run", "apps deploy", "git push", "pdftotext", "curl"]:
                    if k in cmd: cmds[k] += 1
out = {"tool": "Claude Code (CLI agent)", "session_start_utc": min(ts), "session_end_utc": max(ts),
       "human_prompts": prompts, "tool_calls_by_type": dict(tools.most_common()), "notable_commands": dict(cmds),
       "sub_agents": agents}
p = os.path.join(os.path.dirname(__file__), "..", "evidence", "00_build_process", "session_stats.json")
json.dump(out, open(p, "w"), indent=2); print(json.dumps(out, indent=2)[:1500])
