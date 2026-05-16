<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import {
  createChart,
  deleteChart,
  downloadChart,
  fetchChartColumns,
  fetchCharts,
  type ChartRecord,
  type ChartSourceType,
  type ChartType
} from "../api/charts";
import { fetchDatasets, type Dataset } from "../api/datasets";
import { fetchExperiments, type Experiment } from "../api/experiments";

const datasets = ref<Dataset[]>([]);
const experiments = ref<Experiment[]>([]);
const charts = ref<ChartRecord[]>([]);
const columns = ref<string[]>([]);
const sourceType = ref<ChartSourceType>("dataset");
const sourceId = ref("");
const chartType = ref<ChartType>("line");
const xColumn = ref("");
const yColumn = ref("");
const valueColumn = ref("");
const title = ref("");
const xLabel = ref("");
const yLabel = ref("");
const loading = ref(false);
const submitting = ref(false);
const statusMessage = ref("");
const errorMessage = ref("");

const isHeatmap = computed(() => chartType.value === "heatmap");

const sourceOptions = computed(() => {
  if (sourceType.value === "dataset") {
    return datasets.value.map((dataset) => ({ id: dataset.id, label: `${dataset.id} / ${dataset.name}` }));
  }
  return experiments.value
    .filter((experiment) => experiment.result_table_path)
    .map((experiment) => ({ id: experiment.id, label: `${experiment.id} / ${experiment.name}` }));
});

async function loadAll() {
  loading.value = true;
  errorMessage.value = "";
  try {
    const [datasetRecords, experimentRecords, chartRecords] = await Promise.all([
      fetchDatasets(),
      fetchExperiments(),
      fetchCharts()
    ]);
    datasets.value = datasetRecords;
    experiments.value = experimentRecords;
    charts.value = chartRecords;
    if (!sourceId.value && sourceOptions.value[0]) sourceId.value = sourceOptions.value[0].id;
    await loadColumns();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "图表数据加载失败。";
  } finally {
    loading.value = false;
  }
}

async function loadColumns() {
  columns.value = [];
  xColumn.value = "";
  yColumn.value = "";
  valueColumn.value = "";
  if (!sourceId.value) return;
  const result = await fetchChartColumns(sourceType.value, sourceId.value);
  columns.value = result.columns;
  xColumn.value = result.columns[0] ?? "";
  yColumn.value = result.columns[1] ?? result.columns[0] ?? "";
  valueColumn.value = result.columns[2] ?? result.columns[1] ?? result.columns[0] ?? "";
}

async function submit() {
  submitting.value = true;
  statusMessage.value = "";
  errorMessage.value = "";
  try {
    const result = await createChart({
      source_type: sourceType.value,
      source_id: sourceId.value,
      chart_type: chartType.value,
      x_column: xColumn.value,
      y_column: yColumn.value,
      value_column: isHeatmap.value ? valueColumn.value : undefined,
      title: title.value,
      x_label: xLabel.value || undefined,
      y_label: yLabel.value || undefined
    });
    statusMessage.value = result.message;
    title.value = "";
    xLabel.value = "";
    yLabel.value = "";
    charts.value = await fetchCharts();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "图表生成失败。";
  } finally {
    submitting.value = false;
  }
}

async function removeChart(chartId: string) {
  statusMessage.value = "";
  errorMessage.value = "";
  try {
    const result = await deleteChart(chartId);
    statusMessage.value = result.message;
    charts.value = await fetchCharts();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "图表删除失败。";
  }
}

watch(sourceType, () => {
  sourceId.value = sourceOptions.value[0]?.id ?? "";
  void loadColumns();
});

watch(sourceId, () => {
  void loadColumns();
});

onMounted(loadAll);
</script>

<template>
  <div class="view-stack">
    <header class="page-header">
      <div>
        <h1>图表生成</h1>
        <p>从数据版本或实验结果表生成 PNG 图表，保留来源与配置，服务论文证据链。</p>
      </div>
      <button class="secondary-button" type="button" @click="loadAll">刷新</button>
    </header>

    <section class="panel">
      <h2>生成 PNG 图表</h2>
      <div v-if="loading" class="empty-state">正在加载图表来源...</div>
      <form v-else class="form-grid" @submit.prevent="submit">
        <label>
          <span>数据源类型</span>
          <select v-model="sourceType">
            <option value="dataset">数据版本 dataset</option>
            <option value="experiment_result">实验结果 experiment_result</option>
          </select>
        </label>
        <label>
          <span>数据源</span>
          <select v-model="sourceId" required>
            <option v-for="source in sourceOptions" :key="source.id" :value="source.id">{{ source.label }}</option>
          </select>
        </label>
        <label>
          <span>x 列</span>
          <select v-model="xColumn" required>
            <option v-for="column in columns" :key="column" :value="column">{{ column }}</option>
          </select>
        </label>
        <label>
          <span>y 列</span>
          <select v-model="yColumn" required>
            <option v-for="column in columns" :key="column" :value="column">{{ column }}</option>
          </select>
        </label>
        <label>
          <span>图表类型</span>
          <select v-model="chartType">
            <option value="line">折线图</option>
            <option value="bar">柱状图</option>
            <option value="scatter">散点图</option>
            <option value="heatmap">热力图</option>
          </select>
        </label>
        <label v-if="isHeatmap">
          <span>热力图数值列</span>
          <select v-model="valueColumn" required>
            <option v-for="column in columns" :key="column" :value="column">{{ column }}</option>
          </select>
        </label>
        <label>
          <span>标题</span>
          <input v-model="title" required placeholder="例如：误差随时间变化" />
        </label>
        <label>
          <span>x 轴名</span>
          <input v-model="xLabel" placeholder="默认使用 x 列名" />
        </label>
        <label>
          <span>y 轴名</span>
          <input v-model="yLabel" placeholder="默认使用 y 列名" />
        </label>
        <button
          class="primary-button"
          type="submit"
          :disabled="submitting || !sourceId || !xColumn || !yColumn || (isHeatmap && !valueColumn)"
        >
          {{ submitting ? "正在生成..." : "生成图表" }}
        </button>
      </form>
      <p class="hint-text">
        第一版支持 PNG、折线图、柱状图、散点图和热力图。热力图使用 x/y/value 三列透视为矩阵，重复组合默认取均值。
      </p>
      <p v-if="statusMessage" class="status success">{{ statusMessage }}</p>
      <p v-if="errorMessage" class="status error">{{ errorMessage }}</p>
    </section>

    <section class="panel">
      <h2>图表列表</h2>
      <div v-if="charts.length === 0" class="empty-state">还没有生成图表。</div>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>图表</th>
              <th>来源</th>
              <th>类型</th>
              <th>尺寸</th>
              <th>生成时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="chart in charts" :key="chart.id">
              <td>
                <strong>{{ chart.id }}</strong>
                <span>{{ chart.title }}</span>
              </td>
              <td><code>{{ chart.source_type }} / {{ chart.source_id }}</code></td>
              <td>{{ chart.chart_type }}</td>
              <td>{{ chart.width }} x {{ chart.height }} @ {{ chart.dpi }}dpi</td>
              <td>{{ chart.created_at }}</td>
              <td>
                <div class="download-actions">
                  <button class="download-link" type="button" @click="downloadChart(chart.id)">下载 PNG</button>
                  <button class="download-link danger-link" type="button" @click="removeChart(chart.id)">删除</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
