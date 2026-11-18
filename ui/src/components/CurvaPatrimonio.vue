<script setup lang="ts">
import { computed } from 'vue'
import type { PuntoCurva } from '@/tipos'
import { usdt } from '@/formato'

const props = defineProps<{ puntos: PuntoCurva[]; inicial: number }>()
const W = 520, H = 150, M = 8

const trazo = computed(() => {
  const serie = [{ vela: 'inicio', patrimonio: props.inicial }, ...props.puntos]
  const ys = serie.map((p) => p.patrimonio)
  const min = Math.min(...ys), max = Math.max(...ys), rango = max - min || 1
  const x = (i: number) => M + (i * (W - 2 * M)) / Math.max(serie.length - 1, 1)
  const y = (v: number) => H - M - ((v - min) * (H - 2 * M)) / rango
  return { d: serie.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.patrimonio).toFixed(1)}`).join(' '),
           base: y(props.inicial), ultimo: ys[ys.length - 1] ?? props.inicial }
})
</script>

<template>
  <div class="tarjeta">
    <h3>Patrimonio por vela</h3>
    <svg :viewBox="`0 0 ${W} ${H}`" width="100%" role="img" :aria-label="`Patrimonio actual ${usdt(trazo.ultimo)}`">
      <line :x1="M" :x2="W - M" :y1="trazo.base" :y2="trazo.base" stroke="currentColor" stroke-opacity=".25" stroke-dasharray="4 4" />
      <path :d="trazo.d" fill="none" :stroke="trazo.ultimo >= inicial ? 'var(--verde)' : 'var(--rojo)'" stroke-width="2.2" stroke-linejoin="round" />
    </svg>
    <div class="par"><span>Línea punteada</span><span class="num">saldo inicial {{ usdt(inicial) }}</span></div>
    <div class="par"><span>Ciclos registrados</span><span class="num">{{ puntos.length }}</span></div>
  </div>
</template>
