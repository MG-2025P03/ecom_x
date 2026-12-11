const token = localStorage.getItem("common-goods-token");
const byId = (id) => document.getElementById(id);
const escapeHtml = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const money = (value) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
const orderStatusLabel = (status) => status === "SHOP_CANCELLED" ? "Shop Cancellation" : status;

async function api(path) {
  const response = await fetch(path, { headers: { Authorization: `Bearer ${token}` } });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    let detail = result.detail;
    if (Array.isArray(detail)) detail = detail.map((item) => item.msg).join(", ");
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return result;
}

async function fetchAll(path, pageSize) {
  const records = [];
  for (let skip = 0; ; skip += pageSize) {
    const page = await api(`${path}${path.includes("?") ? "&" : "?"}skip=${skip}&limit=${pageSize}`);
    records.push(...page);
    if (page.length < pageSize) return records;
  }
}

function localDateValue(date = new Date()) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function dateKey(value, period) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  return period === "year" ? key.slice(0, 4) : period === "month" ? key.slice(0, 7) : key;
}

function selectedDateKey() {
  const value = byId("period-date").value;
  const period = byId("period").value;
  return period === "year" ? value.slice(0, 4) : period === "month" ? value.slice(0, 7) : value;
}

function buildEntries(orders, users, products) {
  const entries = [];
  const usersById = new Map(users.map((user) => [user.id, user]));
  const productsById = new Map(products.map((product) => [product.id, product]));

  for (const order of orders) {
    const user = usersById.get(order.user_id);
    const history = order.history || [];
    const items = (order.items || []).map((item) => {
      const product = productsById.get(item.product_id);
      return {
        name: item.product_name,
        productId: item.product_id,
        quantity: item.quantity,
        disabled: product && !product.is_active,
      };
    });
    const unitCount = items.reduce((total, item) => total + item.quantity, 0);
    const placed = history.find((event) => event.status === "PLACED");
    const customer = user
      ? `${user.name} · ${user.email}${user.is_active ? "" : " (disabled)"}`
      : `User #${order.user_id}`;

    entries.push({
      kind: "order",
      timestamp: order.created_at || placed?.created_at || history[0]?.created_at,
      title: `Checkout · Order #${order.id}`,
      user: customer,
      items,
      value: `${money(order.total)} · CHECKED OUT`,
      note: `${items.length} line item${items.length === 1 ? "" : "s"} · ${unitCount} unit${unitCount === 1 ? "" : "s"} checked out`,
    });

    const updates = history.filter((event) => event.status !== "PLACED");
    if (!history.length && order.status !== "PLACED") {
      updates.push({
        status: order.status,
        note: "Current order status",
        created_at: order.updated_at || order.created_at,
      });
    }
    for (const event of updates) {
      entries.push({
        kind: "order",
        timestamp: event.created_at || order.created_at,
        title: `Order #${order.id} · ${orderStatusLabel(event.status)}`,
        user: customer,
        records: "—",
        value: `${money(order.total)} · ${orderStatusLabel(event.status)}`,
        note: event.note,
      });
    }
  }

  for (const user of users) {
    if (user.disabled_at) {
      entries.push({
        kind: "user",
        timestamp: user.disabled_at,
        title: "Customer account disabled",
        user: `${user.name} · ${user.email}${user.is_active ? " (enabled again)" : ""}`,
        records: `User #${user.id}`,
        value: user.role,
        note: "",
      });
    }
  }

  for (const product of products) {
    if (product.disabled_at) {
      entries.push({
        kind: "product",
        timestamp: product.disabled_at,
        title: "Product disabled",
        user: "—",
        records: `${product.name} · Product #${product.id}${product.is_active ? " (enabled again)" : ""}`,
        value: money(product.price),
        note: "",
      });
    }
  }
  return entries;
}

function render() {
  const period = byId("period").value;
  const key = selectedDateKey();
  const entries = activity.filter((entry) => dateKey(entry.timestamp, period) === key)
    .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
  const counts = {
    order: entries.filter((entry) => entry.kind === "order").length,
    user: entries.filter((entry) => entry.kind === "user").length,
    product: entries.filter((entry) => entry.kind === "product").length,
  };
  byId("order-count").textContent = counts.order;
  byId("user-count").textContent = counts.user;
  byId("product-count").textContent = counts.product;
  if (!entries.length) {
    byId("activity-body").innerHTML = '<tr><td class="table-empty" colspan="5">No orders or disabled records for this period.</td></tr>';
    return;
  }
  byId("activity-body").innerHTML = entries.map((entry) => {
    const records = Array.isArray(entry.items)
      ? entry.items.length ? `<ul class="activity-items">${entry.items.map((item) => `
          <li><span>${escapeHtml(item.name)} <small>#${item.productId}</small></span>
            <strong>× ${item.quantity}</strong>${item.disabled ? '<span class="pill inactive">Disabled</span>' : ""}</li>
        `).join("")}</ul>`
        : "No checkout items"
      : escapeHtml(entry.records || "—");
    return `
    <tr>
      <td>${escapeHtml(new Date(entry.timestamp).toLocaleString())}</td>
      <td><strong>${escapeHtml(entry.title)}</strong>${entry.note ? `<br><span class="panel-footnote">${escapeHtml(entry.note)}</span>` : ""}</td>
      <td>${escapeHtml(entry.user)}</td>
      <td>${records}</td>
      <td>${escapeHtml(entry.value)}</td>
    </tr>`;
  }).join("");
}

let activity = [];

async function loadActivity() {
  const message = byId("activity-message");
  message.textContent = "";
  byId("activity-body").innerHTML = '<tr><td class="table-loading" colspan="5">Loading activity…</td></tr>';
  if (!token) {
    message.innerHTML = 'Sign in with an admin account on the <a href="/admin">admin page</a> to view activity.';
    message.classList.add("error");
    byId("activity-body").innerHTML = '<tr><td class="table-empty" colspan="5">Admin sign-in is required to load activity.</td></tr>';
    return;
  }
  try {
    const currentUser = await api("/user/api/users/me");
    if (currentUser.role !== "ADMIN") throw new Error("Admin access is required to view activity.");
    const [orders, users, products] = await Promise.all([
      fetchAll("/order/orders?all=true", 200),
      fetchAll("/user/api/users?include_disabled=true", 500),
      fetchAll("/product/products?include_disabled=true", 200),
    ]);
    activity = buildEntries(orders, users, products);
    render();
  } catch (error) {
    message.textContent = error.message;
    message.classList.add("error");
    byId("activity-body").innerHTML = '<tr><td class="table-empty" colspan="5">Activity could not be loaded.</td></tr>';
  }
}

byId("period-date").value = localDateValue();
byId("period").addEventListener("change", () => {
  const input = byId("period-date");
  const period = byId("period").value;
  input.type = period === "day" ? "date" : period === "month" ? "month" : "number";
  input.step = period === "year" ? "1" : "any";
  input.min = period === "year" ? "2000" : "";
  input.max = period === "year" ? "2100" : "";
  input.value = period === "year" ? localDateValue().slice(0, 4)
    : period === "month" ? localDateValue().slice(0, 7) : localDateValue();
  byId("date-label").firstChild.textContent = `Selected ${period} `;
  render();
});
byId("period-date").addEventListener("input", render);
byId("refresh-activity").addEventListener("click", loadActivity);

loadActivity();
