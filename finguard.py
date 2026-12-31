#!/usr/bin/env python3
"""FinGuard AI - SQLite Expense Auditor, Anomaly Detector & JSON Exporter."""

import argparse
import csv
import json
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


def build_report(conn: sqlite3.Connection, z_threshold: float = 1.5) -> dict:
    cur = conn.cursor()

    total_masuk = cur.execute("SELECT COALESCE(SUM(nominal), 0) FROM transaksi WHERE tipe='masuk'").fetchone()[0]
    total_keluar = cur.execute("SELECT COALESCE(SUM(nominal), 0) FROM transaksi WHERE tipe='keluar'").fetchone()[0]
    saldo = total_masuk - total_keluar

    breakdown = [
        {"kategori": kat, "total": tot, "jumlah": jml}
        for kat, tot, jml in cur.execute("""
            SELECT kategori, SUM(nominal), COUNT(*)
            FROM transaksi
            WHERE tipe = 'keluar'
            GROUP BY kategori
            ORDER BY SUM(nominal) DESC
        """)
    ]

    all_rows = [
        {"id": r[0], "tanggal": r[1], "kategori": r[2], "keterangan": r[3], "nominal": r[4], "tipe": r[5], "z_score": 0.0, "is_anomaly": False}
        for r in cur.execute("""
            SELECT id, tanggal, kategori, keterangan, nominal, tipe
            FROM transaksi
            ORDER BY tanggal ASC, id ASC
        """)
    ]

    expenses = [r for r in all_rows if r["tipe"] == "keluar"]
    amounts = [r["nominal"] for r in expenses]
    mean = statistics.mean(amounts) if amounts else 0
    stdev = statistics.stdev(amounts) if len(amounts) > 1 else 0

    anomalies = []
    for r in expenses:
        z = (r["nominal"] - mean) / stdev if stdev > 0 else 0
        r["z_score"] = round(z, 2)
        if z >= z_threshold:
            r["is_anomaly"] = True
            anomalies.append(r)

    return {
        "summary": {
            "total_masuk": total_masuk,
            "total_keluar": total_keluar,
            "saldo": saldo,
            "anomaly_count": len(anomalies),
            "mean_expense": round(mean),
            "z_threshold": z_threshold,
            "total_transaksi": len(all_rows),
        },
        "breakdown": breakdown,
        "anomalies": anomalies,
        "transactions": all_rows,
    }


def print_report(data: dict) -> None:
    s = data["summary"]
    print("\n=== FinGuard AI — Ringkasan Keuangan (SQL) ===")
    print(f"Total Pemasukan   : Rp{s['total_masuk']:,.0f}")
    print(f"Total Pengeluaran : Rp{s['total_keluar']:,.0f}")
    print(f"Saldo Bersih      : Rp{s['saldo']:,.0f}")
    print(f"Rata-rata Keluar  : Rp{s['mean_expense']:,.0f}")

    print("\n--- Breakdown Pengeluaran per Kategori ---")
    for b in data["breakdown"]:
        print(f"- {b['kategori']:<15}: Rp{b['total']:,.0f} ({b['jumlah']} transaksi)")

    print(f"\n--- Deteksi Anomali (Z-score >= {s['z_threshold']}) ---")
    if not data["anomalies"]:
        print("[OK] Tidak ditemukan transaksi pengeluaran yang mencurigakan.")
    else:
        for a in data["anomalies"]:
            print(f"[ANOMALI] #{a['id']} | {a['tanggal']} | {a['kategori']} | Rp{a['nominal']:,.0f} (z={a['z_score']:.2f}) -> {a['keterangan']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="FinGuard AI: SQLite Expense Auditor & Anomaly Detector")
    parser.add_argument("--csv", type=Path, help="Path file CSV transaksi untuk diimpor")
    parser.add_argument("--z", type=float, default=1.2, help="Ambang batas Z-score anomali (default: 1.2)")
    parser.add_argument("--export-json", type=Path, help="Export hasil audit ke file JSON untuk dashboard web")
    args = parser.parse_args()

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    if args.csv:
        code = import_csv(conn, args.csv)
        if code != 0:
            conn.close()
            return code

    report = build_report(conn, z_threshold=args.z)
    print_report(report)

    if args.export_json:
        args.export_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\n[OK] Data dashboard berhasil diexport ke {args.export_json}")

    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
