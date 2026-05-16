<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
  fetchManagedDatasets,
  fetchManagedRuns,
  previewCleanup,
  submitCleanup,
  type CleanupPreview,
  type CleanupScope,
  type ManagedDataset,
  type ManagedRun
} from "../api/admin";

const managedRuns = ref<ManagedRun[]>([]);
const managedDatasets = ref<ManagedDataset[]>([]);
const loading = ref(false);
const previewingAction = ref<"all" | "scopes" | "runs" | "datasets" | null>(null);
const runningAction = ref<"all" | "scopes" | "runs" | "datasets" | null>(null);
const statusMessage = ref("");
const errorMessage = ref("");

const previewTitle = ref("");
const previewData = ref<CleanupPreview | null>(null);

const selectedScopes = ref<CleanupScope[]>(["databases", "uploads", "runs"]);
const selectedRunIds = ref<string[]>([]);
const selectedDataIds = ref<string[]>([]);

const allConfirmText = ref("");
const scopeConfirmText = ref("");
const runsConfirmText = ref("");
const datasetsConfirmText = ref("");

const scopeOptions: Array<{ key: CleanupScope; label: string; hint: string }> = [
  { key: "databases", label: "数据库记录", hint: "删除两个 SQLite 库文件并保留空目录" },
  { key: "uploads", label: "上传文件", hint: "删除 storage/uploads 下的托管上传文件" },
  { key: "runs", label: "导入实验目录", hint: "删除 experiments/RUN_* 导入目录" }
];

const allConfirmPhrase = "全部清理";
const scopeConfirmPhrase = "范围清理";
const runsConfirmPhrase = "清理实验";
const datasetsConfirmPhrase = "清理数据集";

const canSubmitAll = computed(() => allConfirmText.value.trim() === allConfirmPhrase);
const canSubmitScopes = computed(
  () => selectedScopes.value.length > 0 && scopeConfirmText.value.trim() === scopeConfirmPhrase
);
const canSubmitRuns = computed(
  () => selectedRunIds.value.length > 0 && runsConfirmText.value.trim() === runsConfirmPhrase
);
const canSubmitDatasets = computed(
  () => selectedDataIds.value.length > 0 && datasetsConfirmText.value.trim() === datasetsConfirmPhrase
);

function resetPreview() {
  previewTitle.value = "";
  previewData.value = null;
}

function toggleScope(scope: CleanupScope) {
  if (selectedScopes.value.includes(scope)) {
    selectedScopes.value = selectedScopes.value.filter((item) => item !== scope);
  } else {
    selectedScopes.value = [...selectedScopes.value, scope];
  }
  resetPreview();
}

function toggleRun(runId: string) {
  if (selectedRunIds.value.includes(runId)) {
    selectedRunIds.value = selectedRunIds.value.filter((item) => item !== runId);
  } else {
    selectedRunIds.value = [...selectedRunIds.value, runId];
  }
  resetPreview();
}

function toggleDataset(dataId: string) {
  if (selectedDataIds.value.includes(dataId)) {
    selectedDataIds.value = selectedDataIds.value.filter((item) => item !== dataId);
  } else {
    selectedDataIds.value = [...selectedDataIds.value, dataId];
  }
  resetPreview();
}

async function loadCleanupTargets() {
  loading.value = true;
  errorMessage.value = "";
  try {
    const [runs, datasets] = await Promise.all([fetchManagedRuns(), fetchManagedDatasets()]);
    managedRuns.value = runs;
    managedDatasets.value = datasets;
    selectedRunIds.value = selectedRunIds.value.filter((id) => runs.some((item) => item.run_id === id));
    selectedDataIds.value = selectedDataIds.value.filter((id) =>
      datasets.some((item) => item.data_id === id)
    );
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "清理列表加载失败。";
  } finally {
    loading.value = false;
  }
}

async function loadPreview(
  action: "all" | "scopes" | "runs" | "datasets",
  title: string,
  payload: { scopes?: CleanupScope[]; run_ids?: string[]; data_ids?: string[] }
) {
  previewingAction.value = action;
  errorMessage.value = "";
  try {
    previewData.value = await previewCleanup(payload);
    previewTitle.value = title;
  } catch (error) {
    previewData.value = null;
    previewTitle.value = "";
    errorMessage.value = error instanceof Error ? error.message : "预览清单加载失败。";
  } finally {
    previewingAction.value = null;
  }
}

async function runCleanup(
  action: "all" | "scopes" | "runs" | "datasets",
  payload: { scopes?: CleanupScope[]; run_ids?: string[]; data_ids?: string[] }
) {
  runningAction.value = action;
  statusMessage.value = "";
  errorMessage.value = "";
  try {
    const result = await submitCleanup(payload);
    statusMessage.value = result.message;
    allConfirmText.value = "";
    scopeConfirmText.value = "";
    runsConfirmText.value = "";
    datasetsConfirmText.value = "";
    selectedRunIds.value = [];
    selectedDataIds.value = [];
    resetPreview();
    await loadCleanupTargets();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "清理执行失败。";
  } finally {
    runningAction.value = null;
  }
}

onMounted(loadCleanupTargets);
</script>

<template>
  <div class="view-stack">
    <header class="page-header">
      <div>
        <h1>清理管理</h1>
        <p>先生成预览清单，再决定是否执行删除，避免误删数据库记录、上传文件或导入实验目录。</p>
      </div>
      <button class="secondary-button" type="button" @click="loadCleanupTargets">刷新列表</button>
    </header>

    <p class="status warning">
      清理是破坏性操作。系统会先展示预览清单；如果数据集仍被实验引用，预览里也会直接提示阻塞原因。
    </p>
    <p v-if="statusMessage" class="status success cleanup-message">{{ statusMessage }}</p>
    <p v-if="errorMessage" class="status error cleanup-message">{{ errorMessage }}</p>

    <section v-if="previewData" class="panel preview-panel">
      <div class="preview-header">
        <div>
          <h2>{{ previewTitle }}</h2>
          <p class="hint-text">{{ previewData.message }}</p>
        </div>
        <button class="secondary-button" type="button" @click="resetPreview">关闭预览</button>
      </div>
      <ul v-if="previewData.blocking_messages.length" class="warning-list">
        <li v-for="message in previewData.blocking_messages" :key="message">{{ message }}</li>
      </ul>
      <div v-if="previewData.items.length" class="selection-list preview-list">
        <div v-for="item in previewData.items" :key="`${item.kind}-${item.title}-${item.path ?? ''}`" class="preview-item">
          <strong>{{ item.title }}</strong>
          <span>{{ item.note }}</span>
          <span v-if="item.path" class="mono-line">{{ item.path }}</span>
        </div>
      </div>
      <div v-else class="empty-state">当前选择下没有可删除的托管内容。</div>
    </section>

    <section class="panel">
      <h2>全部清理</h2>
      <p class="hint-text">一次性删除数据库、上传文件和导入实验目录，适合彻底重置工作区。</p>
      <div class="action-row">
        <button
          class="secondary-button"
          type="button"
          :disabled="previewingAction !== null || runningAction !== null"
          @click="loadPreview('all', '全部清理预览', {})"
        >
          {{ previewingAction === "all" ? "正在生成预览..." : "预览全部清理" }}
        </button>
      </div>
      <div class="danger-form">
        <label class="danger-field">
          <span>请输入 {{ allConfirmPhrase }} 以确认</span>
          <input v-model="allConfirmText" :placeholder="allConfirmPhrase" />
        </label>
        <button
          class="danger-button"
          type="button"
          :disabled="runningAction !== null || !canSubmitAll"
          @click="runCleanup('all', {})"
        >
          {{ runningAction === "all" ? "正在清理..." : "执行全部清理" }}
        </button>
      </div>
    </section>

    <section class="panel">
      <h2>按范围清理</h2>
      <div class="selection-list">
        <label
          v-for="scope in scopeOptions"
          :key="scope.key"
          class="check-row cleanup-row"
        >
          <input
            type="checkbox"
            :checked="selectedScopes.includes(scope.key)"
            @change="toggleScope(scope.key)"
          />
          <div>
            <strong>{{ scope.label }}</strong>
            <span>{{ scope.hint }}</span>
          </div>
        </label>
      </div>
      <div class="action-row">
        <button
          class="secondary-button"
          type="button"
          :disabled="previewingAction !== null || runningAction !== null || selectedScopes.length === 0"
          @click="loadPreview('scopes', '按范围清理预览', { scopes: selectedScopes })"
        >
          {{ previewingAction === "scopes" ? "正在生成预览..." : "预览勾选范围" }}
        </button>
      </div>
      <div class="danger-form">
        <label class="danger-field">
          <span>请输入 {{ scopeConfirmPhrase }} 以确认</span>
          <input v-model="scopeConfirmText" :placeholder="scopeConfirmPhrase" />
        </label>
        <button
          class="danger-button"
          type="button"
          :disabled="runningAction !== null || !canSubmitScopes"
          @click="runCleanup('scopes', { scopes: selectedScopes })"
        >
          {{ runningAction === "scopes" ? "正在清理..." : "清理勾选范围" }}
        </button>
      </div>
    </section>

    <section class="panel">
      <h2>按实验清理</h2>
      <p class="hint-text">会同时删除实验目录、CLI 数据库记录、后端数据库记录和关联指标。</p>
      <div v-if="managedRuns.length" class="selection-list">
        <label
          v-for="run in managedRuns"
          :key="run.run_id"
          class="check-row cleanup-row"
        >
          <input
            type="checkbox"
            :checked="selectedRunIds.includes(run.run_id)"
            @change="toggleRun(run.run_id)"
          />
          <div>
            <strong>{{ run.run_id }} / {{ run.experiment_name }}</strong>
            <span>数据集：{{ run.dataset_id }} | 来源：{{ run.sources_text }}</span>
            <span v-if="run.run_dir" class="mono-line">{{ run.run_dir }}</span>
          </div>
        </label>
      </div>
      <div v-else class="empty-state">
        {{ loading ? "正在加载可清理实验..." : "当前没有可清理的导入实验。" }}
      </div>
      <div class="action-row">
        <button
          class="secondary-button"
          type="button"
          :disabled="previewingAction !== null || runningAction !== null || selectedRunIds.length === 0"
          @click="loadPreview('runs', '按实验清理预览', { run_ids: selectedRunIds })"
        >
          {{ previewingAction === "runs" ? "正在生成预览..." : "预览选中实验" }}
        </button>
      </div>
      <div class="danger-form">
        <label class="danger-field">
          <span>请输入 {{ runsConfirmPhrase }} 以确认</span>
          <input v-model="runsConfirmText" :placeholder="runsConfirmPhrase" />
        </label>
        <button
          class="danger-button"
          type="button"
          :disabled="runningAction !== null || !canSubmitRuns"
          @click="runCleanup('runs', { run_ids: selectedRunIds })"
        >
          {{ runningAction === "runs" ? "正在清理..." : "清理选中实验" }}
        </button>
      </div>
    </section>

    <section class="panel">
      <h2>按数据集清理</h2>
      <p class="hint-text">
        托管上传文件会随记录一起删除；外部文件只删除数据库登记记录，不会碰原始文件本体。
      </p>
      <div v-if="managedDatasets.length" class="selection-list">
        <label
          v-for="dataset in managedDatasets"
          :key="dataset.data_id"
          class="check-row cleanup-row"
        >
          <input
            type="checkbox"
            :checked="selectedDataIds.includes(dataset.data_id)"
            @change="toggleDataset(dataset.data_id)"
          />
          <div>
            <strong>{{ dataset.data_id }} / {{ dataset.dataset_name }}</strong>
            <span>
              {{
                dataset.managed_file
                  ? "托管上传文件会一并删除"
                  : "外部文件仅删除登记记录"
              }}
              | 来源：{{ dataset.sources_text }}
            </span>
            <span v-if="dataset.file_path" class="mono-line">{{ dataset.file_path }}</span>
          </div>
        </label>
      </div>
      <div v-else class="empty-state">
        {{ loading ? "正在加载可清理数据集..." : "当前没有可清理的数据集。" }}
      </div>
      <div class="action-row">
        <button
          class="secondary-button"
          type="button"
          :disabled="previewingAction !== null || runningAction !== null || selectedDataIds.length === 0"
          @click="loadPreview('datasets', '按数据集清理预览', { data_ids: selectedDataIds })"
        >
          {{ previewingAction === "datasets" ? "正在生成预览..." : "预览选中数据集" }}
        </button>
      </div>
      <div class="danger-form">
        <label class="danger-field">
          <span>请输入 {{ datasetsConfirmPhrase }} 以确认</span>
          <input v-model="datasetsConfirmText" :placeholder="datasetsConfirmPhrase" />
        </label>
        <button
          class="danger-button"
          type="button"
          :disabled="runningAction !== null || !canSubmitDatasets"
          @click="runCleanup('datasets', { data_ids: selectedDataIds })"
        >
          {{ runningAction === "datasets" ? "正在清理..." : "清理选中数据集" }}
        </button>
      </div>
    </section>
  </div>
</template>
