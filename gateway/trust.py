"""Persistent recovery quests and score-based RGB targets."""

QUEST_SIZE = 5
QUEST_REWARD = 10
LAB_SIGNAL_PENALTY = 25
BANDS = (
    {"min": 0, "max": 19, "color": "red", "label": "Critical"},
    {"min": 20, "max": 39, "color": "amber", "label": "High alert"},
    {"min": 40, "max": 59, "color": "magenta", "label": "Guarded"},
    {"min": 60, "max": 79, "color": "cyan", "label": "Recovering"},
    {"min": 80, "max": 100, "color": "green", "label": "Healthy"},
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS trust_progress (
    device TEXT PRIMARY KEY,
    rgb_enabled INTEGER NOT NULL DEFAULT 0,
    quest_active INTEGER NOT NULL DEFAULT 0,
    quest_count INTEGER NOT NULL DEFAULT 0,
    last_reward INTEGER NOT NULL DEFAULT 0
);
"""


def set_rgb(db, device, enabled):
    db.execute("""INSERT INTO trust_progress(device,rgb_enabled) VALUES (?,?)
        ON CONFLICT(device) DO UPDATE SET rgb_enabled=excluded.rgb_enabled""", (device, enabled))


def start_quest(db, device):
    db.execute("""INSERT INTO trust_progress(device,quest_active) VALUES (?,1)
        ON CONFLICT(device) DO UPDATE SET quest_active=1,quest_count=0,last_reward=0
        WHERE quest_active=0""", (device,))


def reset_quest(db, device):
    db.execute("UPDATE trust_progress SET quest_active=0,quest_count=0,last_reward=0 WHERE device=?", (device,))


def interrupt_quest(db, device):
    db.execute("UPDATE trust_progress SET quest_count=0 WHERE device=? AND quest_active=1 AND quest_count>0", (device,))


def advance_quest(db, device):
    row = db.execute("""SELECT quest_count,trust FROM trust_progress JOIN devices ON devices.id=trust_progress.device
        WHERE device=? AND quest_active=1""", (device,)).fetchone()
    if row is None:
        return 0
    count = row["quest_count"] + 1
    complete = count == QUEST_SIZE
    reward = min(100 - row["trust"], QUEST_REWARD) if complete else 0
    db.execute("UPDATE trust_progress SET quest_count=?,quest_active=?,last_reward=? WHERE device=?",
               (count, not complete, reward, device))
    return reward


def get_progress(db, device):
    row = db.execute("SELECT rgb_enabled,quest_active,quest_count,last_reward FROM trust_progress WHERE device=?",
                     (device,)).fetchone()
    return {"rgb_enabled": bool(row and row["rgb_enabled"]), "quest_active": bool(row and row["quest_active"]),
            "quest_count": row["quest_count"] if row else 0, "last_reward": row["last_reward"] if row else 0,
            "quest_size": QUEST_SIZE, "quest_reward": QUEST_REWARD}


def rgb_target(db, device):
    row = db.execute("""SELECT trust FROM trust_progress JOIN devices ON devices.id=trust_progress.device
        WHERE device=? AND rgb_enabled=1""", (device,)).fetchone()
    if row:
        return color_for_score(row["trust"])


def color_for_score(score):
    return next(band["color"] for band in BANDS if band["min"] <= score <= band["max"])
