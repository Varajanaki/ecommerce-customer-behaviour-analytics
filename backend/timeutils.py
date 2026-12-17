"""UTC storage / IST display helpers."""
from zoneinfo import ZoneInfo

import pandas as pd

import config

IST = ZoneInfo(config.DISPLAY_TZ)


def to_utc(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def to_ist(ts) -> pd.Timestamp:
    return to_utc(ts).tz_convert(IST)


def fmt_date(ts) -> str:
    return to_ist(ts).strftime("%d-%m-%Y")


def fmt_time(ts) -> str:
    return to_ist(ts).strftime("%I:%M:%S %p") + " IST"


def fmt_timestamp(ts) -> str:
    return f"{fmt_date(ts)} {fmt_time(ts)}"


def add_ist_columns(df: pd.DataFrame, col: str = "created_at") -> pd.DataFrame:
    """Adds 'Entered Date' / 'Entered Time' (IST) columns from a UTC timestamp column."""
    out = df.copy()
    if out.empty:
        out["Entered Date"], out["Entered Time"] = [], []
        return out
    s = pd.to_datetime(out[col], utc=True).dt.tz_convert(IST)
    out["Entered Date"] = s.dt.strftime("%d-%m-%Y")
    out["Entered Time"] = s.dt.strftime("%I:%M:%S %p") + " IST"
    return out
