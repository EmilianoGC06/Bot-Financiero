export type EstadoAgente = 'apagado' | 'activo' | 'en_pausa'

export interface Cuenta {
  usdt: number; eth: number; costo_promedio: number; pnl_realizado: number
  dia_referencia: string; patrimonio_referencia: number
}
export interface Senal {
  par: string; vela: string; precio_cierre: number; rend_1d: number; rend_7d: number; rsi14: number
  volatilidad20: number; pronostico_1d: number; exposicion_actual: number; pnl_no_realizado: number
}
export interface Consejo { decision: 'comprar' | 'vender' | 'esperar'; confianza: number; vela: string; razon: string }
export interface Orden { lado: 'compra' | 'venta'; cantidad: number; precio: number; comision: number; motivo: string }
export interface Ciclo {
  par: string; vela: string; momento: string; pronostico: number; senal: Senal | string; consejo: Consejo | string | null
  demora_s: number | null; plan: string; aprobado: number; motivo: string; precio_valoracion: number; patrimonio: number
  orden?: Orden | null
}
export interface Foto {
  estado: EstadoAgente; par: string; modo: string
  modelo: { etiqueta: string; meta: Record<string, unknown> }
  asesor: string; cuenta: Cuenta; patrimonio: number; saldo_inicial: number
  limites: { exposicion_tope: number; stop_loss: number; perdida_dia_tope: number; vela_vieja_h: number; slippage: number; comision: number }
  ultimo: Ciclo | null
}
export interface Evento { id: number; momento: string; nivel: string; origen: string; detalle: string }
export interface OrdenGuardada extends Orden { id: number; vela: string; momento: string }
export interface PuntoCurva { vela: string; patrimonio: number }
