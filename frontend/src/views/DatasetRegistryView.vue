<script setup lang="ts">
import { onMounted, ref } from "vue";
import { fetchDatasets, registerDataset, type Dataset, uploadDataset } from "../api/datasets";
import DataVersionTable from "../components/DataVersionTable.vue";

const datasets = ref<Dataset[]>([]);
const filePath = ref("");
const selectedFile = ref<File | null>(null);
const name = ref("");
const note = ref("");
const loading = ref(false);
const submitting = ref(false);
const statusMessage = ref("");
const errorMessage = ref("");

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement;
  selectedFile.value = input.files?.[0] ?? null;
}

async function loadDatasets() {
  loading.value = true;
  errorMessage.value = "";
  try {
    datasets.value = await fetchDatasets();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "数据版本列表加载失败。";
  } finally {
    loading.value = false;
  }
}

async function submitPathRegister() {
  submitting.value = true;
  statusMessage.value = "正在处理数据文件并计算 hash...";
  errorMessage.value = "";
  try {
    const result = await registerDataset({
      file_path: filePath.value,
      name: name.value || undefined,
      note: note.value || undefined
    });
    statusMessage.value = result.message;
    filePath.value = "";
    name.value = "";
    note.value = "";
    await loadDatasets();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "数据登记失败。";
    statusMessage.value = "";
  } finally {
    submitting.value = false;
  }
}

async function submitUpload() {
  if (!selectedFile.value) {
    errorMessage.value = "请先选择要上传的 CSV 或 Excel 文件。";
    statusMessage.value = "";
    return;
  }

  submitting.value = true;
  statusMessage.value = "正在上传数据文件并计算 hash...";
  errorMessage.value = "";
  try {
    const result = await uploadDataset(selectedFile.value, {
      name: name.value || undefined,
      note: note.value || undefined
    });
    statusMessage.value = result.message;
    selectedFile.value = null;
    name.value = "";
    note.value = "";
    const fileInput = document.getElementById("dataset-upload-input") as HTMLInputElement | null;
    if (fileInput) fileInput.value = "";
    await loadDatasets();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "数据上传失败。";
    statusMessage.value = "";
  } finally {
    submitting.value = false;
  }
}

onMounted(loadDatasets);
</script>

<template>
  <div class="view-stack">
    <header class="page-header">
      <div>
        <h1>数据版本登记</h1>
        <p>登记 CSV / Excel 文件，写入文件 hash、行列信息和字段列表。</p>
      </div>
      <button class="secondary-button" type="button" @click="loadDatasets">刷新列表</button>
    </header>

    <section class="panel">
      <h2>网页上传数据文件</h2>
      <form class="form-grid" @submit.prevent="submitUpload">
        <label>
          <span>选择文件</span>
          <input id="dataset-upload-input" type="file" accept=".csv,.xlsx,.xls" @change="onFileChange" />
        </label>
        <label>
          <span>数据名称</span>
          <input v-model="name" placeholder="例如：清洗后训练集 v1" />
        </label>
        <label class="wide">
          <span>备注</span>
          <input v-model="note" placeholder="记录清洗口径、来源或队友说明" />
        </label>
        <button class="primary-button" type="submit" :disabled="submitting || !selectedFile">
          {{ submitting ? "正在上传..." : "上传并登记数据版本" }}
        </button>
      </form>
      <p class="hint-text">适合队友直接从自己电脑上传文件，不需要先把文件手动放到后端机器上。</p>
      <p v-if="statusMessage" class="status success">{{ statusMessage }}</p>
      <p v-if="errorMessage" class="status error">{{ errorMessage }}</p>
    </section>

    <section class="panel">
      <h2>按路径登记数据文件</h2>
      <form class="form-grid" @submit.prevent="submitPathRegister">
        <label>
          <span>文件路径</span>
          <input v-model="filePath" required placeholder="C:\\path\\train.csv" />
        </label>
        <label>
          <span>数据名称</span>
          <input v-model="name" placeholder="例如：清洗后训练集 v1" />
        </label>
        <label class="wide">
          <span>备注</span>
          <input v-model="note" placeholder="记录清洗口径、来源或队友说明" />
        </label>
        <button class="primary-button" type="submit" :disabled="submitting">
          {{ submitting ? "正在登记..." : "按路径登记数据版本" }}
        </button>
      </form>
      <p class="hint-text">适合后端和数据文件都在同一台机器上的场景，比如本机开发或共享目录登记。</p>
    </section>

    <section class="panel">
      <h2>数据版本列表</h2>
      <DataVersionTable :datasets="datasets" :loading="loading" />
    </section>
  </div>
</template>
