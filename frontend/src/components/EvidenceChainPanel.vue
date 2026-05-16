<script setup lang="ts">
import { downloadReport, type ReportExportResult } from "../api/report";

defineProps<{
  result: ReportExportResult | null;
}>();
</script>

<template>
  <section class="panel evidence-panel">
    <h2>导出结果</h2>
    <div v-if="!result" class="empty-state">尚未导出证据链摘要。</div>
    <dl v-else class="evidence-grid">
      <div>
        <dt>状态</dt>
        <dd>{{ result.message }}</dd>
      </div>
      <div>
        <dt>摘要</dt>
        <dd>{{ result.content_summary }}</dd>
      </div>
      <div>
        <dt>文件路径</dt>
        <dd class="path-cell">{{ result.export_path }}</dd>
      </div>
      <div v-if="result.id !== null">
        <dt>下载</dt>
        <dd>
          <button class="download-link" type="button" @click="downloadReport(result.id)">下载 Markdown</button>
        </dd>
      </div>
    </dl>
  </section>
</template>
