<script setup lang="ts">
import { onMounted, ref } from "vue";
import { CHARTS_ENABLED } from "../api/client";
import { fetchCharts, type ChartRecord } from "../api/charts";
import { fetchExperiments, type Experiment } from "../api/experiments";
import { exportReport, type ReportExportResult } from "../api/report";
import EvidenceChainPanel from "../components/EvidenceChainPanel.vue";

const experiments = ref<Experiment[]>([]);
const charts = ref<ChartRecord[]>([]);
const selectedIds = ref<string[]>([]);
const selectedChartIds = ref<string[]>([]);
const exportPath = ref("");
const loading = ref(false);
const submitting = ref(false);
const errorMessage = ref("");
const result = ref<ReportExportResult | null>(null);

async function loadOptions() {
  loading.value = true;
  errorMessage.value = "";
  try {
    experiments.value = await fetchExperiments();
    charts.value = CHARTS_ENABLED ? await fetchCharts() : [];
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "导出选项加载失败。";
  } finally {
    loading.value = false;
  }
}

async function submit() {
  submitting.value = true;
  errorMessage.value = "";
  result.value = null;
  try {
    result.value = await exportReport(selectedIds.value, exportPath.value || undefined, selectedChartIds.value);
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "证据链导出失败。";
  } finally {
    submitting.value = false;
  }
}

onMounted(loadOptions);
</script>

<template>
  <div class="view-stack">
    <header class="page-header">
      <div>
        <h1>论文证据链导出</h1>
        <p>把数据版本、hash、实验配置、指标、对比提醒和可选图表导出为 Markdown 摘要。</p>
      </div>
      <button class="secondary-button" type="button" @click="loadOptions">刷新</button>
    </header>

    <section class="panel">
      <h2>选择导出内容</h2>
      <div v-if="loading" class="empty-state">正在加载导出选项...</div>
      <template v-else>
        <div v-if="experiments.length === 0" class="empty-state">还没有可导出的实验。</div>
        <div v-else class="selection-list">
          <label v-for="experiment in experiments" :key="experiment.id" class="check-row">
            <input v-model="selectedIds" type="checkbox" :value="experiment.id" />
            <span>
              <strong>{{ experiment.id }}</strong>
              {{ experiment.name }} / 数据版本 {{ experiment.dataset_id }}
            </span>
          </label>
        </div>

        <div v-if="CHARTS_ENABLED" class="selection-list">
          <h3 class="subsection-title">可选图表</h3>
          <div v-if="charts.length === 0" class="empty-state">暂无图表，报告仍可按旧逻辑导出。</div>
          <label v-for="chart in charts" v-else :key="chart.id" class="check-row">
            <input v-model="selectedChartIds" type="checkbox" :value="chart.id" />
            <span>
              <strong>{{ chart.id }}</strong>
              {{ chart.title }} / {{ chart.source_type }} {{ chart.source_id }}
            </span>
          </label>
        </div>
      </template>

      <label class="single-field">
        <span>导出路径</span>
        <input v-model="exportPath" placeholder="留空则导出到 reports/evidence_*.md" />
      </label>
      <button class="primary-button" type="button" :disabled="submitting || selectedIds.length === 0" @click="submit">
        {{ submitting ? "正在导出..." : "导出证据链" }}
      </button>
      <p v-if="errorMessage" class="status error">{{ errorMessage }}</p>
    </section>

    <EvidenceChainPanel :result="result" />
  </div>
</template>
