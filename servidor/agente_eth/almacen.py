"""Almacén SQLite.

Cada ciclo se guarda en UNA transacción: el registro del ciclo, la orden (si hubo) y el nuevo
estado de la cuenta. Si el proceso se cae a la mitad, no queda una orden sin su ciclo ni una
cuenta modificada sin registro. La llave primaria (par, vela) impide decidir dos veces la misma vela.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from .cuenta_paper import CuentaPaper
from .esquemas import Orden

TABLAS = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS ciclo (
  par TEXT NOT NULL, vela TEXT NOT NULL, momento TEXT NOT NULL, pronostico REAL, senal TEXT,
  consejo TEXT, respuesta_cruda TEXT, demora_s REAL, plan TEXT, aprobado INTEGER, motivo TEXT,
  precio_valoracion REAL, patrimonio REAL, PRIMARY KEY (par, vela));
CREATE TABLE IF NOT EXISTS orden (
  id INTEGER PRIMARY KEY, par TEXT, vela TEXT, momento TEXT, lado TEXT, cantidad REAL, precio REAL,
  comision REAL, motivo TEXT, FOREIGN KEY (par, vela) REFERENCES ciclo(par, vela));
CREATE TABLE IF NOT EXISTS cuenta (id INTEGER PRIMARY KEY CHECK (id = 1), datos TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evento (
  id INTEGER PRIMARY KEY, momento TEXT, nivel TEXT, origen TEXT, detalle TEXT);
"""


def _ahora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class CicloRepetido(Exception):
    """Ya existe un ciclo para esa vela."""


class Almacen:
    def __init__(self, ruta: Path | str):
        if str(ruta) != ":memory:":
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(ruta), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._mutex = threading.Lock()
        self._db.executescript(TABLAS)

    def _filas(self, sql: str, *p) -> list[dict]:
        with self._mutex:
            return [dict(f) for f in self._db.execute(sql, p)]

    def evento(self, nivel: str, origen: str, detalle: str) -> None:
        with self._mutex:
            self._db.execute("INSERT INTO evento (momento, nivel, origen, detalle) VALUES (?,?,?,?)",
                             (_ahora(), nivel, origen, detalle[:600]))

    def cuenta(self, saldo_inicial: float) -> CuentaPaper:
        f = self._filas("SELECT datos FROM cuenta WHERE id = 1")
        return CuentaPaper.model_validate_json(f[0]["datos"]) if f else CuentaPaper(usdt=saldo_inicial)

    def vela_registrada(self, par: str, vela: str) -> bool:
        return bool(self._filas("SELECT 1 FROM ciclo WHERE par=? AND vela=?", par, vela))

    def cerrar_ciclo(self, registro: dict, orden: Orden | None, cuenta: CuentaPaper) -> None:
        cols = list(registro)
        with self._mutex:
            try:
                self._db.execute("BEGIN IMMEDIATE")
                self._db.execute(f"INSERT INTO ciclo ({','.join(cols)}, momento) VALUES ({','.join('?' * len(cols))}, ?)",
                                 [json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v for v in registro.values()]
                                 + [_ahora()])
                if orden:
                    self._db.execute("INSERT INTO orden (par, vela, momento, lado, cantidad, precio, comision, motivo) "
                                     "VALUES (?,?,?,?,?,?,?,?)", (registro["par"], registro["vela"], _ahora(), orden.lado,
                                                                  orden.cantidad, orden.precio, orden.comision, orden.motivo))
                self._db.execute("INSERT OR REPLACE INTO cuenta (id, datos) VALUES (1, ?)", (cuenta.model_dump_json(),))
                self._db.execute("COMMIT")
            except sqlite3.IntegrityError as e:
                self._db.execute("ROLLBACK")
                raise CicloRepetido(f"La vela {registro['vela']} ya tenía ciclo registrado") from e
            except Exception:
                self._db.execute("ROLLBACK")
                raise

    def ciclos(self, n: int) -> list[dict]:
        return self._filas("SELECT * FROM ciclo ORDER BY vela DESC LIMIT ?", n)

    def ordenes(self, n: int) -> list[dict]:
        return self._filas("SELECT * FROM orden ORDER BY id DESC LIMIT ?", n)

    def eventos(self, n: int) -> list[dict]:
        return self._filas("SELECT * FROM evento ORDER BY id DESC LIMIT ?", n)

    def curva(self) -> list[dict]:
        return self._filas("SELECT vela, patrimonio FROM ciclo ORDER BY vela")
