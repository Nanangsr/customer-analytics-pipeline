"""Step 1: download Online Retail II from UCI once, verify it, and store it as Parquet.

The Excel file is the source of truth. It is checked against a fixed sha256 and row count,
so a changed or corrupted upstream file stops the pipeline instead of silently changing results.
"""
from __future__ import annotations

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

from pipeline import config as C


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_xlsx(dest: Path) -> None:
    print(f"Downloading {C.UCI_ZIP_URL}")
    with urllib.request.urlopen(C.UCI_ZIP_URL, timeout=300) as r:  # noqa: S310 (fixed https URL)
        payload = r.read()
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        name = next(n for n in z.namelist() if n.endswith(C.XLSX_NAME))
        dest.write_bytes(z.read(name))


def main(xlsx: str | None = None) -> Path:
    C.RAW_DIR.mkdir(parents=True, exist_ok=True)
    if C.RAW_PARQUET.exists():
        print(f"Raw parquet already present: {C.RAW_PARQUET}")
        return C.RAW_PARQUET
    src = Path(xlsx) if xlsx else C.RAW_DIR / C.XLSX_NAME
    if not src.exists():
        fetch_xlsx(src)
    digest = sha256(src)
    if digest != C.XLSX_SHA256 or src.stat().st_size != C.XLSX_BYTES:
        sys.exit(f"Checksum mismatch for {src}: {digest} ({src.stat().st_size} bytes)")
    sheets = pd.read_excel(src, sheet_name=None,
                           dtype={"Invoice": str, "StockCode": str, "Description": str, "Country": str})
    df = pd.concat(sheets.values(), ignore_index=True)
    if len(df) != C.EXPECTED_ROWS:
        sys.exit(f"Expected {C.EXPECTED_ROWS} rows, got {len(df)}")
    df = df.rename(columns={"Customer ID": "CustomerID"})
    df["CustomerID"] = df["CustomerID"].astype("Int64")
    # source row number keeps exact duplicate lines distinguishable downstream
    df.insert(0, "source_row", range(1, len(df) + 1))
    df.to_parquet(C.RAW_PARQUET, index=False)
    print(f"Wrote {len(df):,} rows to {C.RAW_PARQUET}")
    return C.RAW_PARQUET


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
