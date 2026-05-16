<script setup lang="ts">
import { downloadDataset, type Dataset } from "../api/datasets";

defineProps<{
  datasets: Dataset[];
  loading?: boolean;
}>();

function shortHash(value: string) {
  return value ? `${value.slice(0, 12)}...` : "-";
}
</script>

<template>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>数据版本</th>
          <th>文件</th>
          <th>类型</th>
          <th>规模</th>
          <th>Hash</th>
          <th>登记时间</th>
          <th>备注</th>
          <th>下载</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="loading">
          <td colspan="8">正在加载数据版本...</td>
        </tr>
        <tr v-else-if="datasets.length === 0">
          <td colspan="8">还没有登记数据文件。</td>
        </tr>
        <tr v-for="dataset in datasets" v-else :key="dataset.id">
          <td>
            <strong>{{ dataset.id }}</strong>
            <span>{{ dataset.name }}</span>
          </td>
          <td class="path-cell">{{ dataset.file_path }}</td>
          <td>{{ dataset.file_type }}</td>
          <td>{{ dataset.rows_count }} x {{ dataset.columns_count }}</td>
          <td>
            <code :title="dataset.file_hash">{{ shortHash(dataset.file_hash) }}</code>
          </td>
          <td>{{ dataset.registered_at }}</td>
          <td>{{ dataset.note || "-" }}</td>
          <td>
            <button class="download-link" type="button" @click="downloadDataset(dataset.id)">下载</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
