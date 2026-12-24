import pandas as pd

for i in range(12, 0, -1):
    month = f"2025{i:02d}"
    try:
        df = pd.read_parquet(f"gs://repowatch-exports/daily/{month}/")
        df.to_parquet(f"/Users/kaunghtetmyat/Downloads/{month}.parquet", index=False)
        print(f"{month}: {len(df)}")
    except Exception as e:
        print(f"Failed at: {month} with error: {e}")
