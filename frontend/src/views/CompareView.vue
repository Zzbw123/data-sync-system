<script setup lang="ts">
import { onMounted, ref } from "vue";
import { compareExperiments, type CompareResult } from "../api/compare";
import { fetchExperiments, type Experiment } from "../api/experiments";

const experiments = ref<Experiment[]>([]);
const selectedIds = ref<string[]>([]);
const loading = ref(false);
const submitting = ref(false);
const errorMessage = ref("");
const result = ref<CompareResult | null>(null);

async function loadExperiments() {
  loading.value = true;
  errorMessage.value = "";
  try {
    experiments.value = await fetchExperiments();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "实验列表加载失败。";
  } finally {
    loading.value = false;
  }
}

async function submit() {
  submitting.value = true;
  errorMessage.value = "";
  result.value = null;
  try {
    result.value = await compareExperiments(selectedIds.value);
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "实验对比失败。";
  } finally {
    submitting.value = false;
  }
}

onMounted(loadExperiments);
</script>

<template>
  <div class="view-stack">
    <header class="page-header">
      <div>
        <h1>多实验结果对比</h1>
        <p>选择两个或更多实验，检查数据版本一致性并对比指标。</p>
      </div>
      <button class="secondary-button" type="button" @click="loadExperiments">刷新实验</button>
    </header>

    <section class="panel">
      <h2>选择实验</h2>
      <div v-if="loading" class="empty-state">正在加载实验...</div>
      <div v-else-if="experiments.length < 2" class="empty-state">至少导入两个实验后才能对比。</div>
      <div v-else class="selection-list">
        <label v-for="experiment in experiments" :key="experiment.id" class="check-row">
          <input v-model="selectedIds" type="checkbox" :value="experiment.id" />
          <span>
            <strong>{{ experiment.id }}</strong>
            {{ experiment.name }} / 数据版本 {{ experiment.dataset_id }}
          </span>
        </label>
      </div>
      <button class="primary-button" type="button" :disabled="submitting || selectedIds.length < 2" @click="submit">
        {{ submitting ? "正在对比..." : "开始对比" }}
      </button>
      <p v-if="errorMessage" class="status error">{{ errorMessage }}</p>
    </section>

    <section v-if="result" class="panel">
      <h2>对比结果</h2>
      <p class="status" :class="result.data_consistent ? 'success' : 'warning'">
        {{ result.message }} 数据版本一致：{{ result.data_consistent ? "是" : "否" }}
      </p>
      <ul v-if="result.warnings.length" class="warning-list">
        <li v-for="warning in result.warnings" :key="warning">{{ warning }}</li>
      </ul>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>指标</th>
              <th v-for="id in result.experiment_ids" :key="id">{{ id }}</th>
              <th>末项-首项</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in result.metrics" :key="row.metric_name">
              <td><strong>{{ row.metric_name }}</strong></td>
              <td v-for="id in result.experiment_ids" :key="id">{{ row.values[id] ?? "-" }}</td>
              <td>{{ row.numeric_delta ?? "-" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

