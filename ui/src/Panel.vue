<script setup lang="ts">
import { computed, ref } from 'vue'
import CurvaPatrimonio from '@/components/CurvaPatrimonio.vue'
import TarjetaDecision from '@/components/TarjetaDecision.vue'
import { useAgente } from '@/composables/useAgente'
import { conSigno, leer, porc, usdt } from '@/formato'
import type { Consejo } from '@/tipos'

const { token, foto, ciclos, ordenes, eventos, curva, mensaje, trabajando, orden, fijarToken, olvidarToken } = useAgente()
const borrador = ref('')
const vista = ref<'ciclos' | 'ordenes' | 'bitacora'>('ciclos')

const rendimiento = computed(() => (foto.value ? foto.value.patrimonio / foto.value.saldo_inicial - 1 : null))
const exposicion = computed(() => {
  const f = foto.value
  if (!f || !f.ultimo) return 0
  return (f.cuenta.eth * f.ultimo.precio_valoracion) / f.patrimonio
})
const insignia = computed(() => ({ activo: 'viva', en_pausa: 'pausa', apagado: 'off' })[foto.value?.estado ?? 'apagado'])
</script>

<template>
  <section v-if="!token" class="acceso tarjeta">
    <h3>Agente ETH/USDT · acceso</h3>
    <form @submit.prevent="fijarToken(borrador); borrador = ''">
      <input v-model="borrador" type="password" placeholder="AGENTE_TOKEN del archivo .env" autocomplete="off" />
      <button :disabled="!borrador">Entrar</button>
    </form>
    <p v-if="mensaje" class="nota">{{ mensaje }}</p>
  </section>

  <div v-else class="lienzo">
    <header class="cabecera">
      <div class="marca">
        <h1>Agente {{ foto?.par ?? 'ETHUSDT' }}</h1>
        <span class="etiqueta" :class="insignia">{{ foto?.estado ?? '…' }}</span>
        <span class="etiqueta">{{ foto?.modo ?? 'PAPER' }} · sin órdenes reales</span>
      </div>
      <div class="mandos">
        <button class="principal" :disabled="trabajando || foto?.estado === 'activo'" @click="orden('arrancar')">
          {{ foto?.estado === 'en_pausa' ? 'Reanudar' : 'Arrancar' }}</button>
        <button :disabled="trabajando || foto?.estado !== 'activo'" @click="orden('pausar')">Pausar</button>
        <button :disabled="trabajando || foto?.estado === 'apagado'" @click="orden('apagar')">Apagar</button>
        <button :disabled="trabajando || foto?.estado !== 'activo'" @click="orden('evaluar')">Evaluar vela</button>
        <button @click="olvidarToken">Salir</button>
      </div>
    </header>
    <p v-if="mensaje" class="nota">{{ mensaje }}</p>

    <template v-if="foto">
      <div class="kpis">
        <div class="kpi"><small>Patrimonio</small><strong>{{ usdt(foto.patrimonio) }}</strong></div>
        <div class="kpi"><small>Resultado</small><strong :class="(rendimiento ?? 0) >= 0 ? 'sube' : 'baja'">{{ conSigno(rendimiento) }}</strong></div>
        <div class="kpi"><small>USDT · ETH</small><strong>{{ foto.cuenta.usdt.toFixed(2) }} · {{ foto.cuenta.eth.toFixed(4) }}</strong></div>
        <div class="kpi"><small>Exposición</small><strong>{{ porc(exposicion, 0) }} <span style="color:var(--tenue);font-size:.8rem">/ tope {{ porc(foto.limites.exposicion_tope, 0) }}</span></strong></div>
        <div class="kpi"><small>Modelo</small><strong style="font-size:.9rem">{{ foto.modelo.etiqueta }}</strong></div>
      </div>

      <div class="columnas">
        <TarjetaDecision :foto="foto" />
        <div style="display:grid;gap:12px">
          <CurvaPatrimonio :puntos="curva" :inicial="foto.saldo_inicial" />
          <div class="tarjeta">
            <h3>Límites fijos</h3>
            <div class="par"><span>Stop-loss</span><span class="num">{{ porc(foto.limites.stop_loss, 0) }} bajo costo promedio</span></div>
            <div class="par"><span>Pérdida máxima del día</span><span class="num">{{ porc(foto.limites.perdida_dia_tope, 0) }}</span></div>
            <div class="par"><span>Antigüedad máxima de vela</span><span class="num">{{ foto.limites.vela_vieja_h }} h</span></div>
            <div class="par"><span>Slippage · comisión</span><span class="num">{{ porc(foto.limites.slippage) }} · {{ porc(foto.limites.comision) }}</span></div>
          </div>
        </div>
      </div>
    </template>

    <nav class="pestanas">
      <button :class="{ activa: vista === 'ciclos' }" @click="vista = 'ciclos'">Ciclos</button>
      <button :class="{ activa: vista === 'ordenes' }" @click="vista = 'ordenes'">Órdenes</button>
      <button :class="{ activa: vista === 'bitacora' }" @click="vista = 'bitacora'">Bitácora</button>
    </nav>
    <div class="tarjeta desliza" style="margin-top:8px">
      <table v-if="vista === 'ciclos'" class="tabla">
        <thead><tr><th>Vela</th><th>MLP</th><th>Asesor</th><th>Plan</th><th>Motivo</th><th>Patrimonio</th></tr></thead>
        <tbody>
          <tr v-for="c in ciclos" :key="c.vela">
            <td class="num">{{ c.vela }}</td><td class="num">{{ conSigno(c.pronostico, 3) }}</td>
            <td>{{ leer<Consejo>(c.consejo)?.decision ?? '—' }}</td>
            <td :class="c.aprobado ? 'sube' : 'baja'">{{ c.plan }}</td><td>{{ c.motivo }}</td>
            <td class="num">{{ usdt(c.patrimonio) }}</td>
          </tr>
          <tr v-if="!ciclos.length"><td colspan="6">Todavía no hay ciclos.</td></tr>
        </tbody>
      </table>
      <table v-else-if="vista === 'ordenes'" class="tabla">
        <thead><tr><th>Vela</th><th>Lado</th><th>Cantidad ETH</th><th>Precio</th><th>Comisión</th><th>Motivo</th></tr></thead>
        <tbody>
          <tr v-for="o in ordenes" :key="o.id">
            <td class="num">{{ o.vela }}</td><td :class="o.lado === 'compra' ? 'sube' : 'baja'">{{ o.lado }}</td>
            <td class="num">{{ o.cantidad.toFixed(4) }}</td><td class="num">{{ usdt(o.precio) }}</td>
            <td class="num">{{ o.comision.toFixed(2) }}</td><td>{{ o.motivo }}</td>
          </tr>
          <tr v-if="!ordenes.length"><td colspan="6">Sin órdenes simuladas.</td></tr>
        </tbody>
      </table>
      <table v-else class="tabla">
        <thead><tr><th>Momento (UTC)</th><th>Nivel</th><th>Origen</th><th>Detalle</th></tr></thead>
        <tbody>
          <tr v-for="e in eventos" :key="e.id">
            <td class="num">{{ e.momento }}</td>
            <td :class="e.nivel === 'error' ? 'baja' : e.nivel === 'aviso' ? 'neutro' : ''">{{ e.nivel }}</td>
            <td>{{ e.origen }}</td><td>{{ e.detalle }}</td>
          </tr>
          <tr v-if="!eventos.length"><td colspan="4">Bitácora vacía.</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
