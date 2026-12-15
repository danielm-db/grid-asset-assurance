"""Ask the Genie space benchmark questions through the Conversation API and save text transcripts to evidence/.

Usage: python3 scripts/genie_benchmark.py [--profile ct-demo]
"""
import argparse, json, pathlib, time
import sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import dbcli

HERE = pathlib.Path(__file__).parent
QUESTIONS = [
    "Which 10 assets have the highest risk in the April 2023 ice storm replay, and how many customers do they serve?",
    "For the April 2023 ice storm replay, how many customers are on critical or high-risk feeders in each region?",
    "How did the model's top-10% recall compare with the calendar baseline on each storm in the backtest?",
    "Which depots would have a line-crew shortfall for critical and high assets in the March 2025 Ontario ice storm replay?",
    "What were the 5 worst simulated outage days by customer-hours, and what were their main causes?",
    "In the LIVE scenario, what are the dominant hazards for assets that are elevated or above, and how many assets fall under each?",
]

def ask(sid, question, timeout=300):
    r = dbcli.api("post", f"/api/2.0/genie/spaces/{sid}/start-conversation", {"content": question})
    conv, mid = r["conversation_id"], r["message_id"]
    t0 = time.time()
    while True:
        m = dbcli.api("get", f"/api/2.0/genie/spaces/{sid}/conversations/{conv}/messages/{mid}")
        if m.get("status") in ("COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED") or time.time() - t0 > timeout:
            return conv, mid, m
        time.sleep(4)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="ct-demo")
    a = ap.parse_args()
    dbcli.PROFILE = a.profile
    sid = (HERE / ".genie_space_id").read_text().strip()
    out_dir = HERE.parent / "evidence" / "05_genie"
    out_dir.mkdir(parents=True, exist_ok=True)
    transcript, md = [], [f"# Genie benchmark transcript\n\nSpace `{sid}` · run {time.strftime('%Y-%m-%d %H:%M:%S %Z')} · Conversation API\n"]
    for i, q in enumerate(QUESTIONS, 1):
        t0 = time.time()
        rec = {"n": i, "question": q}
        try:
            conv, mid, m = ask(sid, q)
            rec["status"] = m.get("status")
            for att in m.get("attachments") or []:
                if att.get("text"):
                    rec["answer_text"] = att["text"].get("content")
                if att.get("query"):
                    rec["sql"] = att["query"].get("query")
                    rec["query_description"] = att["query"].get("description")
                    res = dbcli.api("get", f"/api/2.0/genie/spaces/{sid}/conversations/{conv}/messages/{mid}/attachments/{att['attachment_id']}/query-result")
                    sr = res.get("statement_response") or {}
                    cols = [c["name"] for c in (sr.get("manifest") or {}).get("schema", {}).get("columns", [])]
                    rows = (sr.get("result") or {}).get("data_array") or []
                    rec["result_columns"], rec["result_rows"], rec["row_count"] = cols, rows[:15], len(rows)
        except Exception as e:
            rec["error"] = str(e)[:500]
        rec["seconds"] = round(time.time() - t0, 1)
        transcript.append(rec)
        md.append(f"## Q{i}. {q}\n")
        if rec.get("query_description"):
            md.append(f"**Genie:** {rec['query_description']}\n")
        if rec.get("answer_text"):
            md.append(f"{rec['answer_text']}\n")
        if rec.get("sql"):
            md.append(f"```sql\n{rec['sql']}\n```\n")
        if rec.get("result_columns"):
            md.append("| " + " | ".join(rec["result_columns"]) + " |\n|" + "---|" * len(rec["result_columns"]))
            for row in rec["result_rows"]:
                md.append("| " + " | ".join("" if v is None else str(v) for v in row) + " |")
            md.append("")
        if rec.get("error"):
            md.append(f"ERROR: {rec['error']}\n")
        print(f"Q{i} {rec.get('status')} in {rec['seconds']}s", rec.get("error", ""))
        time.sleep(13)
    (out_dir / "genie_benchmark.json").write_text(json.dumps(transcript, indent=1, default=str))
    (out_dir / "genie_benchmark.md").write_text("\n".join(md))
    print("wrote", out_dir)
