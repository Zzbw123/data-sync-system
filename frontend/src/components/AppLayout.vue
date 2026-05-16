<script setup lang="ts">
import { computed } from "vue";
import type { AuthUser } from "../api/auth";

type ViewKey = "datasets" | "experiments" | "compare" | "charts" | "report" | "members" | "cleanup";

const props = defineProps<{
  activeView: ViewKey;
  authRequired: boolean;
  chartsEnabled: boolean;
  currentUser: AuthUser | null;
  authMessage: string;
}>();

const emit = defineEmits<{
  change: [view: ViewKey];
  logout: [];
}>();

const canManageMembers = computed(() => {
  if (!props.currentUser) return !props.authRequired;
  return props.currentUser.is_admin || props.currentUser.project_roles.default === "owner";
});

const navItems = computed<Array<{ key: ViewKey; label: string; hint: string }>>(() => {
  const items: Array<{ key: ViewKey; label: string; hint: string }> = [
    { key: "datasets", label: "数据版本", hint: "登记与查看" },
    { key: "experiments", label: "实验导入", hint: "绑定数据版本" },
    { key: "compare", label: "结果对比", hint: "多实验指标对照" }
  ];
  if (props.chartsEnabled) {
    items.push({ key: "charts", label: "图表生成", hint: "PNG 证据图" });
  }
  items.push({ key: "report", label: "证据链导出", hint: "论文素材整理" });
  if (canManageMembers.value) {
    items.push({ key: "members", label: "成员管理", hint: "创建队友账号" });
  }
  items.push({ key: "cleanup", label: "清理管理", hint: "范围或定点清理" });
  return items;
});
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <strong>数据一致性</strong>
        <span>实验证据链系统</span>
      </div>
      <nav class="nav-list" aria-label="工作区导航">
        <button
          v-for="item in navItems"
          :key="item.key"
          class="nav-button"
          :class="{ active: activeView === item.key }"
          type="button"
          @click="emit('change', item.key)"
        >
          <span>{{ item.label }}</span>
          <small>{{ item.hint }}</small>
        </button>
      </nav>
      <div class="boundary-note">
        <strong>第一版边界</strong>
        <span>聚焦 SQLite、文件 hash、实验结果绑定与证据链导出，不扩展成训练平台。</span>
      </div>
      <div class="auth-panel">
        <strong>{{ authRequired ? "登录模式" : "开发免登录" }}</strong>
        <span v-if="currentUser">
          {{ currentUser.username }}
          <small>{{ currentUser.is_admin ? "系统管理员" : `项目角色：${currentUser.project_roles.default || "无"}` }}</small>
        </span>
        <span v-else>未登录，旧接口仍按开发配置可用。</span>
        <button class="secondary-button" type="button" @click="emit('logout')">
          {{ currentUser ? "退出登录" : "清除凭证" }}
        </button>
        <p v-if="authMessage" class="hint-text">{{ authMessage }}</p>
      </div>
    </aside>
    <main class="workspace">
      <slot />
    </main>
  </div>
</template>
