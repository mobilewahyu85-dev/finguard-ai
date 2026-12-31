# FinGuard AI

Lightweight zero-dependency Python CLI tool untuk mengaudit transaksi keuangan UMKM/pribadi menggunakan **SQLite** dan mendeteksi anomali pengeluaran berbasis **Z-score**.

## Fitur Utama
- **Impor CSV ke SQLite**: Menyimpan riwayat transaksi secara lokal dan terstruktur (`finguard.db`).
- **Ringkasan Keuangan (SQL)**: Menghitung total pemasukan, pengeluaran, saldo bersih, serta breakdown per kategori.
- **Deteksi Anomali Statistik**: Menandai pengeluaran tidak wajar dengan ambang batas Z-score yang dapat diatur (`--z`).

## Penggunaan
Impor CSV & jalankan audit:
    python3 finguard.py --csv transaksi.csv

Sesuaikan sensitivitas anomali (Z-score):
    python3 finguard.py --z 1.2
