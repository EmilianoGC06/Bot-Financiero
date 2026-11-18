import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import type { Ciclo, Evento, Foto, OrdenGuardada, PuntoCurva } from '@/tipos'

const LLAVE = 'agente-eth-token'

function tokenGuardado(): string {
  try { return sessionStorage.getItem(LLAVE) ?? '' } catch { return '' }
}

export function useAgente(cadaMs = 4000) {
  const token = ref(tokenGuardado())
  const foto = shallowRef<Foto | null>(null)
  const ciclos = shallowRef<Ciclo[]>([])
  const ordenes = shallowRef<OrdenGuardada[]>([])
  const eventos = shallowRef<Evento[]>([])
  const curva = shallowRef<PuntoCurva[]>([])
  const mensaje = ref('')
  const trabajando = ref(false)
  let reloj: ReturnType<typeof setInterval> | undefined

  async function llamar<T>(ruta: string, metodo: 'GET' | 'POST' = 'GET'): Promise<T> {
    const r = await fetch(ruta, { method: metodo, headers: { Authorization: `Bearer ${token.value}` } })
      .catch(() => { throw new Error('No hay conexión con el servidor del agente (127.0.0.1:8080).') })
    if (r.status === 401) { olvidarToken(); throw new Error('Token rechazado.') }
    if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `Error HTTP ${r.status}`)
    return r.json() as Promise<T>
  }

  async function actualizar() {
    if (!token.value) return
    try {
      ;[foto.value, ciclos.value, ordenes.value, eventos.value, curva.value] = await Promise.all([
        llamar<Foto>('/v1/estado'), llamar<Ciclo[]>('/v1/ciclos?n=25'), llamar<OrdenGuardada[]>('/v1/ordenes?n=25'),
        llamar<Evento[]>('/v1/eventos?n=25'), llamar<PuntoCurva[]>('/v1/curva'),
      ])
    } catch (e) { mensaje.value = (e as Error).message }
  }

  async function orden(accion: 'arrancar' | 'pausar' | 'apagar' | 'evaluar') {
    trabajando.value = true
    try {
      const r = await llamar<Record<string, unknown>>(`/v1/agente/${accion}`, 'POST')
      mensaje.value = accion === 'evaluar' ? `Evaluación: ${String(r.resultado)}` : ''
      await actualizar()
    } catch (e) { mensaje.value = (e as Error).message } finally { trabajando.value = false }
  }

  function fijarToken(valor: string) {
    token.value = valor.trim()
    try { sessionStorage.setItem(LLAVE, token.value) } catch { /* solo en memoria */ }
    mensaje.value = ''
    actualizar()
  }

  function olvidarToken() {
    token.value = ''
    try { sessionStorage.removeItem(LLAVE) } catch { /* nada que borrar */ }
  }

  onMounted(() => { actualizar(); reloj = setInterval(actualizar, cadaMs) })
  onBeforeUnmount(() => clearInterval(reloj))

  return { token, foto, ciclos, ordenes, eventos, curva, mensaje, trabajando, orden, fijarToken, olvidarToken }
}
