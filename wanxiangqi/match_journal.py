"""Actual dispatched game inputs, grouped by round and saved once per match."""
from datetime import datetime
import json
from pathlib import Path
import re
from threading import RLock
from uuid import uuid4


def now():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


class MatchActionJournal:
    def __init__(self, root):
        self.root = Path(root)
        self._lock = RLock()
        self._active = None
        self._last = None
        self._last_path = None

    def start(self, *, attached=False):
        with self._lock:
            if self._active is not None:
                self.finish(reason="interrupted")
            self._last = self._last_path = None
            self._active = {
                "schema_version": 1, "match_id": uuid4().hex[:12],
                "started_at": now(), "attached_midmatch": bool(attached),
                "ended_at": None, "rank": None, "outcome": "in_progress",
                "rounds": [], "action_count": 0,
            }

    def ensure(self):
        with self._lock:
            if self._active is None and self._last is None:
                self.start(attached=True)

    def _group(self, number):
        group = next((g for g in self._active["rounds"] if g["round"] == number), None)
        if group is None:
            group = {"round": number, "first_seen_at": now(), "phases": [], "actions": []}
            self._active["rounds"].append(group)
        return group

    def observe_round(self, number, phase):
        with self._lock:
            if self._active is None or type(number) is not int or number < 1:
                return
            group = self._group(number)
            if phase not in group["phases"]:
                group["phases"].append(phase)

    def sent(self, *, context, label, verb, args, backend):
        with self._lock:
            # Exclude matchmaking, settlement and other out-of-game activities.
            # Only positively entered matches are journaled.
            if self._active is None or "局外" in context or context.startswith("对局结束") or context.startswith("结算"):
                return
            found = re.search(r"第(\d+)回合", context)
            round_no = int(found.group(1)) if found else None
            if "对局准备" in context:
                round_no = 0
            data = self._active
            group = self._group(round_no)
            data["action_count"] += 1
            group["actions"].append({
                "sequence": data["action_count"], "sent_at": now(),
                "phase": context, "action": verb, "label": label,
                "backend": backend, "arguments": list(args),
                "status": "sent",  # not a claim that the game effect succeeded
            })

    def finish(self, *, rank_text=None, reason="completed"):
        with self._lock:
            match = re.search(r"第\s*(\d+)\s*名", rank_text or "")
            rank = int(match.group(1)) if match else None
            if self._active is None:
                if self._last is not None and rank is not None and self._last["rank"] is None:
                    self._last["rank"] = rank
                    self._write(self._last, self._last_path)
                    return self._last_path
                return None
            data = self._active
            data["ended_at"] = now()
            data["rank"] = rank
            data["outcome"] = reason
            data["rounds"].sort(key=lambda group: (group["round"] is None, group["round"] or 0))
            for group in data["rounds"]:
                group["action_count"] = len(group["actions"])
            date = data["started_at"][:10]
            stamp = data["started_at"][11:19].replace(":", "")
            path = self.root / date / f"{stamp}_{data['match_id']}.json"
            self._write(data, path)
            self._active = None
            self._last, self._last_path = data, path
            return path

    @staticmethod
    def _write(data, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        temporary.replace(path)
