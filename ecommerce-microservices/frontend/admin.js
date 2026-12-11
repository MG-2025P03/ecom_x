const state = {
  token: null,
  user: null,
  products: [],
  users: [],
  orders: [],
  reviews: [],
  reviewProductId: "",
  editor: null,
};

const byId = (id) => document.getElementById(id);
const escapeHtml = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const money = (value) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
const orderStatusLabel = (status) => ({
  PLACED: "Placed",
  CONFIRMED: "Confirmed",
  SHOP_CANCELLED: "Shop Cancellation",
  SHIPPED: "Shipped",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
}[status] || status);

async function api(path, options = {}) {
  const { token = state.token, ...fetchOptions } = options;
  const headers = new Headers(fetchOptions.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (fetchOptions.body && !(fetchOptions.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...fetchOptions, headers });
  if (response.status === 204) return null;
  const contentType = response.headers.get("content-type") || "";
  const result = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    let detail = typeof result === "object" ? result.detail : result;
    if (Array.isArray(detail)) detail = detail.map((item) => item.msg).join(", ");
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return result;
}

function announce(message, isError = false) {
  const notice = byId("admin-notice");
  notice.textContent = message;
  notice.classList.toggle("error", isError);
}

function showLogin(message = "") {
  byId("login-panel").hidden = false;
  byId("admin-console").hidden = true;
  byId("login-error").textContent = message;
}

function showConsole(user, token) {
  state.user = user;
  state.token = token;
  localStorage.setItem("common-goods-token", token);
  byId("admin-name").textContent = user.name;
  byId("login-panel").hidden = true;
  byId("admin-console").hidden = false;
  announce("");
  selectPanel("products");
  loadProducts();
}

function selectPanel(name) {
  document.querySelectorAll(".admin-tab").forEach((tab) => {
    const active = tab.dataset.panel === name;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-current", active ? "page" : "false");
  });
  document.querySelectorAll(".resource-panel").forEach((panel) => {
    panel.hidden = panel.id !== `panel-${name}`;
  });
  if (name === "products") loadProducts();
  if (name === "users") loadUsers();
  if (name === "orders") loadOrders();
  if (name === "reviews") loadReviewsPanel();
}

function showLoading(target) {
  byId(target).innerHTML = '<tr><td class="table-loading" colspan="8">Loading records…</td></tr>';
}

function showEmpty(target, message) {
  byId(target).innerHTML = `<tr><td class="table-empty" colspan="8">${escapeHtml(message)}</td></tr>`;
}

async function withPanelError(action) {
  announce("");
  try {
    await action();
  } catch (error) {
    announce(error.message, true);
  }
}

async function loadProducts() {
  showLoading("products-body");
  await withPanelError(async () => {
    state.products = await api("/product/products?limit=200&include_disabled=true");
    renderProducts();
  });
}

function renderProducts() {
  const query = byId("product-search").value.trim().toLowerCase();
  const products = state.products.filter((item) =>
    `${item.id} ${item.name} ${item.category}`.toLowerCase().includes(query));
  if (!products.length) return showEmpty("products-body", "No products match this search.");
  byId("products-body").innerHTML = products.map((item) => `
    <tr>
      <td>${item.id}</td><td><strong>${escapeHtml(item.name)}</strong></td>
      <td>${escapeHtml(item.category)}</td><td>${money(item.price)}</td>
      <td><span class="inventory-pill ${item.stock < 1 ? "out-of-stock" : ""}">${item.stock > 0 ? `${item.stock} in stock` : "Out of stock"}</span></td>
      <td><span class="pill ${item.is_active ? "" : "inactive"}">${item.is_active ? "Active" : "Disabled"}</span></td>
      <td><div class="table-actions">
        <button class="button button-outline" type="button" data-action="view-product" data-id="${item.id}">View</button>
        <button class="button button-outline" type="button" data-action="edit-product" data-id="${item.id}">Edit</button>
        <button class="button ${item.is_active ? "button-danger" : "button-outline"}" type="button" data-action="toggle-product-status" data-id="${item.id}" data-active="${item.is_active}">${item.is_active ? "Disable" : "Enable"}</button>
      </div></td>
    </tr>`).join("");
}

async function loadUsers() {
  showLoading("users-body");
  await withPanelError(async () => {
    state.users = await api("/user/api/users?skip=0&limit=500&include_disabled=true");
    renderUsers();
  });
}

function renderUsers() {
  const query = byId("user-search").value.trim().toLowerCase();
  const users = state.users.filter((user) =>
    `${user.id} ${user.name} ${user.email} ${user.role}`.toLowerCase().includes(query));
  if (!users.length) return showEmpty("users-body", "No users match this search.");
  byId("users-body").innerHTML = users.map((user) => `
    <tr>
      <td>${user.id}</td><td><strong>${escapeHtml(user.name)}</strong></td><td>${escapeHtml(user.email)}</td>
      <td><span class="pill ${user.role === "ADMIN" ? "admin" : ""}">${escapeHtml(user.role)}</span></td>
      <td><span class="pill ${user.is_active ? "" : "inactive"}">${user.is_active ? "Active" : "Disabled"}</span></td>
      <td><div class="table-actions">
        <button class="button button-outline" type="button" data-action="view-user" data-id="${user.id}">View</button>
        <button class="button button-outline" type="button" data-action="edit-user" data-id="${user.id}">Edit</button>
        <button class="button ${user.is_active ? "button-danger" : "button-outline"}" type="button" data-action="toggle-user-status" data-id="${user.id}" data-active="${user.is_active}">${user.is_active ? "Disable" : "Enable"}</button>
      </div></td>
    </tr>`).join("");
}

async function loadOrders() {
  showLoading("orders-body");
  await withPanelError(async () => {
    state.orders = await api("/order/orders?all=true&skip=0&limit=200");
    renderOrders();
  });
}

function renderOrders() {
  if (!state.orders.length) return showEmpty("orders-body", "No orders have been placed.");
  const transitions = {
    PLACED: ["CONFIRMED", "SHOP_CANCELLED"],
    CONFIRMED: ["SHIPPED", "SHOP_CANCELLED"],
    SHIPPED: ["DELIVERED"],
  };
  byId("orders-body").innerHTML = state.orders.map((order) => {
    const options = transitions[order.status] || [];
    const statusControl = options.length
      ? `<select class="order-status" aria-label="Next status for order ${order.id}" data-status-select="${order.id}">
          ${options.map((status) => `<option value="${status}">${orderStatusLabel(status)}</option>`).join("")}
        </select><button class="button button-outline" type="button" data-action="update-order" data-id="${order.id}">Update</button>`
      : "";
    const cancelButton = ["PLACED", "CONFIRMED"].includes(order.status)
      ? `<button class="button button-danger" type="button" data-action="cancel-order" data-id="${order.id}">Cancel</button>`
      : "";
    return `<tr>
      <td><strong>#${order.id}</strong></td><td>${order.user_id}</td>
      <td>${new Date(order.created_at).toLocaleDateString()}</td><td>${money(order.total)}</td>
      <td><span class="pill">${escapeHtml(orderStatusLabel(order.status))}</span></td>
      <td><div class="table-actions">
        <button class="button button-outline" type="button" data-action="view-order" data-id="${order.id}">Details</button>
        ${statusControl}${cancelButton}
      </div></td>
    </tr>`;
  }).join("");
}

async function loadReviewsPanel() {
  await withPanelError(async () => {
    if (!state.products.length) state.products = await api("/product/products?limit=200&include_disabled=true");
    const select = byId("review-product-select");
    const previous = state.reviewProductId || select.value;
    const activeProducts = state.products.filter((product) => product.is_active);
    select.innerHTML = activeProducts.map((product) =>
      `<option value="${product.id}">${escapeHtml(product.name)}</option>`).join("");
    if (!activeProducts.length) {
      byId("rating-summary").textContent = "No products available.";
      showEmpty("reviews-body", "Create a product before managing reviews.");
      return;
    }
    if (activeProducts.some((product) => String(product.id) === String(previous))) select.value = previous;
    state.reviewProductId = select.value;
    await fetchReviews();
  });
}

async function fetchReviews() {
  if (!state.reviewProductId) return;
  showLoading("reviews-body");
  const [reviews, summary] = await Promise.all([
    api(`/review/reviews/product/${state.reviewProductId}?skip=0&limit=200`),
    api(`/review/reviews/product/${state.reviewProductId}/summary`),
  ]);
  state.reviews = reviews;
  byId("rating-summary").textContent =
    `★ ${summary.average_rating} average · ${summary.review_count} review${summary.review_count === 1 ? "" : "s"}`;
  renderReviews();
}

function renderReviews() {
  if (!state.reviews.length) return showEmpty("reviews-body", "No reviews for this product yet.");
  byId("reviews-body").innerHTML = state.reviews.map((review) => `
    <tr>
      <td>${review.id}</td><td><span class="rating-stars">${"★".repeat(review.rating)}${"☆".repeat(5-review.rating)}</span></td>
      <td>${escapeHtml(review.user_email)}</td><td>${escapeHtml(review.comment || "—")}</td>
      <td><div class="table-actions">
        ${review.user_id === state.user.id ? `<button class="button button-outline" type="button" data-action="edit-own-review" data-id="${review.id}">Edit mine</button>` : ""}
        <button class="button button-danger" type="button" data-action="delete-review" data-id="${review.id}">Delete</button>
      </div></td>
    </tr>`).join("");
}

function openEditor(kind, item = null) {
  state.editor = { kind, id: item?.id ?? null };
  const editing = Boolean(item);
  byId("editor-eyebrow").textContent = kind === "product" ? "Catalogue" : "Accounts";
  byId("editor-title").innerHTML = editing
    ? `Edit ${kind === "product" ? "product" : "user"} <em>#${item.id}.</em>`
    : `Add ${kind === "product" ? "a product" : "a customer"}.`;
  byId("editor-submit").textContent = editing ? "Save changes" : "Create";
  byId("editor-error").textContent = "";
  if (kind === "product") {
    byId("editor-fields").innerHTML = `
      ${editing ? `<input type="hidden" name="id" value="${item.id}">` : ""}
      <label>Product name<input name="name" required maxlength="255" value="${escapeHtml(item?.name || "")}"></label>
      <label>Description<input name="description" maxlength="4000" value="${escapeHtml(item?.description || "")}"></label>
      <label>Category<input name="category" maxlength="100" value="${escapeHtml(item?.category || "general")}"></label>
      <label>Price<input name="price" type="number" step="0.01" min="0.01" required value="${item?.price ?? ""}"></label>
      <label>Inventory quantity<input name="stock" type="number" min="0" step="1" required value="${item?.stock ?? 0}"></label>
      <label>Image URL<input name="image_url" type="text" inputmode="url" maxlength="2048" placeholder="https://example.com/product.jpg" value="${escapeHtml(item?.image_url || "")}"></label>
      <label>Upload image<input name="image_file" type="file" accept="image/jpeg,image/png,image/webp"></label>
      <p class="panel-footnote">Use an HTTP(S) image URL or upload a JPEG, PNG, or WebP image up to 5 MB. Uploading a file replaces the URL.</p>`;
  } else if (editing) {
    byId("editor-fields").innerHTML = `
      <input type="hidden" name="id" value="${item.id}">
      <label>Name<input name="name" required maxlength="255" value="${escapeHtml(item.name)}"></label>
      <label>Email<input name="email" type="email" required maxlength="255" value="${escapeHtml(item.email)}"></label>
      <label>Role<select name="role">
        <option value="CUSTOMER" ${item.role === "CUSTOMER" ? "selected" : ""}>CUSTOMER</option>
        <option value="ADMIN" ${item.role === "ADMIN" ? "selected" : ""}>ADMIN</option>
      </select></label>
      <p class="panel-footnote">Password updates are not supported by the user API.</p>`;
  } else {
    byId("editor-fields").innerHTML = `
      <label>Name<input name="name" required maxlength="255"></label>
      <label>Email<input name="email" type="email" required maxlength="255"></label>
      <label>Temporary password<input name="password" type="password" minlength="8" maxlength="128" required autocomplete="new-password"></label>
      <p class="panel-footnote">The registration API creates this account with the CUSTOMER role.</p>`;
  }
  byId("editor-dialog").showModal();
}

async function saveEditor(event) {
  event.preventDefault();
  if (!state.editor) return;
  const form = event.currentTarget;
  const values = new FormData(form);
  let method, path, body;
  let imageFile = null;
  let productCreated = false;
  if (state.editor.kind === "product") {
    productCreated = !state.editor.id;
    method = state.editor.id ? "PUT" : "POST";
    path = state.editor.id ? `/product/products/${state.editor.id}` : "/product/products";
    body = {
      name: values.get("name"),
      description: values.get("description"),
      category: values.get("category") || "general",
      price: Number(values.get("price")),
      stock: Number(values.get("stock")),
      image_url: String(values.get("image_url") || "").trim() || null,
    };
    imageFile = values.get("image_file");
  } else if (state.editor.id) {
    method = "PUT";
    path = `/user/api/users/${state.editor.id}`;
    body = { name: values.get("name"), email: values.get("email"), role: values.get("role") };
  } else {
    method = "POST";
    path = "/user/api/users/register";
    body = { name: values.get("name"), email: values.get("email"), password: values.get("password") };
  }
  const submit = byId("editor-submit");
  submit.disabled = true;
  byId("editor-error").textContent = "";
  try {
    const saved = await api(path, { method, body: JSON.stringify(body) });
    if (state.editor.kind === "product") {
      state.editor.id = saved.id;
      if (imageFile instanceof File && imageFile.size > 0) {
        const upload = new FormData();
        upload.set("file", imageFile);
        await api(`/product/products/${saved.id}/image`, { method: "POST", body: upload });
      }
    }
    byId("editor-dialog").close();
    const { kind, id } = state.editor;
    state.editor = null;
    if (kind === "user" && id === state.user?.id) {
      if (saved.role !== "ADMIN") {
        await logout();
        showLogin("Your ADMIN role was removed, so you were signed out.");
        return;
      }
      state.user = saved;
      byId("admin-name").textContent = saved.name;
    }
    const action = kind === "product" ? (productCreated ? "created" : "updated") : (id ? "updated" : "created");
    announce(`${kind === "product" ? "Product" : "User"} ${action}.`);
    kind === "product" ? await loadProducts() : await loadUsers();
  } catch (error) {
    const uploadFailed = state.editor?.kind === "product" && state.editor.id && imageFile instanceof File && imageFile.size > 0;
    byId("editor-error").textContent = uploadFailed ? `Product saved, but image upload failed: ${error.message}` : error.message;
  } finally {
    submit.disabled = false;
  }
}

async function deleteRecord(kind, id) {
  const label = "review";
  if (!window.confirm(`Delete ${label} #${id}? This cannot be undone.`)) return;
  const route = `/review/reviews/${id}`;
  await api(route, { method: "DELETE" });
  announce(`${label[0].toUpperCase()}${label.slice(1)} #${id} deleted.`);
  if (kind === "review") await fetchReviews();
}

async function toggleRecordStatus(kind, id, isActive) {
  const label = kind === "product" ? "product" : "user";
  if (isActive && !window.confirm(`Disable ${label} #${id}? It will be hidden from customers and retained in records.`)) return;
  const route = kind === "product" ? `/product/products/${id}/status` : `/user/api/users/${id}/status`;
  await api(route, { method: "PATCH", body: JSON.stringify({ is_active: !isActive }) });
  announce(`${label[0].toUpperCase()}${label.slice(1)} #${id} ${isActive ? "disabled" : "enabled"}.`);
  if (kind === "product") await loadProducts();
  else {
    await loadUsers();
    if (id === state.user?.id && isActive) {
      await logout();
      showLogin("Your account was disabled. Sign in with another admin account.");
    }
  }
}

async function viewOrder(id) {
  const order = await api(`/order/orders/${id}`);
  byId("order-title").innerHTML = `Order <em>#${order.id}.</em>`;
  byId("order-details").innerHTML = `
    <div class="order-detail-grid">
      <div class="detail-cell"><div class="detail-label">Customer ID</div><div class="detail-value">${order.user_id}</div></div>
      <div class="detail-cell"><div class="detail-label">Status</div><div class="detail-value">${escapeHtml(orderStatusLabel(order.status))}</div></div>
      <div class="detail-cell"><div class="detail-label">Placed</div><div class="detail-value">${new Date(order.created_at).toLocaleString()}</div></div>
      <div class="detail-cell"><div class="detail-label">Total</div><div class="detail-value">${money(order.total)}</div></div>
    </div>
    <div class="order-detail-items"><h3>Items</h3>${order.items.map((item) => `
      <div class="detail-list-row"><span>${escapeHtml(item.product_name)} × ${item.quantity}</span><strong>${money(item.unit_price * item.quantity)}</strong></div>`).join("")}</div>
    <div class="order-detail-history"><h3>Status history</h3>${order.history.map((entry) => `
      <div class="detail-list-row"><span>${escapeHtml(orderStatusLabel(entry.status))} · ${escapeHtml(entry.note)}</span><span>${new Date(entry.created_at).toLocaleString()}</span></div>`).join("")}</div>`;
  byId("order-dialog").showModal();
}

async function viewRecord(kind, id) {
  const isProduct = kind === "product";
  const record = isProduct
    ? await api(`/product/products/${id}?include_disabled=true`)
    : await api(`/user/api/users/${id}`);
  byId("record-eyebrow").textContent = isProduct ? "Catalogue record" : "Account record";
  byId("record-title").innerHTML = `${isProduct ? "Product" : "User"} <em>#${record.id}.</em>`;
  const fields = isProduct
    ? [
      ["Name", record.name], ["Category", record.category], ["Price", money(record.price)],
      ["Inventory", record.stock > 0 ? `${record.stock} available` : "Out of stock (0)"], ["Description", record.description],
      ["Status", record.is_active ? "Active" : `Disabled since ${new Date(record.disabled_at).toLocaleString()}`],
      ["Rating", record.rating_available ? `${record.rating.average_rating} / 5 · ${record.rating.review_count} reviews` : "Unavailable"],
    ]
    : [["Name", record.name], ["Email", record.email], ["Role", record.role], ["Status", record.is_active ? "Active" : `Disabled since ${new Date(record.disabled_at).toLocaleString()}`], ["Account ID", record.id]];
  byId("record-details").innerHTML = `<div class="order-detail-grid">${fields.map(([label, value]) => `
    <div class="detail-cell"><div class="detail-label">${escapeHtml(label)}</div><div class="detail-value">${escapeHtml(value)}</div></div>
  `).join("")}</div>`;
  byId("record-dialog").showModal();
}

async function logout() {
  localStorage.removeItem("common-goods-token");
  state.token = null;
  state.user = null;
  showLogin();
}

document.addEventListener("click", async (event) => {
  const close = event.target.closest("[data-close-editor]");
  if (close) {
    close.closest("dialog").close();
    return;
  }
  const tab = event.target.closest("button.admin-tab");
  if (tab) {
    selectPanel(tab.dataset.panel);
    return;
  }
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const id = Number(button.dataset.id);
  try {
    switch (button.dataset.action) {
      case "new-product": openEditor("product"); break;
      case "edit-product": openEditor("product", state.products.find((item) => item.id === id)); break;
      case "view-product": await viewRecord("product", id); break;
      case "toggle-product-status": await toggleRecordStatus("product", id, button.dataset.active === "true"); break;
      case "refresh-products": await loadProducts(); break;
      case "new-user": openEditor("user"); break;
      case "edit-user": openEditor("user", state.users.find((item) => item.id === id)); break;
      case "view-user": await viewRecord("user", id); break;
      case "toggle-user-status": await toggleRecordStatus("user", id, button.dataset.active === "true"); break;
      case "refresh-users": await loadUsers(); break;
      case "refresh-orders": await loadOrders(); break;
      case "view-order": await viewOrder(id); break;
      case "update-order": {
        const status = document.querySelector(`[data-status-select="${id}"]`).value;
        await api(`/order/orders/${id}/status`, {
          method: "PATCH",
          body: JSON.stringify({ status, note: status === "SHOP_CANCELLED" ? "Cancelled by shop" : "Updated by administrator" }),
        });
        announce(`Order #${id} moved to ${orderStatusLabel(status)}.`);
        await loadOrders();
        break;
      }
      case "cancel-order":
        if (window.confirm(`Cancel order #${id}? Stock will be released.`)) {
          await api(`/order/orders/${id}/cancel`, { method: "POST" });
          announce(`Order #${id} cancelled.`);
          await loadOrders();
        }
        break;
      case "refresh-reviews": await fetchReviews(); break;
      case "delete-review": await deleteRecord("review", id); break;
      case "edit-own-review": {
        const review = state.reviews.find((item) => item.id === id);
        if (review) {
          byId("admin-review-form").elements.rating.value = review.rating;
          byId("admin-review-form").elements.comment.value = review.comment;
          byId("admin-review-form").scrollIntoView({ behavior: "smooth", block: "center" });
        }
        break;
      }
    }
  } catch (error) {
    announce(error.message, true);
  }
});

byId("admin-login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const values = new FormData(form);
  const button = form.querySelector("button[type=submit]");
  button.disabled = true;
  byId("login-error").textContent = "";
  try {
    const session = await api("/user/api/users/login", {
      token: null,
      method: "POST",
      body: JSON.stringify({ email: values.get("email"), password: values.get("password") }),
    });
    const user = await api("/user/api/users/me", { token: session.access_token });
    if (user.role !== "ADMIN") throw new Error("This account does not have the ADMIN role.");
    form.reset();
    showConsole(user, session.access_token);
  } catch (error) {
    byId("login-error").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

byId("editor-form").addEventListener("submit", saveEditor);
byId("signout-button").addEventListener("click", logout);
byId("product-search").addEventListener("input", renderProducts);
byId("user-search").addEventListener("input", renderUsers);
byId("review-product-select").addEventListener("change", async (event) => {
  state.reviewProductId = event.target.value;
  await withPanelError(fetchReviews);
});
byId("admin-review-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = new FormData(event.currentTarget);
  const button = event.currentTarget.querySelector("button[type=submit]");
  button.disabled = true;
  await withPanelError(async () => {
    await api("/review/reviews", {
      method: "POST",
      body: JSON.stringify({
        product_id: Number(state.reviewProductId),
        rating: Number(values.get("rating")),
        comment: values.get("comment"),
      }),
    });
    event.currentTarget.reset();
    announce("Your review was saved.");
    await fetchReviews();
  });
  button.disabled = false;
});

document.querySelectorAll("dialog").forEach((dialog) => {
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
});

async function start() {
  const token = localStorage.getItem("common-goods-token");
  if (!token) return showLogin();
  try {
    const user = await api("/user/api/users/me", { token });
    if (user.role !== "ADMIN") return showLogin("This account does not have the ADMIN role. Sign in with an admin account.");
    showConsole(user, token);
  } catch (error) {
    showLogin(error.message);
  }
}

start();
