<script setup lang="ts">
import { downloadExperimentFile, type Experiment } from "../api/experiments";

defineProps<{
  experiments: Experiment[];
  loading?: boolean;
}>();

function metricSummary(metrics: Experiment["metrics"]) {
  const entries = Object.entries(metrics ?? {});
  if (!entries.length) return "-";
  return entries.map(([name, value]) => `${name}=${value}`).join("; ");
}
</script>

<template>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>实验</th>
          <th>数据版本</th>
          <th>指标</th>
          <th>结果表</th>
          <th>导入时间</th>
          <th>备注</th>
          <th>下载</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="loading">
          <td colspan="7">正在加载实验...</td>
        </tr>
        <tr v-else-if="experiments.length === 0">
          <td colspan="7">还没有导入实验目录。</td>
        </tr>
        <tr v-for="experiment in experiments" v-else :key="experiment.id">
          <td>
            <strong>{{ experiment.id }}</strong>
            <span>{{ experiment.name }}</span>
          </td>
          <td><code>{{ experiment.dataset_id }}</code></td>
          <td>{{ metricSummary(experiment.metrics) }}</td>
          <td class="path-cell">{{ experiment.result_table_path || "-" }}</td>
          <td>{{ experiment.imported_at }}</td>
          <td>{{ experiment.note || "-" }}</td>
          <td>
            <div class="download-actions">
              <button class="download-link" type="button" @click="downloadExperimentFile(experiment.id, 'config')">
                配置
              </button>
              <button
                v-if="experiment.result_table_path"
                class="download-link"
                type="button"
                @click="downloadExperimentFile(experiment.id, 'result_table')"
              >
                结果表
              </button>
              <button
                v-if="experiment.summary_path"
                class="download-link"
                type="button"
                @click="downloadExperimentFile(experiment.id, 'summary')"
              >
                说明
              </button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
