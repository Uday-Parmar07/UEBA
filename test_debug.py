import pandas as pd
from pathlib import Path

# Read a small sample of logon.csv
path = Path("data/raw/logon.csv")
df = pd.read_csv(path, usecols=["date", "user", "activity"], dtype={"user": str}, nrows=1000)

print("User column dtype:", df["user"].dtype)
print("Sample users:", df["user"].unique()[:10])
print("User types:", [type(x) for x in df["user"].unique()[:10]])
