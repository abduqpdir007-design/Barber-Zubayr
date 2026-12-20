import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


@dataclass
class BarberConfig:
    bot_token: str
    admin_ids: list[int]
    admin_usernames: list[str]
    barber_name: str
    default_phone: str
    default_channel: str
    db_path: Path


def load_config() -> BarberConfig:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or "TOKEN_SHU_YERGA" in token:
        raise ValueError(
            "BOT_TOKEN topilmadi! @BotFather dan olingan tokenni .env fayliga yozing."
        )

    raw_ids = os.getenv("ADMIN_IDS", "8316676735")
    admin_ids: list[int] = []
    for part in raw_ids.split(","):
        cleaned = part.strip()
        if cleaned.isdigit() and int(cleaned) > 0:
            uid = int(cleaned)
            if uid not in admin_ids:
                admin_ids.append(uid)
    if not admin_ids:
        admin_ids = [8316676735]

    raw_unames = os.getenv("ADMIN_USERNAMES", "Abduqodir12345678")
    admin_unames = [
        u.strip().lstrip("@")
        for u in raw_unames.split(",")
        if u.strip().lstrip("@")
    ]

    data_dir = BASE_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return BarberConfig(
        bot_token=token,
        admin_ids=admin_ids,
        admin_usernames=admin_unames,
        barber_name=os.getenv("BARBER_NAME", "Zubayr aka").strip(),
        default_phone=os.getenv("BARBER_PHONE", "+998 94 649 90 85").strip(),
        default_channel=os.getenv("BARBER_CHANNEL", "").strip(),
        db_path=data_dir / "zubayir_barber.db",
    )
