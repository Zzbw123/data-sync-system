<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { fetchDatasets, type Dataset } from "../api/datasets";
import { fetchExperiments, type Experiment, uploadExperiment } from "../api/experiments";
import ExperimentTable from "../components/ExperimentTable.vue";

const datasets = ref<Dataset[]>([]);
const experiments = ref<Experiment[]>([]);
const selectedExperimentFiles = ref<File[]>([]);
const datasetId = ref("");
const name = ref("");
const note = ref("");
const loading = ref(false);
const submitting = ref(false);
const statusMessage = ref("");
const errorMessage = ref("");
const warnings = ref<string[]>([]);

const hasDatasets = computed(() => datasets.value.length > 0);
const hasExperimentFiles = computed(() => selectedExperimentFiles.value.length > 0);

function onExperimentFilesChange(event: Event) {
  const input = event.target as HTMLInputElement;
  selectedExperimentFiles.value = Array.from(input.files ?? []);
}

async function loadAll() {
  loading.value = true;
  errorMessage.value = "";
  try {
    const [datasetRecords, experimentRecords] = await Promise.all([fetchDatasets(), fetchExperiments()]);
    datasets.value = datasetRecords;
    experiments.value = experimentRecords;
    if (!datasetId.value && datasetRecords[0]) datasetId.value = datasetRecords[0].id;
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "实验列表加载失败。";
  } finally {
    loading.value = false;
  }
}

async function submit() {
  if (!hasExperimentFiles.value) {
    errorMessage.value = "请先选择包含 config.yaml 和 metrics.json 的实验目录。";
    statusMessage.value = "";
    return;
  }

  submitting.value = true;
  statusMessage.value = "正在上传并校验实验目录结构...";
  errorMessage.value = "";
  warnings.value = [];
  try {
    const result = await uploadExperiment(selectedExperimentFiles.value, {
      dataset_id: datasetId.value,
      name: name.value || undefined,
      note: note.value || undefined
    });
    statusMessage.value = result.message;
    warnings.value = result.experiment.warnings ?? [];
    selectedExperimentFiles.value = [];
    name.value = "";
    note.value = "";
    const fileInput = document.getElementById("experiment-upload-input") as HTMLInputElement | null;
    if (fileInput) fileInput.value = "";
    await loadAll();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "实验导入失败。";
    statusMessage.value = "";
  } finally {
    submitting.value = false;
  }
}

onMounted(loadAll);
</script>

<template>
  <div class="view-stack">
    <header class="page-header">
      <div>
        <h1>实验导入</h1>
        <p>校验实验目录，绑定数据版本，登记配置、结果表、图表和指标。</p>
      </div>
      <button class="secondary-button" type="button" @click="loadAll">刷新</button>
    </header>

    <section class="panel">
      <h2>导入实验目录</h2>
      <form class="form-grid" @submit.prevent="submit">
        <label>
          <span>选择实验目录</span>
          <input
            id="experiment-upload-input"
            type="file"
            multiple
            webkitdirectory
            directory
            @change="onExperimentFilesChange"
          />
        </label>
        <label>
          <span>绑定数据版本</span>
          <select v-model="datasetId" required :disabled="!hasDatasets">
            <option v-for="dataset in datasets" :key="dataset.id" :value="dataset.id">
              {{ dataset.id }} / {{ dataset.name }}
            </option>
          </select>
        </label>
        <label>
          <span>实验名称</span>
          <input v-model="name" placeholder="留空则读取 config.yaml" />
        </label>
        <label class="wide">
          <span>备注</span>
          <input v-model="note" placeholder="记录建模口径、队友结论或待核对点" />
        </label>
        <button class="primary-button" type="submit" :disabled="submitting || !hasDatasets || !hasExperimentFiles">
          {{ submitting ? "正在导入..." : "上传并导入实验" }}
        </button>
      </form>
      <p class="hint-text">
        请选择包含 config.yaml、metrics.json、结果表和 figures 目录的实验文件夹，不需要手动填写本机路径。
      </p>
      <p v-if="hasExperimentFiles" class="hint-text">已选择 {{ selectedExperimentFiles.length }} 个文件。</p>
      <p v-if="!hasDatasets" class="status warning">请先登记一个数据版本，再导入实验。</p>
      <p v-if="statusMessage" class="status success">{{ statusMessage }}</p>
      <p v-if="errorMessage" class="status error">{{ errorMessage }}</p>
      <ul v-if="warnings.length" class="warning-list">
        <li v-for="warning in warnings" :key="warning">{{ warning }}</li>
      </ul>
    </section>

    <section class="panel">
      <h2>实验列表</h2>
      <ExperimentTable :experiments="experiments" :loading="loading" />
    </section>
  </div>
</template>
