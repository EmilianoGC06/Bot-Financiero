"""API HTTP del agente (FastAPI). Documentación en /docs.

Autenticación: `Authorization: Bearer <AGENTE_TOKEN>` en todas las rutas salvo /v1/salud.
Arranque: uvicorn agente_eth.api:crear_app --factory --host 127.0.0.1 --port 8080
"""
from __future__ import annotations

import hmac
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import VERSION
from .ajustes import Ajustes, desde_entorno
from .almacen import Almacen
from .asesor_llm import AsesorCaido, AsesorOllama
from .mercado import FuenteMEXC
from .motor import Motor
from .pronostico import abrir_modelo


def motor_por_defecto(aj: Ajustes) -> Motor:
    return Motor(aj, Almacen(aj.ruta(aj.ruta_bd)), FuenteMEXC(aj.mexc_base),
                 AsesorOllama(aj.llm_url, aj.llm_modelo, aj.llm_espera_s), abrir_modelo(aj.ruta(aj.ruta_modelo)))


def crear_app(aj: Ajustes | None = None, fabrica: Callable[[Ajustes], Motor] = motor_por_defecto) -> FastAPI:
    aj = aj or desde_entorno()
    portador = HTTPBearer(auto_error=False)

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        app.state.motor = fabrica(aj)
        yield
        motor: Motor = app.state.motor
        await motor.apagar()
        await motor.fuente.cerrar(); await motor.asesor.cerrar()

    app = FastAPI(title="Agente ETH/USDT", version=VERSION, lifespan=ciclo_de_vida,
                  description="Agente académico: MLP + asesor LLM local (Ollama) + cuenta Paper sobre datos públicos de MEXC.")
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5180", "http://127.0.0.1:5180"],
                       allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])

    def motor() -> Motor:
        return app.state.motor

    def autorizado(cred: HTTPAuthorizationCredentials | None = Depends(portador)) -> None:
        if cred is None or not hmac.compare_digest(cred.credentials.encode(), aj.token.encode()):
            app.state.motor.almacen.evento("aviso", "api", "intento con token inválido o ausente")
            raise HTTPException(401, "Token inválido", headers={"WWW-Authenticate": "Bearer"})

    privado = [Depends(autorizado)]

    @app.get("/v1/salud")
    async def salud():
        return {"version": VERSION, "modo": aj.modo, "par": aj.par}

    @app.get("/v1/estado", dependencies=privado)
    async def estado(m: Motor = Depends(motor)):
        return m.foto()

    @app.post("/v1/agente/arrancar", dependencies=privado)
    async def arrancar(m: Motor = Depends(motor)):
        return {"estado": m.arrancar()}

    @app.post("/v1/agente/pausar", dependencies=privado)
    async def pausar(m: Motor = Depends(motor)):
        return {"estado": m.pausar()}

    @app.post("/v1/agente/apagar", dependencies=privado)
    async def apagar(m: Motor = Depends(motor)):
        return {"estado": await m.apagar()}

    @app.post("/v1/agente/evaluar", dependencies=privado)
    async def evaluar_ahora(m: Motor = Depends(motor)):
        if m.estado != "activo":
            raise HTTPException(409, f"El agente está {m.estado}; arráncalo para evaluar.")
        return await m.evaluar()

    @app.get("/v1/asesor", dependencies=privado)
    async def asesor(m: Motor = Depends(motor)):
        try:
            return await m.asesor.diagnostico()
        except AsesorCaido as e:
            raise HTTPException(503, str(e))

    @app.get("/v1/ciclos", dependencies=privado)
    async def ciclos(n: int = Query(30, ge=1, le=500), m: Motor = Depends(motor)):
        return m.almacen.ciclos(n)

    @app.get("/v1/ordenes", dependencies=privado)
    async def ordenes(n: int = Query(30, ge=1, le=500), m: Motor = Depends(motor)):
        return m.almacen.ordenes(n)

    @app.get("/v1/eventos", dependencies=privado)
    async def eventos(n: int = Query(30, ge=1, le=500), m: Motor = Depends(motor)):
        return m.almacen.eventos(n)

    @app.get("/v1/curva", dependencies=privado)
    async def curva(m: Motor = Depends(motor)):
        return m.almacen.curva()

    return app
