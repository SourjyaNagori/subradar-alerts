let allSubscriptions = [];

function showToast(message, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.className = isError
    ? "rounded-xl px-4 py-3 text-sm font-medium border shadow-sm bg-rose-50 border-rose-200 text-rose-800"
    : "rounded-xl px-4 py-3 text-sm font-medium border shadow-sm bg-emerald-50 border-emerald-200 text-emerald-800";
  el.classList.remove("hidden");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 5000);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function daysBadge(daysLeft) {
  if (daysLeft < 0) {
    return `<span class="inline-flex px-2 py-0.5 rounded-full text-xs font-semibold bg-rose-100 text-rose-700">Overdue ${Math.abs(daysLeft)}d</span>`;
  }
  if (daysLeft <= 2) {
    return `<span class="inline-flex px-2 py-0.5 rounded-full text-xs font-semibold bg-rose-100 text-rose-700">${daysLeft}d left</span>`;
  }
  if (daysLeft <= 10) {
    return `<span class="inline-flex px-2 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800">${daysLeft}d left</span>`;
  }
  return `<span class="inline-flex px-2 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-600">${daysLeft}d left</span>`;
}

function renderSubscriptionsTable() {
  const filter = document.getElementById("categoryFilter").value;
  const tbody = document.getElementById("subsTableBody");
  const filtered = filter === "ALL"
    ? allSubscriptions
    : allSubscriptions.filter((s) => s.category.toLowerCase() === filter.toLowerCase());

  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="px-5 py-8 text-center text-slate-400">No subscriptions in this category yet.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered.map((s) => `
    <tr class="hover:bg-slate-50/70 transition">
      <td class="px-5 py-3.5">
        <div class="font-semibold text-slate-900">${escapeHtml(s.name)}</div>
        <div class="text-xs text-slate-500">${escapeHtml(s.category)}${s.notes ? " · " + escapeHtml(s.notes) : ""}</div>
      </td>
      <td class="px-5 py-3.5">
        <div class="font-semibold text-slate-900">₹${Number(s.amount).toFixed(2)}</div>
        <div class="text-xs text-slate-400 capitalize">${escapeHtml(s.billing_cycle)} (₹${Number(s.monthly_normalized).toFixed(2)}/mo)</div>
      </td>
      <td class="px-5 py-3.5">
        <div class="text-slate-800 font-medium">${escapeHtml(s.next_renewal_date)}</div>
        <div class="mt-0.5">${daysBadge(s.days_until_renewal)}</div>
      </td>
      <td class="px-5 py-3.5 text-slate-600 text-xs">${escapeHtml(s.payment_method || "Unspecified")}</td>
      <td class="px-5 py-3.5 text-right space-x-2 whitespace-nowrap">
        <button onclick="renewSub(${s.id})" class="text-xs font-semibold px-2.5 py-1 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100">
          Mark Renewed
        </button>
        <button onclick="deleteSub(${s.id})" class="text-xs font-semibold px-2.5 py-1 rounded-md bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100">
          Delete
        </button>
      </td>
    </tr>
  `).join("");
}

async function loadSubscriptions() {
  const resp = await fetch("/api/subscriptions");
  const data = await resp.json();
  allSubscriptions = data.items || [];

  document.getElementById("kpiMonthly").textContent = `₹${Number(data.summary.monthly_burn).toFixed(2)}`;
  document.getElementById("kpiYearly").textContent = `₹${Number(data.summary.yearly_projection).toFixed(2)}`;
  document.getElementById("kpiActive").textContent = data.summary.active_count;
  document.getElementById("kpiDueSoon").textContent = data.summary.due_within_10_days;

  renderSubscriptionsTable();
}

async function loadSettings() {
  const resp = await fetch("/api/settings");
  const s = await resp.json();
  document.getElementById("emailEnabled").checked = Boolean(s.email_enabled);
  document.getElementById("alertEmail").value = s.alert_email || "";
  document.getElementById("telegramEnabled").checked = Boolean(s.telegram_enabled);
  document.getElementById("telegramChatId").value = s.telegram_chat_id || "";
  document.getElementById("leadDays").value = s.lead_days;
  document.getElementById("finalNudgeDays").value = s.final_nudge_days;
}

async function loadAlertLogs() {
  const resp = await fetch("/api/alert-logs");
  const data = await resp.json();
  const tbody = document.getElementById("logsTableBody");
  const logs = data.logs || [];

  if (!logs.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="px-5 py-6 text-center text-slate-400">No alerts dispatched yet. Click "Run Reminder Check" above to test.</td></tr>`;
    return;
  }

  tbody.innerHTML = logs.map((l) => `
    <tr>
      <td class="px-5 py-3 font-medium text-slate-800">${escapeHtml(l.subscription_name)}</td>
      <td class="px-5 py-3 uppercase text-slate-600">${escapeHtml(l.channel)}</td>
      <td class="px-5 py-3 text-slate-600">${escapeHtml(l.lead_days_matched)}d before (${escapeHtml(String(l.renewal_date_target).slice(0, 10))})</td>
      <td class="px-5 py-3">
        <span class="px-2 py-0.5 rounded-full font-semibold ${l.status === "sent" ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700"}">
          ${escapeHtml(l.status)}
        </span>
      </td>
      <td class="px-5 py-3 text-slate-500">${escapeHtml(l.error_message || "Delivered")}</td>
    </tr>
  `).join("");
}

window.renewSub = async function (id) {
  const resp = await fetch(`/api/subscriptions/${id}/renew`, { method: "POST" });
  if (!resp.ok) return showToast("Could not advance renewal date.", true);
  const data = await resp.json();
  showToast(`Renewed! Next renewal moved to ${data.next_renewal_date}.`);
  await loadSubscriptions();
};

window.deleteSub = async function (id) {
  const resp = await fetch(`/api/subscriptions/${id}`, { method: "DELETE" });
  if (!resp.ok) return showToast("Could not delete subscription.", true);
  showToast("Subscription removed.");
  await loadSubscriptions();
};

// Tabs
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const target = btn.dataset.tab;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      const active = b.dataset.tab === target;
      b.className = active
        ? "tab-btn px-4 py-2.5 text-sm font-semibold border-b-2 border-indigo-600 text-indigo-600"
        : "tab-btn px-4 py-2.5 text-sm font-semibold border-b-2 border-transparent text-slate-500 hover:text-slate-800";
    });
    document.getElementById("tab-subscriptions").classList.toggle("hidden", target !== "subscriptions");
    document.getElementById("tab-settings").classList.toggle("hidden", target !== "settings");
    if (target === "settings") loadAlertLogs();
  });
});

// Add Modal
const addModal = document.getElementById("addModal");
document.getElementById("btnOpenAdd").addEventListener("click", () => addModal.classList.remove("hidden"));
document.getElementById("btnCloseAdd").addEventListener("click", () => addModal.classList.add("hidden"));
document.getElementById("btnCancelAdd").addEventListener("click", () => addModal.classList.add("hidden"));

document.getElementById("addSubForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = {
    name: fd.get("name"),
    category: fd.get("category"),
    billing_cycle: fd.get("billing_cycle"),
    amount: parseFloat(fd.get("amount")),
    next_renewal_date: fd.get("next_renewal_date"),
    payment_method: fd.get("payment_method"),
    notes: fd.get("notes") || "",
  };
  const resp = await fetch("/api/subscriptions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) return showToast("Failed to save subscription. Check your inputs.", true);
  e.target.reset();
  addModal.classList.add("hidden");
  showToast(`Added ${payload.name} to your radar.`);
  await loadSubscriptions();
});

// Save Alert Settings
document.getElementById("settingsForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    email_enabled: document.getElementById("emailEnabled").checked,
    alert_email: document.getElementById("alertEmail").value.trim(),
    telegram_enabled: document.getElementById("telegramEnabled").checked,
    telegram_chat_id: document.getElementById("telegramChatId").value.trim(),
    lead_days: parseInt(document.getElementById("leadDays").value, 10) || 10,
    final_nudge_days: parseInt(document.getElementById("finalNudgeDays").value, 10) || 0,
  };
  const resp = await fetch("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) return showToast("Failed to save alert settings.", true);
  showToast("Alert settings saved.");
});

async function sendTest(channel, inputId) {
  const destination = document.getElementById(inputId).value.trim();
  const resp = await fetch("/api/settings/test-alert", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ channel, destination }),
  });
  const data = await resp.json();
  if (!resp.ok) return showToast(data.detail || "Test alert failed.", true);
  showToast(`[${data.mode.toUpperCase()}] ${data.detail}`);
}

document.getElementById("btnTestEmail").addEventListener("click", () => sendTest("email", "alertEmail"));
document.getElementById("btnTestTelegram").addEventListener("click", () => sendTest("telegram", "telegramChatId"));
document.getElementById("btnRefreshLogs").addEventListener("click", loadAlertLogs);
document.getElementById("categoryFilter").addEventListener("change", renderSubscriptionsTable);

document.getElementById("btnRunCheck").addEventListener("click", async () => {
  const resp = await fetch("/api/reminders/dispatch-now", { method: "POST" });
  const data = await resp.json();
  if (!resp.ok) return showToast("Reminder check failed.", true);
  showToast(`Checked ${data.checked} due alert(s): ${data.sent} sent, ${data.failed} failed.`);
  await loadAlertLogs();
});

// Initial load
loadSubscriptions();
loadSettings();
loadAlertLogs();