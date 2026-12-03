<template>
  <section class="page obs-workflow-page" data-testid="obs-workflow-page">
    <header class="page-head">
      <div>
        <h2>观测编录复测封孔工作台</h2>
        <p class="page-desc">
          同一口孔（K12）两页观测：跨页选择 G7 等凭据 → 编录提交出回执 →
          复测 G7-R 核准/交回/送达 → 封孔入口逐项核验并关联当次实际观测。
        </p>
      </div>
    </header>
    <ObsConsole />
    <SealingConsole default-borehole="K12" />
  </section>
</template>

<script setup lang="ts">
import ObsConsole from '@/obs/ObsConsole.vue'
import SealingConsole from '@/obs/SealingConsole.vue'
</script>
