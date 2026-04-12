#!/usr/bin/env python3
"""
crm-cli — a single-operator sales pipeline tracker.

Everything lives in a single SQLite file. No server, no hosting, no signup.
Designed for the kind of one-person shop where "CRM" is a file you can
back up to a USB stick and a command you can alias to `c`.

State machine:
    prospected → emailed → replied → call_scheduled → client
                                   ↘ declined

Storage:
    ~/.crm-cli/crm.db (override with CRM_DB env var)
"""

import argparse
import os
import sqlite3
import sys
import textwrap
from datetime import datetime, timedelta
from pathlib import Path

# ---- Display ----------------------------------------------------------------

COLORS = {
    "prospected": "\033[94m",      # blue
    "emailed": "\033[93m",         # yellow
    "replied": "\033[95m",         # magenta
    "call_scheduled": "\033[96m",  # cyan
    "client": "\033[92m",          # green
    "declined": "\033[91m",        # red
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
}

VALID_STATUSES = ("prospected", "emailed", "replied", "call_scheduled", "client", "declined")


def colorize(text: str, status: str) -> str:
    """Wrap text in the ANSI color matching `status`, with reset."""
    color = COLORS.get(status, COLORS["reset"])
    return f"{color}{text}{COLORS['reset']}"


def format_timestamp(ts_str: str | None) -> str:
    """Render a sqlite timestamp as a human-readable relative string."""
    if not ts_str:
        return "Never"
    try:
        ts = datetime.fromisoformat(ts_str)
        diff = datetime.now() - ts

        if diff.days == 0:
            if diff.seconds < 3600:
                return f"{diff.seconds // 60}m ago"
            return f"{diff.seconds // 3600}h ago"
        if diff.days == 1:
            return "Yesterday"
        if diff.days < 7:
            return f"{diff.days}d ago"
        return ts.strftime("%Y-%m-%d")
    except ValueError:
        return ts_str


# ---- Storage ----------------------------------------------------------------


def db_path() -> Path:
    """Resolve the DB path. Override with CRM_DB env var for tests or custom setups."""
    override = os.environ.get("CRM_DB")
    if override:
        return Path(override)
    return Path.home() / ".crm-cli" / "crm.db"


def get_db() -> sqlite3.Connection:
    """Open a connection and ensure schema exists."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business TEXT NOT NULL,
            contact TEXT,
            email TEXT,
            phone TEXT,
            website TEXT,
            status TEXT DEFAULT 'prospected',
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS interactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id INTEGER REFERENCES leads(id),
            type TEXT,
            content TEXT,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    return conn


# ---- Commands ---------------------------------------------------------------


def add_lead(args: argparse.Namespace) -> None:
    """Insert a new lead and print the assigned id."""
    conn = get_db()
    try:
        cursor = conn.execute(
            """
            INSERT INTO leads (business, contact, email, phone, website, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                args.business,
                args.contact,
                args.email,
                args.phone,
                args.website,
                args.status or "prospected",
                args.notes,
            ),
        )
        lead_id = cursor.lastrowid
        conn.commit()
        print(f"{COLORS['bold']}✓ Added lead #{lead_id}: {args.business}{COLORS['reset']}")
        if args.status:
            print(f"  Status: {colorize(args.status, args.status)}")
    finally:
        conn.close()


def list_leads(args: argparse.Namespace) -> None:
    """List leads, optionally filtered by status, newest activity first."""
    conn = get_db()
    try:
        query = "SELECT * FROM leads"
        params: list[str] = []
        if args.status:
            query += " WHERE status = ?"
            params.append(args.status)
        query += " ORDER BY updated_at DESC"

        leads = conn.execute(query, params).fetchall()
        if not leads:
            print("No leads found.")
            return

        print(
            f"\n{COLORS['bold']}{'ID':<5} {'Business':<30} {'Contact':<20} "
            f"{'Email':<30} {'Status':<15} {'Last Activity':<15}{COLORS['reset']}"
        )
        print("─" * 115)
        for lead in leads:
            status_colored = colorize(lead["status"].upper(), lead["status"])
            contact = lead["contact"] or "—"
            email = lead["email"] or "—"
            last_activity = format_timestamp(lead["updated_at"])
            print(
                f"{lead['id']:<5} {lead['business']:<30} {contact:<20} "
                f"{email:<30} {status_colored:<24} {last_activity:<15}"
            )
        print(f"\n{COLORS['dim']}Total: {len(leads)} leads{COLORS['reset']}")
    finally:
        conn.close()


def pipeline(args: argparse.Namespace) -> None:
    """Show all leads grouped by status, in pipeline order."""
    conn = get_db()
    try:
        print(f"\n{COLORS['bold']}SALES PIPELINE{COLORS['reset']}")
        print("=" * 80)
        for status in VALID_STATUSES:
            leads = conn.execute(
                "SELECT * FROM leads WHERE status = ? ORDER BY updated_at DESC",
                (status,),
            ).fetchall()
            if not leads:
                continue

            status_display = status.replace("_", " ").upper()
            status_colored = colorize(f"{status_display} ({len(leads)})", status)
            print(f"\n{COLORS['bold']}{status_colored}{COLORS['reset']}")

            for lead in leads:
                contact_info = lead["email"] or lead["website"] or "(no contact)"
                print(f"  #{lead['id']} {lead['business']} — {contact_info}")
                if lead["notes"]:
                    wrapped = textwrap.fill(
                        lead["notes"], width=70, initial_indent="      ", subsequent_indent="      "
                    )
                    print(f"{COLORS['dim']}{wrapped}{COLORS['reset']}")
    finally:
        conn.close()


def update_lead(args: argparse.Namespace) -> None:
    """Update one or more fields on an existing lead."""
    updates: list[str] = []
    params: list[object] = []

    for field in ("status", "contact", "email", "phone", "notes"):
        value = getattr(args, field)
        if value is not None:
            updates.append(f"{field} = ?")
            params.append(value)

    if not updates:
        print("No updates specified.")
        return

    updates.append("updated_at = CURRENT_TIMESTAMP")
    params.append(args.id)

    conn = get_db()
    try:
        conn.execute(f"UPDATE leads SET {', '.join(updates)} WHERE id = ?", params)
        conn.commit()
        if conn.total_changes == 0:
            print(f"Lead #{args.id} not found.")
            return
        lead = conn.execute("SELECT * FROM leads WHERE id = ?", (args.id,)).fetchone()
        print(f"{COLORS['bold']}✓ Updated lead #{args.id}: {lead['business']}{COLORS['reset']}")
        if args.status:
            print(f"  Status: {colorize(args.status, args.status)}")
    finally:
        conn.close()


def log_interaction(args: argparse.Namespace) -> None:
    """Record a touch on a lead and bump its updated_at."""
    conn = get_db()
    try:
        lead = conn.execute("SELECT * FROM leads WHERE id = ?", (args.lead_id,)).fetchone()
        if not lead:
            print(f"Lead #{args.lead_id} not found.")
            return

        conn.execute(
            "INSERT INTO interactions (lead_id, type, content) VALUES (?, ?, ?)",
            (args.lead_id, args.type, args.content),
        )
        conn.execute(
            "UPDATE leads SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (args.lead_id,)
        )
        conn.commit()

        print(
            f"{COLORS['bold']}✓ Logged {args.type} for "
            f"lead #{args.lead_id}: {lead['business']}{COLORS['reset']}"
        )
        preview = args.content[:80] + ("..." if len(args.content) > 80 else "")
        print(f"  {preview}")
    finally:
        conn.close()


def history(args: argparse.Namespace) -> None:
    """Print a full activity log for one lead."""
    conn = get_db()
    try:
        lead = conn.execute("SELECT * FROM leads WHERE id = ?", (args.lead_id,)).fetchone()
        if not lead:
            print(f"Lead #{args.lead_id} not found.")
            return

        print(f"\n{COLORS['bold']}HISTORY: {lead['business']}{COLORS['reset']}")
        print(f"Status: {colorize(lead['status'], lead['status'])}")
        print(f"Contact: {lead['contact'] or '—'}")
        print(f"Email: {lead['email'] or '—'}")
        print(f"Phone: {lead['phone'] or '—'}")
        print(f"Website: {lead['website'] or '—'}")
        if lead["notes"]:
            print(f"\nNotes: {lead['notes']}")

        print(f"\n{COLORS['bold']}INTERACTIONS{COLORS['reset']}")
        print("─" * 80)
        interactions = conn.execute(
            "SELECT * FROM interactions WHERE lead_id = ? ORDER BY sent_at DESC",
            (args.lead_id,),
        ).fetchall()

        if not interactions:
            print("No interactions logged.")
            return

        for interaction in interactions:
            timestamp = format_timestamp(interaction["sent_at"])
            type_display = interaction["type"].replace("_", " ").title()
            print(f"\n{COLORS['bold']}{timestamp} — {type_display}{COLORS['reset']}")
            wrapped = textwrap.fill(
                interaction["content"], width=76, initial_indent="  ", subsequent_indent="  "
            )
            print(wrapped)
    finally:
        conn.close()


def followup(args: argparse.Namespace) -> None:
    """Show emailed leads that haven't been touched in 5+ days."""
    conn = get_db()
    try:
        threshold = (datetime.now() - timedelta(days=args.days)).isoformat()
        leads = conn.execute(
            """
            SELECT * FROM leads
            WHERE status = 'emailed' AND updated_at < ?
            ORDER BY updated_at ASC
            """,
            (threshold,),
        ).fetchall()

        print(f"\n{COLORS['bold']}FOLLOW-UP NEEDED (>= {args.days} days silent){COLORS['reset']}")
        print("=" * 80)
        if not leads:
            print(f"\n{COLORS['dim']}No leads need follow-up. Great job!{COLORS['reset']}")
            return
        for lead in leads:
            days_since = (datetime.now() - datetime.fromisoformat(lead["updated_at"])).days
            print(f"\n#{lead['id']} {COLORS['bold']}{lead['business']}{COLORS['reset']}")
            print(f"  Email: {lead['email']}")
            print(f"  {COLORS['dim']}Last activity: {days_since} days ago{COLORS['reset']}")
            if lead["notes"]:
                preview = lead["notes"][:70] + ("..." if len(lead["notes"]) > 70 else "")
                print(f"  Notes: {preview}")
    finally:
        conn.close()


def stats(args: argparse.Namespace) -> None:
    """Print totals, conversion rate, and a status histogram."""
    conn = get_db()
    try:
        rows = conn.execute(
            """
            SELECT status, COUNT(*) as count FROM leads
            GROUP BY status
            ORDER BY CASE status
                WHEN 'prospected' THEN 1
                WHEN 'emailed' THEN 2
                WHEN 'replied' THEN 3
                WHEN 'call_scheduled' THEN 4
                WHEN 'client' THEN 5
                WHEN 'declined' THEN 6
            END
            """
        ).fetchall()

        total = conn.execute("SELECT COUNT(*) as count FROM leads").fetchone()["count"]
        clients = conn.execute(
            "SELECT COUNT(*) as count FROM leads WHERE status = 'client'"
        ).fetchone()["count"]

        print(f"\n{COLORS['bold']}PIPELINE STATISTICS{COLORS['reset']}")
        print("=" * 80)
        print(f"\n{COLORS['bold']}Total Leads: {total}{COLORS['reset']}")

        if total > 0:
            rate = (clients / total) * 100
            print(f"{COLORS['bold']}Clients: {clients} ({rate:.1f}% conversion){COLORS['reset']}")

        print(f"\n{COLORS['bold']}Pipeline Breakdown:{COLORS['reset']}")
        for row in rows:
            status = row["status"]
            count = row["count"]
            pct = (count / total) * 100 if total else 0
            status_display = status.replace("_", " ").title()
            status_colored = colorize(status_display, status)
            bar = "█" * int(pct / 2)
            print(f"  {status_colored:<24} {count:>3} ({pct:>5.1f}%)  {bar}")
    finally:
        conn.close()


# ---- CLI --------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """Return the top-level argparse parser. Factored out so tests can reuse it."""
    parser = argparse.ArgumentParser(
        prog="crm",
        description="Single-operator sales pipeline tracker.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command")

    add_p = subparsers.add_parser("add", help="Add a new lead")
    add_p.add_argument("business", help="Business name")
    add_p.add_argument("--contact", help="Contact name")
    add_p.add_argument("--email", help="Email address")
    add_p.add_argument("--phone", help="Phone number")
    add_p.add_argument("--website", help="Website URL")
    add_p.add_argument("--status", choices=VALID_STATUSES, help="Initial status")
    add_p.add_argument("--notes", help="Notes")
    add_p.set_defaults(func=add_lead)

    list_p = subparsers.add_parser("list", help="List all leads")
    list_p.add_argument("--status", choices=VALID_STATUSES, help="Filter by status")
    list_p.set_defaults(func=list_leads)

    pipeline_p = subparsers.add_parser("pipeline", help="Show pipeline grouped by status")
    pipeline_p.set_defaults(func=pipeline)

    update_p = subparsers.add_parser("update", help="Update fields on a lead")
    update_p.add_argument("id", type=int, help="Lead ID")
    update_p.add_argument("--status", choices=VALID_STATUSES)
    update_p.add_argument("--contact")
    update_p.add_argument("--email")
    update_p.add_argument("--phone")
    update_p.add_argument("--notes")
    update_p.set_defaults(func=update_lead)

    log_p = subparsers.add_parser("log", help="Log an interaction with a lead")
    log_p.add_argument("lead_id", type=int, help="Lead ID")
    log_p.add_argument(
        "type",
        choices=["email_sent", "email_received", "call", "meeting", "note"],
        help="Interaction type",
    )
    log_p.add_argument("content", help="Interaction content")
    log_p.set_defaults(func=log_interaction)

    history_p = subparsers.add_parser("history", help="Show full history for a lead")
    history_p.add_argument("lead_id", type=int, help="Lead ID")
    history_p.set_defaults(func=history)

    followup_p = subparsers.add_parser("followup", help="Show leads needing follow-up")
    followup_p.add_argument(
        "--days", type=int, default=5, help="Days silent before flagging (default: 5)"
    )
    followup_p.set_defaults(func=followup)

    stats_p = subparsers.add_parser("stats", help="Show pipeline statistics")
    stats_p.set_defaults(func=stats)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 1
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
