const state = {
  products: [],
  category: "all",
  query: "",
  sort: "id:asc",
  token: localStorage.getItem("common-goods-token"),
  user: null,
  cart: { items: [], total: 0 },
  activeProduct: null,
  authMode: "login",
};

const byId = (id) => document.getElementById(id);
const money = (value) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
const orderStatusLabel = (status) => ({
  SHOP_CANCELLED: "Shop Cancellation",
  SHIPPED: "Shipped",
  DELIVERED: "Delivered",
}[status] || status);
const escapeHtml = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
let toastTimer;

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.token) headers.set("Authorization", `Bearer ${state.token}`);
  if (options.body) headers.set("Content-Type", "application/json");
  const response = await fetch(path, { ...options, headers });
  if (response.status === 204) return null;
  const contentType = response.headers.get("content-type") || "";
  const result = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    let message = typeof result === "object" ? result.detail : result;
    if (Array.isArray(message)) message = message.map((item) => item.msg).join(", ");
    throw new Error(message || `Request failed (${response.status})`);
  }
  return result;
}

function showToast(message) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("visible"), 2800);
}

function openDialog(id) {
  const dialog = byId(id);
  if (!dialog.open) dialog.showModal();
}

function closeDialog(dialog) {
  dialog.close();
}

function requireSignIn(message = "Sign in to continue.") {
  showToast(message);
  openDialog("auth-dialog");
  return false;
}

function productIcon(product) {
  const category = (product.category || "").toLowerCase();
  const name = (product.name || "").toLowerCase();
  if (name.includes("laptop")) return "💻";
  if (name.includes("headphone")) return "🎧";
  if (name.includes("phone")) return "📱";
  if (name.includes("keyboard")) return "⌨️";
  if (name.includes("mouse")) return "🖱️";
  if (name.includes("monitor")) return "🖥️";
  if (name.includes("speaker")) return "🔊";
  if (name.includes("watch")) return "⌚";
  if (name.includes("webcam")) return "📷";
  if (name.includes("hub")) return "🔌";
  if (category === "audio") return "🎧";
  if (category === "wearables") return "⌚";
  return "✳";
}

function productImageMarkup(product, imageClass, fallbackClass, alt = "") {
  const image = product.image_url
    ? `<img class="${imageClass}" data-product-image src="${escapeHtml(product.image_url)}" alt="${escapeHtml(alt)}" loading="lazy">`
    : "";
  return `${image}<span class="${fallbackClass}" data-image-fallback aria-hidden="true"${product.image_url ? " hidden" : ""}>${productIcon(product)}</span>`;
}

function bindProductImageFallbacks(root) {
  root.querySelectorAll("[data-product-image]").forEach((image) => {
    image.addEventListener("error", () => {
      const fallback = image.parentElement?.querySelector("[data-image-fallback]");
      image.remove();
      if (fallback) fallback.hidden = false;
    }, { once: true });
  });
}

function renderCategories() {
  const categories = ["all", ...new Set(state.products.map((product) => product.category).filter(Boolean))];
  byId("category-list").innerHTML = categories.map((category) => `
    <button class="category-chip ${state.category === category ? "active" : ""}"
      type="button" data-category="${escapeHtml(category)}">${escapeHtml(category)}</button>
  `).join("");
}

function visibleProducts() {
  let products = state.products.filter((product) => {
    const matchesCategory = state.category === "all" || product.category === state.category;
    const text = `${product.name} ${product.description} ${product.category}`.toLowerCase();
    return matchesCategory && text.includes(state.query.toLowerCase());
  });
  const [sortKey, direction] = state.sort.split(":");
  if (sortKey !== "id") {
    products = [...products].sort((a, b) => {
      const compared = typeof a[sortKey] === "string"
        ? a[sortKey].localeCompare(b[sortKey])
        : a[sortKey] - b[sortKey];
      return direction === "desc" ? -compared : compared;
    });
  }
  return products;
}

function renderProducts() {
  const products = visibleProducts();
  byId("product-grid").innerHTML = products.map((product, index) => `
    <article class="product-card">
      <div class="product-art tone-${index % 6}" data-action="details" data-id="${product.id}">
        <span class="product-badge">${escapeHtml(product.category || "Everyday")}</span>
        ${product.stock < 1 ? '<span class="product-out-of-stock">Out of stock</span>' : ""}
        ${productImageMarkup(product, "product-photo", "product-symbol")}
        <button class="quick-add" type="button" data-action="add" data-id="${product.id}"
          aria-label="Add ${escapeHtml(product.name)} to bag" ${product.stock < 1 ? "disabled" : ""}>+</button>
      </div>
      <div class="product-info">
        <div class="product-meta">
          <h3><button class="text-button" type="button" data-action="details" data-id="${product.id}">${escapeHtml(product.name)}</button></h3>
          <span class="product-price">${money(product.price)}</span>
        </div>
        <p class="product-category ${product.stock < 1 ? "sold-out" : ""}">${product.stock > 0 ? `${product.stock} in stock` : "Out of stock"}</p>
        <p class="product-rating"><span>✦</span> &nbsp;View product & reviews</p>
      </div>
    </article>
  `).join("");
  bindProductImageFallbacks(byId("product-grid"));
  byId("empty-products").hidden = products.length > 0;
  byId("product-grid").hidden = products.length === 0;
}

async function loadProducts() {
  byId("connection-note").hidden = true;
  byId("empty-products").hidden = true;
  byId("product-grid").hidden = false;
  byId("product-grid").innerHTML = '<div class="loading">Finding the good things…</div>';
  try {
    state.products = await api("/product/products?limit=200");
    renderCategories();
    renderProducts();
  } catch (error) {
    byId("product-grid").innerHTML = "";
    byId("product-grid").hidden = true;
    byId("connection-note").hidden = false;
    console.error("Could not load products", error);
  }
}

function updateAccount() {
  const button = byId("account-button");
  byId("welcome").textContent = state.user ? `Hello, ${state.user.name}` : "";
  button.textContent = state.user ? "Sign out" : "Sign in";
  byId("admin-link").hidden = state.user?.role !== "ADMIN";
  byId("cart-count").textContent = state.cart.items.reduce((sum, item) => sum + item.quantity, 0);
}

async function loadCart() {
  if (!state.token) {
    state.cart = { items: [], total: 0 };
    updateAccount();
    return;
  }
  state.cart = await api("/order/cart");
  updateAccount();
}

function renderCart() {
  const container = byId("cart-content");
  if (!state.user) {
    container.innerHTML = `
      <div class="cart-empty"><span>✳</span><h3>Your bag is waiting.</h3>
        <p>Sign in to see your bag and pick up where you left off.</p>
        <button class="button button-dark" type="button" data-action="signin">Sign in</button>
      </div>`;
    return;
  }
  if (!state.cart.items.length) {
    container.innerHTML = `
      <div class="cart-empty"><span>✳</span><h3>A little room for lovely.</h3>
        <p>Your bag is empty. Find something you'll use every day.</p>
        <button class="button button-dark" type="button" data-action="shop">Explore the collection</button>
      </div>`;
    return;
  }
  container.innerHTML = `
    ${state.cart.items.map((item) => `
      <div class="cart-line">
        <div class="cart-thumb" aria-hidden="true">✳</div>
        <div><div class="cart-product-name">${escapeHtml(item.product_name)}</div>
          <div class="cart-product-detail">${item.quantity} × ${money(item.unit_price)}</div></div>
        <button class="remove-item" type="button" data-action="remove" data-id="${item.product_id}"
          aria-label="Remove ${escapeHtml(item.product_name)}">×</button>
      </div>`).join("")}
    <div class="cart-summary"><span>Subtotal</span><strong>${money(state.cart.total)}</strong></div>
    <p class="cart-hint">Prices and availability are confirmed when you check out.</p>
    <button class="button button-dark button-wide" type="button" data-action="checkout">Continue to checkout <span>↗</span></button>`;
}

function setAuthMode(mode) {
  state.authMode = mode;
  const registering = mode === "register";
  byId("name-field").hidden = !registering;
  byId("name-field").querySelector("input").required = registering;
  byId("auth-title").innerHTML = registering ? "Make yourself <em>at home.</em>" : "Sign in <em>and settle in.</em>";
  byId("auth-submit").innerHTML = registering ? "Create account <span aria-hidden=\"true\">↗</span>" : "Sign in <span aria-hidden=\"true\">↗</span>";
  byId("auth-form").elements.password.autocomplete = registering ? "new-password" : "current-password";
  document.querySelectorAll("[data-auth-mode]").forEach((tab) => {
    const selected = tab.dataset.authMode === mode;
    tab.classList.toggle("selected", selected);
    tab.setAttribute("aria-selected", String(selected));
  });
  byId("auth-error").textContent = "";
}

async function authenticate(email, password, name) {
  if (state.authMode === "register") {
    await api("/user/api/users/register", {
      method: "POST",
      body: JSON.stringify({ name, email, password }),
    });
  }
  const result = await api("/user/api/users/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  state.token = result.access_token;
  localStorage.setItem("common-goods-token", state.token);
  state.user = await api("/user/api/users/me");
  await loadCart();
  updateAccount();
  closeDialog(byId("auth-dialog"));
  showToast(state.authMode === "register" ? "Welcome to bayong ni MG." : `Welcome back, ${state.user.name}.`);
}

async function showProduct(id) {
  const product = await api(`/product/products/${id}`);
  state.activeProduct = product;
  const detail = byId("product-detail");
  const rating = product.rating_available && product.rating
    ? `✦ ${product.rating.average_rating} <span>(${product.rating.review_count} reviews)</span>`
    : "No reviews yet";
  detail.innerHTML = `
    <div class="product-detail-layout">
      <div class="detail-art">${productImageMarkup(product, "detail-photo", "detail-symbol", product.name)}</div>
      <div class="detail-copy">
        <p class="eyebrow">${escapeHtml(product.category || "The collection")}</p>
        <h2 id="product-name">${escapeHtml(product.name)}</h2>
        <p class="detail-price">${money(product.price)}</p>
        <p class="detail-description">${escapeHtml(product.description)}</p>
        <p class="detail-stock ${product.stock < 1 ? "sold-out" : ""}">${product.stock > 0 ? `${product.stock} in stock` : "Out of stock"}</p>
        <button class="button button-dark" type="button" data-action="add" data-id="${product.id}" ${product.stock < 1 ? "disabled" : ""}>Add to bag <span aria-hidden="true">＋</span></button>
        <div class="review-block">
          <h3>Kind words <span class="product-rating">${rating}</span></h3>
          <div class="review-list" id="review-list"><p class="review-empty">Loading reviews…</p></div>
          ${state.user ? `
            <form class="review-form" id="review-form">
              <label class="visually-hidden" for="review-rating">Your rating</label>
              <select id="review-rating" name="rating" aria-label="Your rating">
                <option value="5">★★★★★</option><option value="4">★★★★☆</option>
                <option value="3">★★★☆☆</option><option value="2">★★☆☆☆</option><option value="1">★☆☆☆☆</option>
              </select>
              <label class="visually-hidden" for="review-comment">Write a review</label>
              <input id="review-comment" name="comment" maxlength="2000" placeholder="Share a thought…" required>
              <button class="button button-outline" type="submit">Leave a review</button>
            </form>` : '<p class="login-prompt">Sign in to leave a review.</p>'}
        </div>
      </div>
    </div>`;
  bindProductImageFallbacks(detail);
  openDialog("product-dialog");
  loadReviews(product.id);
}

async function loadReviews(productId) {
  const list = byId("review-list");
  try {
    const reviews = await api(`/review/reviews/product/${productId}?limit=20`);
    list.innerHTML = reviews.length ? reviews.map((review) => `
      <article class="review-item"><strong>${"★".repeat(review.rating)}${"☆".repeat(5 - review.rating)} &nbsp; ${escapeHtml(review.user_email)}</strong>
        <p>${escapeHtml(review.comment || "A lovely everyday find.")}</p></article>`).join("")
      : '<p class="review-empty">No reviews just yet. You could be the first.</p>';
  } catch (error) {
    list.innerHTML = '<p class="review-empty">Reviews are taking a little break. Please try again later.</p>';
    console.error("Could not load reviews", error);
    return;
  }
  if (!state.user || state.activeProduct?.id !== productId) return;
  try {
    const reviews = await api("/review/reviews/mine");
    const myReview = reviews.find((review) => review.product_id === productId);
    const form = byId("review-form");
    if (myReview && form && state.activeProduct?.id === productId) {
      form.elements.rating.value = String(myReview.rating);
      form.elements.comment.value = myReview.comment;
    }
  } catch (error) {
    console.error("Could not load your saved review", error);
    showToast(`Could not load your saved rating: ${error.message}`);
  }
}

function orderCard(order) {
  const canCancel = ["PLACED", "CONFIRMED"].includes(order.status);
  const history = order.history.map((entry) => `${escapeHtml(orderStatusLabel(entry.status))}${entry.note ? ` — ${escapeHtml(entry.note)}` : ""}`).join(" · ");
  return `
    <article class="order-card">
      <div class="order-top">
        <div class="order-reference"><strong>Order #${order.id}</strong>Placed ${new Date(order.created_at).toLocaleDateString()}</div>
        <span class="status-pill">${escapeHtml(orderStatusLabel(order.status).toLowerCase())}</span>
      </div>
      <div class="order-items">${order.items.map((item) => `
        <div>${escapeHtml(item.product_name)} <span>× ${item.quantity}</span></div>`).join("")}</div>
      <div class="order-bottom"><span class="order-total">Total ${money(order.total)}</span>
        <div class="order-actions">${canCancel ? `<button class="button button-outline" data-action="cancel-order" data-id="${order.id}" type="button">Cancel order</button>` : ""}</div>
      </div>
      <div class="order-history">Order journey: ${history}</div>
    </article>`;
}

async function showOrders() {
  if (!state.user) return requireSignIn("Sign in to see your orders.");
  byId("collection").hidden = true;
  byId("orders-section").hidden = false;
  document.querySelectorAll(".nav-link").forEach((link) => link.classList.toggle("active", link.id === "orders-link"));
  byId("orders-list").innerHTML = '<div class="loading">Gathering your orders…</div>';
  try {
    const orders = await api("/order/orders");
    byId("orders-list").innerHTML = orders.length
      ? orders.map(orderCard).join("")
      : '<div class="orders-empty">No orders yet. Your next favourite is waiting in the collection.</div>';
  } catch (error) {
    byId("orders-list").innerHTML = `<div class="orders-empty">${escapeHtml(error.message)}</div>`;
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function showShop() {
  byId("orders-section").hidden = true;
  byId("collection").hidden = false;
  document.querySelectorAll(".nav-link").forEach((link) => link.classList.toggle("active", link.id === "shop-link"));
}

async function addToCart(id) {
  if (!state.user) return requireSignIn("Sign in to add something to your bag.");
  try {
    state.cart = await api("/order/cart/items", {
      method: "POST",
      body: JSON.stringify({ product_id: Number(id), quantity: 1 }),
    });
    updateAccount();
    showToast("Added to your bag.");
  } catch (error) {
    showToast(error.message);
  }
}

async function openCart() {
  if (!state.user) {
    renderCart();
    openDialog("cart-dialog");
    return;
  }
  try {
    await loadCart();
    renderCart();
    openDialog("cart-dialog");
  } catch (error) {
    showToast(error.message);
  }
}

async function checkout() {
  try {
    const order = await api("/order/orders", { method: "POST" });
    state.cart = { items: [], total: 0 };
    updateAccount();
    closeDialog(byId("cart-dialog"));
    showToast(`Order #${order.id} is in the works.`);
    showShop();
    await loadProducts();
  } catch (error) {
    await loadProducts();
    showToast(error.message);
  }
}

async function signOut() {
  state.token = null;
  state.user = null;
  state.cart = { items: [], total: 0 };
  localStorage.removeItem("common-goods-token");
  updateAccount();
  showToast("You've signed out.");
  if (!byId("orders-section").hidden) showShop();
}

document.addEventListener("click", async (event) => {
  const closeButton = event.target.closest("[data-close]");
  if (closeButton) {
    closeDialog(closeButton.closest("dialog"));
    return;
  }
  const authTab = event.target.closest("[data-auth-mode]");
  if (authTab) {
    setAuthMode(authTab.dataset.authMode);
    return;
  }
  const categoryButton = event.target.closest("[data-category]");
  if (categoryButton) {
    state.category = categoryButton.dataset.category;
    renderCategories();
    renderProducts();
    return;
  }
  const action = event.target.closest("[data-action]");
  if (!action) return;
  const id = action.dataset.id;
  switch (action.dataset.action) {
    case "details":
      try { await showProduct(id); } catch (error) { showToast(error.message); }
      break;
    case "add":
      await addToCart(id);
      break;
    case "signin":
      closeDialog(byId("cart-dialog"));
      openDialog("auth-dialog");
      break;
    case "shop":
      closeDialog(byId("cart-dialog"));
      byId("collection").scrollIntoView({ behavior: "smooth" });
      break;
    case "remove":
      try {
        state.cart = await api(`/order/cart/items/${id}`, { method: "DELETE" });
        updateAccount();
        renderCart();
      } catch (error) { showToast(error.message); }
      break;
    case "checkout":
      await checkout();
      break;
    case "cancel-order":
      try {
        await api(`/order/orders/${id}/cancel`, { method: "POST" });
        showToast(`Order #${id} cancelled.`);
        await showOrders();
      } catch (error) { showToast(error.message); }
      break;
  }
});

byId("account-button").addEventListener("click", () => {
  if (state.user) signOut();
  else { setAuthMode("login"); openDialog("auth-dialog"); }
});
byId("cart-button").addEventListener("click", openCart);
byId("shop-link").addEventListener("click", showShop);
byId("orders-link").addEventListener("click", showOrders);
byId("back-to-shop").addEventListener("click", showShop);
byId("discover-button").addEventListener("click", () => byId("collection").scrollIntoView({ behavior: "smooth" }));
byId("retry-button").addEventListener("click", loadProducts);
byId("search-input").addEventListener("input", (event) => {
  state.query = event.target.value.trim();
  renderProducts();
});
byId("sort-select").addEventListener("change", (event) => {
  state.sort = event.target.value;
  renderProducts();
});

byId("auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const values = new FormData(form);
  const submit = byId("auth-submit");
  submit.disabled = true;
  byId("auth-error").textContent = "";
  try {
    await authenticate(values.get("email"), values.get("password"), values.get("name"));
    form.reset();
  } catch (error) {
    byId("auth-error").textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});

byId("product-detail").addEventListener("submit", async (event) => {
  if (event.target.id !== "review-form") return;
  event.preventDefault();
  if (!state.user || !state.activeProduct) return requireSignIn("Sign in to leave a review.");
  const form = event.target;
  const values = new FormData(form);
  const submit = form.querySelector("button");
  submit.disabled = true;
  try {
    await api("/review/reviews", {
      method: "POST",
      body: JSON.stringify({
        product_id: state.activeProduct.id,
        rating: Number(values.get("rating")),
        comment: values.get("comment"),
      }),
    });
    showToast("Thanks for sharing a kind word.");
    await showProduct(state.activeProduct.id);
  } catch (error) {
    showToast(error.message);
    submit.disabled = false;
  }
});

for (const dialog of document.querySelectorAll("dialog")) {
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closeDialog(dialog);
  });
}

async function restoreSession() {
  if (!state.token) {
    updateAccount();
    return;
  }
  try {
    state.user = await api("/user/api/users/me");
    await loadCart();
  } catch (error) {
    state.token = null;
    state.user = null;
    state.cart = { items: [], total: 0 };
    localStorage.removeItem("common-goods-token");
    console.warn("Saved sign-in expired", error);
  }
  updateAccount();
}

async function start() {
  await Promise.all([loadProducts(), restoreSession()]);
}

start();
