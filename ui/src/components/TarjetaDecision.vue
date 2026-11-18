<script setup lang="ts">
import { computed } from 'vue'
import type { Consejo, Foto, Senal } from '@/tipos'
import { conSigno, leer, porc, usdt } from '@/formato'

const props = defineProps<{ foto: Foto }>()
const ciclo = computed(() => props.foto.ultimo)
const senal = computed(() => leer<Senal>(ciclo.value?.senal))
const consejo = computed(() => leer<Consejo>(ciclo.value?.consejo))
const color = (v?: number) => (v == null ? '' : v > 0 ? 'sube' : v < 0 ? 'baja' : 'neutro')
</script>

<template>
  <div class="tarjeta">
    <h3>Última vela evaluada · {{ ciclo?.vela ?? 'sin ciclos' }}</h3>
    <template v-if="ciclo && senal">
      <div class="par"><span>Cierre {{ foto.par }}</span><span class="num">{{ usdt(senal.precio_cierre) }}</span></div>
      <div class="par"><span>Rendimiento 1 d / 7 d</span>
        <span class="num"><b :class="color(senal.rend_1d)">{{ conSigno(senal.rend_1d) }}</b> · <b :class="color(senal.rend_7d)">{{ conSigno(senal.rend_7d) }}</b></span></div>
      <div class="par"><span>RSI 14 · Volatilidad 20 d</span><span class="num">{{ senal.rsi14.toFixed(1) }} · {{ porc(senal.volatilidad20) }}</span></div>
      <div class="par"><span>Pronóstico MLP (t+1)</span><span class="num" :class="color(senal.pronostico_1d)">{{ conSigno(senal.pronostico_1d, 3) }}</span></div>
      <div class="par"><span>Asesor ({{ foto.asesor }})</span>
        <span>{{ consejo ? `${consejo.decision} · confianza ${porc(consejo.confianza, 0)}` : 'sin consejo válido' }}</span></div>
      <div class="par"><span>Guardia de riesgo</span><span :class="ciclo.aprobado ? 'sube' : 'baja'">{{ ciclo.aprobado ? 'aprobado' : 'rechazado' }} · {{ ciclo.plan }}</span></div>
      <div class="par"><span>Motivo</span><span>{{ ciclo.motivo }}</span></div>
      <div class="par"><span>Tiempo de respuesta del LLM</span><span class="num">{{ ciclo.demora_s != null ? `${ciclo.demora_s.toFixed(1)} s` : '—' }}</span></div>
      <blockquote v-if="consejo">{{ consejo.razon }}</blockquote>
    </template>
    <p v-else class="num" style="color:var(--tenue)">Arranca el agente y pulsa «Evaluar vela» para el primer ciclo.</p>
  </div>
</template>
