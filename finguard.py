#!/usr/bin/env python3
"""FinGuard AI - Lightweight SQLite Expense Auditor & Anomaly Detector."""

import argparse
import csv
import sqlite3
import statistics
import sys
from pathlib import Path

DB_PATH = Path("finguard.db")


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transaksi (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tanggal TEXT NOT NULL,
            kategori TEXT NOT NULL,
            keterangan TEXT NOT NULL,
            nominal INTEGER NOT NULL,
            tipe TEXT NOT NULL CHECK(tipe IN ('masuk', 'keluar'))
        )
    """)
    conn.commit()


def import_csv(conn: sqlite3.Connection, csv_path: Path) -> int:
    if not csv_path.exists():
        print(f"[ERROR] File tidak ditemukan: {csv_path}")
        return 1

    conn.execute("DELETE FROM transaksi")
    rows = []
    with csv_path.open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append((
                r["tanggal"].strip(),
                r["kategori"].strip(),
                r["keterangan"].strip(),
                int(r["nominal"]),
                r["tipe"].strip().lower(),
            ))

    conn.executemany(
        "INSERT INTO transaksi (tanggal, kategori, keterangan, nominal, tipe) VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    print(f"[OK] {len(rows)} baris transaksi berhasil diimpor ke {DB_PATH}")
    return 0


def audit_report(conn: sqlite3.Connection, z_threshold: float = 1.8) -> None:
    cur = conn.cursor()

    total_masuk = cur.execute("SELECT COALESCE(SUM(nominal), 0) FROM transaksi WHERE tipe='masuk'").fetchone()[0]
    total_keluar = cur.execute("SELECT COALESCE(SUM(nominal), 0) FROM transaksi WHERE tipe='keluar'").fetchone()[0]
    saldo = total_masuk - total_keluar

    print("\n=== FinGuard AI — Ringkasan Keuangan (SQL) ===")
    print(f"Total Pemasukan   : Rp{total_masuk:,.0f}")
    print(f"Total Pengeluaran : Rp{total_keluar:,.0f}")
    print(f"Saldo Bersih      : Rp{saldo:,.0f}")

    print("\n--- Breakdown Pengeluaran per Kategori ---")
    for kategori, total, jml in cur.execute("""
        SELECT kategori, SUM(nominal), COUNT(*)
        FROM transaksi
        WHERE tipe = 'keluar'
        GROUP BY kategori
        ORDER BY SUM(nominal) DESC
    """):
        print(f"- {kategori:<15}: Rp{total:,.0f} ({jml} transaksi)")

    expenses = cur.execute("""
        SELECT id, tanggal, kategori, keterangan, nominal
        FROM transaksi
        WHERE tipe = 'keluar'
        ORDER BY tanggal ASC
    """).fetchall()

    amounts = [row[4] for row in expenses]
    if len(amounts) < 3:
        print("\n[INFO] Data pengeluaran terlalu sedikit untuk deteksi anomali.")
        return

    mean = statistics.mean(amounts)
    stdev = statistics.stdev(amounts)

    print(f"\n--- Deteksi Anomali (Mean: Rp{mean:,.0f} | Z-score >= {z_threshold}) ---")
    found = 0
    for row_id, tgl, kat, ket, nom in expenses:
        z = (nom - mean) / stdev if stdev > 0 else 0
        if z >= z_threshold:
            found += 1
            print(f"[ANOMALI] #{row_id} | {tgl} | {kat} | Rp{nom:,.0f} (z={z:.2f}) -> {ket}")

    if found == 0:
        print("[OK] Tidak ditemukan transaksi pengeluaran yang mencurigakan.")
    else:
        print(f"\n[RINGKASAN] Ditemukan {found} transaksi yang perlu diaudit ulang.")


def main() -> int:
    parser = argparse.ArgumentParser(description="FinGuard AI: SQLite Expense Auditor & Anomaly Detector")
    parser.add_argument("--csv", type=Path, help="Path file CSV transaksi untuk diimpor")
    parser.add_argument("--z", type=float, default=1.5, help="Ambang batas Z-score anomali (default: 1.5)")
    args = parser.parse_args()

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    if args.csv:
        code = import_csv(conn, args.csv)
        if code != 0:
            conn.close()
            return code

    audit_report(conn, z_threshold=args.z)
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
