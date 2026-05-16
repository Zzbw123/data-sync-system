<script setup lang="ts">
import { onMounted, ref } from "vue";
import { fetchMembers, saveMember, type Member, type ProjectRole } from "../api/members";

const members = ref<Member[]>([]);
const username = ref("");
const email = ref("");
const password = ref("");
const role = ref<ProjectRole>("viewer");
const isAdmin = ref(false);
const loading = ref(false);
const submitting = ref(false);
const statusMessage = ref("");
const errorMessage = ref("");

async function loadMembers() {
  loading.value = true;
  errorMessage.value = "";
  try {
    members.value = await fetchMembers();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "成员列表加载失败。";
  } finally {
    loading.value = false;
  }
}

async function submit() {
  submitting.value = true;
  statusMessage.value = "";
  errorMessage.value = "";
  try {
    const result = await saveMember({
      username: username.value.trim(),
      email: email.value.trim(),
      password: password.value || undefined,
      role: role.value,
      is_admin: isAdmin.value
    });
    statusMessage.value = result.message;
    username.value = "";
    email.value = "";
    password.value = "";
    role.value = "viewer";
    isAdmin.value = false;
    await loadMembers();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "成员保存失败。";
  } finally {
    submitting.value = false;
  }
}

function roleLabel(value: string | null) {
  if (value === "owner") return "owner：管理项目成员和项目内容";
  if (value === "editor") return "editor：上传数据、导入实验、生成图表";
  if (value === "viewer") return "viewer：只读查看和下载";
  return "未加入默认项目";
}

onMounted(loadMembers);
</script>

<template>
  <div class="view-stack">
    <header class="page-header">
      <div>
        <h1>成员管理</h1>
        <p>由管理员或 owner 给队友创建账号，并分配默认项目角色。建议不要开放公共注册。</p>
      </div>
      <button class="secondary-button" type="button" @click="loadMembers">刷新成员</button>
    </header>

    <section class="panel">
      <h2>创建或更新队友账号</h2>
      <form class="form-grid" @submit.prevent="submit">
        <label>
          <span>用户名</span>
          <input v-model="username" required placeholder="例如：team_a" />
        </label>
        <label>
          <span>邮箱</span>
          <input v-model="email" required type="email" placeholder="例如：team_a@example.com" />
        </label>
        <label>
          <span>初始密码</span>
          <input
            v-model="password"
            type="password"
            minlength="8"
            placeholder="新用户至少 8 位；只改角色可留空"
          />
        </label>
        <label>
          <span>项目角色</span>
          <select v-model="role">
            <option value="viewer">viewer：只读</option>
            <option value="editor">editor：可上传和生成图表</option>
            <option value="owner">owner：项目管理者</option>
          </select>
        </label>
        <label class="check-row wide">
          <input v-model="isAdmin" type="checkbox" />
          <span>
            <strong>授予系统管理员 admin</strong>
            只有当前登录用户是系统管理员时才允许授予。
          </span>
        </label>
        <button class="primary-button" type="submit" :disabled="submitting">
          {{ submitting ? "正在保存..." : "保存成员账号" }}
        </button>
      </form>
      <p class="hint-text">
        给队友创建后，把用户名和初始密码发给他；队友打开 Tailscale 前端地址后直接登录。
      </p>
      <p v-if="statusMessage" class="status success">{{ statusMessage }}</p>
      <p v-if="errorMessage" class="status error">{{ errorMessage }}</p>
    </section>

    <section class="panel">
      <h2>当前成员</h2>
      <div v-if="loading" class="empty-state">正在加载成员...</div>
      <div v-else-if="members.length === 0" class="empty-state">还没有成员。</div>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>用户</th>
              <th>邮箱</th>
              <th>项目角色</th>
              <th>系统管理员</th>
              <th>创建时间</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="member in members" :key="member.id">
              <td>
                <strong>{{ member.username }}</strong>
                <span>{{ member.id }}</span>
              </td>
              <td>{{ member.email }}</td>
              <td>{{ roleLabel(member.role) }}</td>
              <td>{{ member.is_admin ? "是" : "否" }}</td>
              <td>{{ member.created_at }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
