<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { fetchCurrentUser, logout, type AuthUser } from "./api/auth";
import { AUTH_REQUIRED, CHARTS_ENABLED, getAccessToken } from "./api/client";
import AppLayout from "./components/AppLayout.vue";
import ChartsView from "./views/ChartsView.vue";
import CompareView from "./views/CompareView.vue";
import CleanupManagerView from "./views/CleanupManagerView.vue";
import DatasetRegistryView from "./views/DatasetRegistryView.vue";
import ExperimentRegistryView from "./views/ExperimentRegistryView.vue";
import LoginView from "./views/LoginView.vue";
import MemberManagerView from "./views/MemberManagerView.vue";
import ReportExportView from "./views/ReportExportView.vue";

type ViewKey = "datasets" | "experiments" | "compare" | "charts" | "report" | "members" | "cleanup";

const activeView = ref<ViewKey>("datasets");
const currentUser = ref<AuthUser | null>(null);
const restoringSession = ref(false);
const authMessage = ref("");
const shouldShowLogin = computed(() => AUTH_REQUIRED && !currentUser.value);

async function restoreSession() {
  const token = getAccessToken();
  if (!token) return;

  restoringSession.value = true;
  try {
    currentUser.value = await fetchCurrentUser();
  } catch {
    currentUser.value = null;
  } finally {
    restoringSession.value = false;
  }
}

function handleLoggedIn(user: AuthUser) {
  currentUser.value = user;
  authMessage.value = "";
}

async function handleLogout() {
  await logout();
  currentUser.value = null;
  authMessage.value = AUTH_REQUIRED ? "已退出登录。" : "已清除本地登录凭证，当前仍处于免登录开发模式。";
}

function handleUnauthorized() {
  currentUser.value = null;
  authMessage.value = "登录已失效，请重新登录。";
}

onMounted(() => {
  window.addEventListener("auth:unauthorized", handleUnauthorized);
  void restoreSession();
});

onUnmounted(() => {
  window.removeEventListener("auth:unauthorized", handleUnauthorized);
});
</script>

<template>
  <div v-if="restoringSession" class="boot-screen">正在恢复登录状态...</div>
  <LoginView v-else-if="shouldShowLogin" @logged-in="handleLoggedIn" />
  <AppLayout
    v-else
    :active-view="activeView"
    :auth-required="AUTH_REQUIRED"
    :charts-enabled="CHARTS_ENABLED"
    :current-user="currentUser"
    :auth-message="authMessage"
    @change="activeView = $event"
    @logout="handleLogout"
  >
    <DatasetRegistryView v-if="activeView === 'datasets'" />
    <ExperimentRegistryView v-else-if="activeView === 'experiments'" />
    <CompareView v-else-if="activeView === 'compare'" />
    <ChartsView v-else-if="activeView === 'charts' && CHARTS_ENABLED" />
    <ReportExportView v-else-if="activeView === 'report'" />
    <MemberManagerView v-else-if="activeView === 'members'" />
    <CleanupManagerView v-else />
  </AppLayout>
</template>
