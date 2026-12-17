import gzip
import shutil
import sqlite3
from pathlib import Path

SRC_DB = Path("data/olist_analytics.db")
TEMP_DB = Path("data/_slim_temp.db")
OUT_GZ = Path("data/olist_analytics.db.gz")
PART_SIZE_MB = 18
MAX_SINGLE_MB = 24


def main() -> None:
    if not SRC_DB.exists():
        raise FileNotFoundError(f"{SRC_DB} nahi mili.")

    # Old compressed outputs clean karein
    if OUT_GZ.exists():
        OUT_GZ.unlink()
    for old_part in Path("data").glob("olist_db.part*"):
        old_part.unlink()

    shutil.copy2(SRC_DB, TEMP_DB)

    conn = sqlite3.connect(TEMP_DB)
    try:
        idx_rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%';"
        ).fetchall()
        for (idx_name,) in idx_rows:
            conn.execute(f"DROP INDEX IF EXISTS {idx_name};")
        conn.commit()
        conn.execute("VACUUM;")
    finally:
        conn.close()
    slim_mb = TEMP_DB.stat().st_size / (1024 * 1024)

    with open(TEMP_DB, "rb") as f_in, gzip.open(OUT_GZ, "wb", compresslevel=9) as f_out:
        shutil.copyfileobj(f_in, f_out)

    TEMP_DB.unlink()

    gz_mb = OUT_GZ.stat().st_size / (1024 * 1024)
    print(f"Original DB Size   : {SRC_DB.stat().st_size / (1024 * 1024):.2f} MB")
    print(f"Slim DB (no index) : {slim_mb:.2f} MB")
    print(f"Gzipped Size       : {gz_mb:.2f} MB ({OUT_GZ})")

    if gz_mb <= MAX_SINGLE_MB:
        print("STATUS: READY (Single .db.gz file GitHub browser upload ke liye safe hai!)")
    else:
        chunk_bytes = PART_SIZE_MB * 1024 * 1024
        part_num = 1
        with open(OUT_GZ, "rb") as f:
            while chunk := f.read(chunk_bytes):
                part_path = Path(f"data/olist_db.part{part_num}")
                part_path.write_bytes(chunk)
                print(f"  Created {part_path} ({len(chunk) / (1024 * 1024):.2f} MB)")
                part_num += 1
        OUT_GZ.unlink()
        print("STATUS: SPLIT DONE (In part files ko GitHub data/ folder mein upload karenge.)")


if __name__ == "__main__":
    main()