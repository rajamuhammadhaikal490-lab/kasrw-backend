from fastapi import FastAPI, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from decimal import Decimal
from datetime import datetime, date
import mysql.connector
import os
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Kas RW API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_db():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT") or 3306),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    )

def normalize_tanggal(tanggal: str):
    try:
        return datetime.strptime(tanggal.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Format tanggal salah. Gunakan format YYYY-MM-DD, contoh: 2025-01-15"
        )

def normalize_jenis(jenis: str):
    jenis = jenis.lower().strip()
    if jenis not in ["pemasukan", "pengeluaran"]:
        raise HTTPException(
            status_code=400,
            detail="Jenis harus 'pemasukan' atau 'pengeluaran'"
        )
    return jenis

def json_ready(row):
    for key, value in row.items():
        if isinstance(value, (date, datetime)):
            row[key] = value.isoformat()
        elif isinstance(value, Decimal):
            row[key] = float(value)
    return row

class TransaksiBase(BaseModel):
    tanggal: str
    keterangan: str
    jenis: str
    jumlah: float

class TransaksiUpdate(BaseModel):
    tanggal: Optional[str] = None
    keterangan: Optional[str] = None
    jenis: Optional[str] = None
    jumlah: Optional[float] = None

@app.on_event("startup")
def init_db():
    db = get_db()
    cursor = db.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transaksi (
            id INT AUTO_INCREMENT PRIMARY KEY,
            tanggal DATE NOT NULL,
            keterangan VARCHAR(255) NOT NULL,
            jenis VARCHAR(30) NOT NULL,
            jumlah DECIMAL(12,2) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.commit()
    cursor.close()
    db.close()

@app.get("/")
def root():
    return {"message": "Kas RW API berjalan"}

@app.get("/transaksi")
def get_all():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT * FROM transaksi ORDER BY tanggal DESC")
    rows = cursor.fetchall()

    cursor.close()
    db.close()

    return [json_ready(row) for row in rows]

@app.get("/transaksi/{id}")
def get_one(id: int):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT * FROM transaksi WHERE id = %s", (id,))
    row = cursor.fetchone()

    cursor.close()
    db.close()

    if not row:
        raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")

    return json_ready(row)

@app.post("/transaksi", status_code=201)
def create(
    data: TransaksiBase = Body(
        ...,
        example={
            "tanggal": "2025-01-15",
            "keterangan": "Iuran warga RT 01",
            "jenis": "pemasukan",
            "jumlah": 50000
        }
    )
):
    tanggal_benar = normalize_tanggal(data.tanggal)
    jenis_benar = normalize_jenis(data.jenis)

    db = get_db()
    cursor = db.cursor()

    cursor.execute(
        """
        INSERT INTO transaksi (tanggal, keterangan, jenis, jumlah)
        VALUES (%s, %s, %s, %s)
        """,
        (
            tanggal_benar,
            data.keterangan,
            jenis_benar,
            data.jumlah
        ),
    )

    db.commit()
    new_id = cursor.lastrowid

    cursor.close()
    db.close()

    return {
        "id": new_id,
        "message": "Transaksi berhasil ditambahkan"
    }

@app.put("/transaksi/{id}")
def update(id: int, data: TransaksiUpdate):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT * FROM transaksi WHERE id = %s", (id,))
    row = cursor.fetchone()

    if not row:
        cursor.close()
        db.close()
        raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")

    tanggal_baru = data.tanggal if data.tanggal is not None else row["tanggal"].isoformat()
    keterangan_baru = data.keterangan if data.keterangan is not None else row["keterangan"]
    jenis_baru = data.jenis if data.jenis is not None else row["jenis"]
    jumlah_baru = data.jumlah if data.jumlah is not None else row["jumlah"]

    tanggal_benar = normalize_tanggal(tanggal_baru)
    jenis_benar = normalize_jenis(jenis_baru)

    cursor.execute(
        """
        UPDATE transaksi
        SET tanggal=%s, keterangan=%s, jenis=%s, jumlah=%s
        WHERE id=%s
        """,
        (
            tanggal_benar,
            keterangan_baru,
            jenis_benar,
            jumlah_baru,
            id,
        ),
    )

    db.commit()

    cursor.close()
    db.close()

    return {"message": "Transaksi berhasil diperbarui"}

@app.delete("/transaksi/{id}")
def delete(id: int):
    db = get_db()
    cursor = db.cursor()

    cursor.execute("DELETE FROM transaksi WHERE id = %s", (id,))
    db.commit()
    affected = cursor.rowcount

    cursor.close()
    db.close()

    if affected == 0:
        raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")

    return {"message": "Transaksi berhasil dihapus"}