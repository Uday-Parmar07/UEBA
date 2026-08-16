import pandas as pd
import numpy as np
from pathlib import Path

def _normalize_event_date(series):
    dt = pd.to_datetime(series, errors="coerce", utc=True)
    return dt.dt.tz_convert(None).dt.normalize()

path = Path("data/raw/logon.csv")
mapping = {
    "logon": "logon_logon_events",
    "logoff": "logon_logoff_events",
    "failed logon": "logon_failed_events",
    "failed": "logon_failed_events",
}

frames = []
usecols = ["date", "user", "activity"]
chunk_size = 100000

for i, chunk in enumerate(pd.read_csv(path, usecols=usecols, dtype={"user": str}, chunksize=chunk_size)):
    if i >= 2:  # Just test first 2 chunks
        break

    chunk["event_date"] = _normalize_event_date(chunk["date"])
    chunk = chunk.dropna(subset=["user", "event_date"])
    chunk["activity"] = chunk["activity"].astype(str).str.strip().str.lower()

    for raw_value, normalized in mapping.items():
        chunk[normalized] = (chunk["activity"] == raw_value).astype(int)

    grouped = chunk.groupby(["user", "event_date"])[list(mapping.values())].sum().reset_index()
    print(f"Chunk {i}: grouped.index.dtype = {grouped.index.dtype}, index sample: {grouped.index[:5].tolist()}")
    frames.append(grouped)

print("\nConcatenating frames...")
combined = pd.concat(frames, ignore_index=True)
print(f"Combined: index.dtype = {combined.index.dtype}, index sample: {combined.index[:10].tolist()}")

print("\nGrouping combined...")
combined = combined.groupby(["user", "event_date"], as_index=False)[list(mapping.values())].sum()
print(f"Final: index.dtype = {combined.index.dtype}, index sample: {combined.index[:10].tolist()}")

print("\nNow testing the division...")
frame = combined.reset_index(drop=True)
frame["logon_total_events"] = frame[["logon_logon_events", "logon_logoff_events"]].sum(axis=1)

print(f"Before division: frame.index.dtype = {frame.index.dtype}")
print(f"frame['logon_failed_events'].index.dtype = {frame['logon_failed_events'].index.dtype}")
print(f"frame['logon_total_events'].index.dtype = {frame['logon_total_events'].index.dtype}")

result = frame["logon_total_events"].replace(0, pd.NA)
print(f"After replace: result.index.dtype = {result.index.dtype}")
print(f"result.index sample: {result.index[:10].tolist()}")

print("\nTrying division...")
try:
    division_result = frame["logon_failed_events"] / result
    print("Division successful!")
except Exception as e:
    print(f"Division failed: {e}")
    print(f"frame['logon_failed_events'].index: {frame['logon_failed_events'].index[:10]}")
    print(f"result.index: {result.index[:10]}")
