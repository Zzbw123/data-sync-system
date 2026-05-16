<script setup lang="ts">
import { ref } from "vue";
import { login, type AuthUser } from "../api/auth";

const emit = defineEmits<{
  loggedIn: [user: AuthUser];
}>();

const username = ref("");
const password = ref("");
const submitting = ref(false);
const errorMessage = ref("");

async function submit() {
  submitting.value = true;
  errorMessage.value = "";
  try {
    const result = await login(username.value, password.value);
    emit("loggedIn", result.user);
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "登录失败，请检查用户名和密码。";
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <main class="login-page">
    <section class="login-card">
      <div>
        <p class="eyebrow">MCM Evidence Chain</p>
        <h1>登录数据一致性系统</h1>
        <p class="hint-text">使用管理员初始化账号登录。旧功能仍可通过 AUTH_REQUIRED=false 回滚为免登录开发模式。</p>
      </div>

      <form class="login-form" @submit.prevent="submit">
        <label>
          <span>用户名或邮箱</span>
          <input v-model="username" autocomplete="username" required />
        </label>
        <label>
          <span>密码</span>
          <input v-model="password" autocomplete="current-password" required type="password" />
        </label>
        <button class="primary-button" type="submit" :disabled="submitting">
          {{ submitting ? "正在登录..." : "登录" }}
        </button>
      </form>

      <p v-if="errorMessage" class="status error">{{ errorMessage }}</p>
    </section>
  </main>
</template>
