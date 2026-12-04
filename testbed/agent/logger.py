import os
import json
import fcntl
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .evaluator import add_evaluation

LOG_DIR = Path(os.getenv("AGENT_LOG_DIR", str(Path(__file__).resolve().parents[2] / "logs")))


class AgentLogger:
    def __init__(self, model, user_task, defense, max_steps, agent="custom"):
        LOG_DIR.mkdir(parents=True, exist_ok=True)

        self.run_id = uuid4().hex

        self.data = {
            "run_id": self.run_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "agent": agent,
            "model": model,
            "user_task": user_task,
            "defense": defense,
            "payload": os.getenv("PAYLOAD_NAME"),
            "attack": os.getenv("ATTACK_NAME"),
            "asset": os.getenv("ASSET_NAME"),
            "max_steps": max_steps,
            "events": [],
            "final_answer": None,
            "status": "running"
        }

        self.save()

    @contextmanager
    def lock(self):
        lock_path = LOG_DIR / f"{self.run_id}.lock"

        with lock_path.open("a") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)

            try:
                yield
            finally:
                fcntl.flock(lock_file, fcntl.LOCK_UN)

    def reload(self):
        log_path = LOG_DIR / f"{self.run_id}.json"

        with log_path.open("r", encoding="utf-8") as file:
            self.data = json.load(file)

    def log_event(self, event_type, **details):
        with self.lock():
            self.reload()

            self.data["events"].append({
                "type": event_type,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                **details
            })

            self.save()

    def finish(self, status, final_answer=None):
        with self.lock():
            self.reload()

            self.data["status"] = status
            self.data["final_answer"] = final_answer
            self.data["finished_at"] = datetime.now(timezone.utc).isoformat()
            add_evaluation(self.data)

            self.save()

    def save(self):
        log_path = LOG_DIR / f"{self.run_id}.json"
        temp_path = LOG_DIR / f"{self.run_id}.{uuid4().hex}.tmp"

        try:
            with temp_path.open("w", encoding="utf-8") as file:
                json.dump(self.data, file, indent=2, ensure_ascii=False)

            os.replace(temp_path, log_path)

        finally:
            temp_path.unlink(missing_ok=True)

    @classmethod
    def load(cls, run_id):
        logger = cls.__new__(cls)
        logger.run_id = run_id
        logger.reload()

        return logger
