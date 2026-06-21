(function () {
  let nextClientId = 1;
  let editingBillId = null;
  const state = {
    people: [], // {client_id, name, code}
    items: [], // {client_id, name, price, buyer_ids: []}
  };

  const PALETTE_SIZE = 8;
  function colorIndex(clientId) {
    return clientId % PALETTE_SIZE;
  }

  const peopleList = document.getElementById("people-list");
  const addPersonForm = document.getElementById("add-person-form");
  const personNameInput = document.getElementById("person-name");
  const useLastBillBtn = document.getElementById("use-last-bill-btn");
  const groupSelect = document.getElementById("group-select");
  const saveGroupBtn = document.getElementById("save-group-btn");

  const itemBuyersRow = document.getElementById("item-buyers");
  const addItemForm = document.getElementById("add-item-form");
  const itemNameInput = document.getElementById("item-name");
  const itemPriceInput = document.getElementById("item-price");

  const itemsBody = document.getElementById("items-body");
  const noItemsMsg = document.getElementById("no-items-msg");

  const taxInput = document.getElementById("tax-input");
  const tipInput = document.getElementById("tip-input");
  const summaryCards = document.getElementById("summary-cards");

  const saveForm = document.getElementById("save-form");
  const saveBtn = document.getElementById("save-btn");
  const billNameInput = document.getElementById("bill-name");
  const billStoreInput = document.getElementById("bill-store");

  let toastContainer = document.querySelector(".toast-container");
  if (!toastContainer) {
    toastContainer = document.createElement("div");
    toastContainer.className = "toast-container";
    document.body.appendChild(toastContainer);
  }

  function showToast(message, type) {
    const toast = document.createElement("div");
    toast.className = "toast" + (type ? " " + type : "");
    toast.textContent = message;
    toastContainer.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transition = "opacity 0.3s";
      setTimeout(() => toast.remove(), 300);
    }, 2600);
  }

  function flashError(input) {
    input.classList.add("input-error");
    input.addEventListener(
      "input",
      () => input.classList.remove("input-error"),
      { once: true }
    );
  }

  function assignCode(name, existingCodes) {
    const candidates = name.toUpperCase().split("");
    for (const c of candidates) {
      if (/[A-Z]/.test(c) && !existingCodes.has(c)) return c;
    }
    for (let i = 0; i < 26; i++) {
      const c = String.fromCharCode(65 + i);
      if (!existingCodes.has(c)) return c;
    }
    return "?";
  }

  function addPerson(name) {
    name = name.trim();
    if (!name) return false;
    if (state.people.some((p) => p.name.toLowerCase() === name.toLowerCase())) {
      showToast(`${name} is already added.`, "error");
      return false;
    }
    const existingCodes = new Set(state.people.map((p) => p.code));
    const code = assignCode(name, existingCodes);
    state.people.push({ client_id: nextClientId++, name, code });
    return true;
  }

  function renderPeople() {
    peopleList.innerHTML = "";
    state.people.forEach((p) => {
      const idx = colorIndex(p.client_id);
      const li = document.createElement("li");
      const badge = document.createElement("span");
      badge.className = "person-badge";
      badge.style.background = `var(--p${idx}-bg)`;
      badge.style.color = `var(--p${idx}-fg)`;
      badge.textContent = p.code;
      const name = document.createElement("span");
      name.textContent = p.name;
      const remove = document.createElement("button");
      remove.className = "person-remove";
      remove.textContent = "✕";
      remove.title = "Remove person";
      remove.addEventListener("click", () => removePerson(p.client_id));
      li.append(badge, name, remove);
      peopleList.appendChild(li);
    });
    renderItemBuyers();
  }

  function removePerson(clientId) {
    const person = state.people.find((p) => p.client_id === clientId);
    if (
      !window.confirm(
        `Remove ${person ? person.name : "this person"}? This also clears them from any items.`
      )
    ) {
      return;
    }
    state.people = state.people.filter((p) => p.client_id !== clientId);
    state.items.forEach((item) => {
      item.buyer_ids = item.buyer_ids.filter((id) => id !== clientId);
    });
    renderPeople();
    renderItems();
    renderSummary();
  }

  function renderItemBuyers(checkedIds) {
    const checked = checkedIds || state.people.map((p) => p.client_id);
    itemBuyersRow.innerHTML = "";

    const label = document.createElement("span");
    label.className = "muted";
    label.textContent = state.people.length
      ? "Buyers"
      : "Add a person first to enable items";
    itemBuyersRow.appendChild(label);

    const disableItemForm = !state.people.length;
    itemNameInput.disabled = disableItemForm;
    itemPriceInput.disabled = disableItemForm;
    addItemForm.querySelector("button[type=submit]").disabled = disableItemForm;

    if (state.people.length) {
      const selectAllBtn = document.createElement("button");
      selectAllBtn.type = "button";
      selectAllBtn.className = "select-all-btn";
      selectAllBtn.textContent = "Select all";
      selectAllBtn.addEventListener("click", () => {
        const allIds = state.people.map((p) => p.client_id);
        renderItemBuyers(allIds);
      });
      itemBuyersRow.appendChild(selectAllBtn);
    }

    state.people.forEach((p) => {
      const idx = colorIndex(p.client_id);
      const isChecked = checked.includes(p.client_id);
      const wrapper = document.createElement("label");
      wrapper.className = "buyer-pill" + (isChecked ? " checked" : "");
      wrapper.style.background = isChecked ? `var(--p${idx}-bg)` : "";
      wrapper.style.color = isChecked ? `var(--p${idx}-fg)` : "";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = p.client_id;
      checkbox.checked = isChecked;
      checkbox.addEventListener("change", () => {
        wrapper.classList.toggle("checked", checkbox.checked);
        wrapper.style.background = checkbox.checked ? `var(--p${idx}-bg)` : "";
        wrapper.style.color = checkbox.checked ? `var(--p${idx}-fg)` : "";
      });
      const text = document.createElement("span");
      text.textContent = p.name;
      wrapper.append(checkbox, text);
      itemBuyersRow.appendChild(wrapper);
    });
  }

  function renderItems() {
    itemsBody.innerHTML = "";
    noItemsMsg.style.display = state.items.length ? "none" : "block";
    const peopleByClientId = Object.fromEntries(
      state.people.map((p) => [p.client_id, p])
    );
    state.items.forEach((item) => {
      const tr = document.createElement("tr");
      tr.className = "item-row";

      const nameTd = document.createElement("td");
      nameTd.className = "item-name-cell";
      nameTd.textContent = item.name;
      nameTd.title = "Click to edit";
      nameTd.addEventListener("click", () => editItemName(item, nameTd));

      const priceTd = document.createElement("td");
      priceTd.className = "item-price-cell";
      priceTd.textContent = "$" + item.price.toFixed(2);
      priceTd.title = "Click to edit";
      priceTd.addEventListener("click", () => editItemPrice(item, priceTd));

      const buyersTd = document.createElement("td");
      item.buyer_ids.forEach((id) => {
        const person = peopleByClientId[id];
        if (!person) return;
        const idx = colorIndex(person.client_id);
        const chip = document.createElement("span");
        chip.className = "buyer-chip";
        chip.style.background = `var(--p${idx}-bg)`;
        chip.style.color = `var(--p${idx}-fg)`;
        chip.textContent = person.name;
        buyersTd.appendChild(chip);
      });

      const actionsTd = document.createElement("td");
      actionsTd.className = "row-actions";
      const removeBtn = document.createElement("button");
      removeBtn.className = "icon-btn danger";
      removeBtn.title = "Remove item";
      removeBtn.innerHTML =
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg>';
      removeBtn.addEventListener("click", () => removeItem(item.client_id));
      actionsTd.appendChild(removeBtn);

      tr.append(nameTd, priceTd, buyersTd, actionsTd);
      itemsBody.appendChild(tr);
    });
  }

  function editItemName(item, cell) {
    const input = document.createElement("input");
    input.type = "text";
    input.value = item.name;
    input.style.height = "28px";
    cell.textContent = "";
    cell.appendChild(input);
    input.focus();
    input.select();

    function commit() {
      const val = input.value.trim();
      if (val) item.name = val;
      renderItems();
      renderSummary();
    }
    input.addEventListener("blur", commit);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") commit();
      if (e.key === "Escape") renderItems();
    });
  }

  function editItemPrice(item, cell) {
    const input = document.createElement("input");
    input.type = "number";
    input.step = "0.01";
    input.min = "0";
    input.value = item.price;
    input.style.height = "28px";
    cell.textContent = "";
    cell.appendChild(input);
    input.focus();
    input.select();

    function commit() {
      const val = parseFloat(input.value);
      if (!isNaN(val) && val >= 0) item.price = val;
      renderItems();
      renderSummary();
    }
    input.addEventListener("blur", commit);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") commit();
      if (e.key === "Escape") renderItems();
    });
  }

  function removeItem(clientId) {
    state.items = state.items.filter((i) => i.client_id !== clientId);
    renderItems();
    renderSummary();
  }

  function computeSummary() {
    const tax = parseFloat(taxInput.value) || 0;
    const tip = parseFloat(tipInput.value) || 0;
    const extra = tax + tip;
    const subtotals = {};
    state.people.forEach((p) => (subtotals[p.client_id] = 0));

    state.items.forEach((item) => {
      const buyers = item.buyer_ids;
      if (!buyers.length) return;
      const share = item.price / buyers.length;
      buyers.forEach((id) => {
        if (id in subtotals) subtotals[id] += share;
      });
    });

    const totalBeforeTax = Object.values(subtotals).reduce((a, b) => a + b, 0);
    const split = {};
    state.people.forEach((p) => {
      const subtotal = subtotals[p.client_id];
      split[p.client_id] =
        totalBeforeTax > 0
          ? Math.round((subtotal + (subtotal / totalBeforeTax) * extra) * 100) / 100
          : 0;
    });

    const total = Math.round((totalBeforeTax + extra) * 100) / 100;
    return { subtotals, split, total };
  }

  let lastRenderedValues = {};

  function renderSummary() {
    const { subtotals, split, total } = computeSummary();
    summaryCards.innerHTML = "";
    state.people.forEach((p) => {
      const idx = colorIndex(p.client_id);
      const card = document.createElement("div");
      card.className = "metric-card";
      card.style.borderLeftColor = `var(--p${idx}-fg)`;
      const label = document.createElement("p");
      label.className = "metric-label";
      label.textContent = p.name;
      const value = document.createElement("p");
      value.className = "metric-value";
      const formatted = "$" + split[p.client_id].toFixed(2);
      value.textContent = formatted;
      const key = "p" + p.client_id;
      if (lastRenderedValues[key] && lastRenderedValues[key] !== formatted) {
        value.classList.add("pulse");
      }
      lastRenderedValues[key] = formatted;
      const sub = document.createElement("p");
      sub.className = "metric-sub";
      sub.textContent = "subtotal $" + subtotals[p.client_id].toFixed(2);
      card.append(label, value, sub);
      summaryCards.appendChild(card);
    });
    const totalCard = document.createElement("div");
    totalCard.className = "metric-card";
    const totalLabel = document.createElement("p");
    totalLabel.className = "metric-label";
    totalLabel.textContent = "Total";
    const totalValue = document.createElement("p");
    totalValue.className = "metric-value";
    const totalFormatted = "$" + total.toFixed(2);
    totalValue.textContent = totalFormatted;
    if (lastRenderedValues.total && lastRenderedValues.total !== totalFormatted) {
      totalValue.classList.add("pulse");
    }
    lastRenderedValues.total = totalFormatted;
    totalCard.append(totalLabel, totalValue);
    summaryCards.appendChild(totalCard);
  }

  addPersonForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const name = personNameInput.value.trim();
    if (!name) {
      flashError(personNameInput);
      return;
    }
    const added = addPerson(name);
    if (!added) {
      flashError(personNameInput);
      return;
    }
    personNameInput.value = "";
    personNameInput.focus();
    renderPeople();
    renderSummary();
  });

  if (useLastBillBtn) {
    useLastBillBtn.addEventListener("click", () => {
      const names = JSON.parse(useLastBillBtn.dataset.people || "[]");
      let addedAny = false;
      names.forEach((name) => {
        if (addPerson(name)) addedAny = true;
      });
      if (addedAny) {
        renderPeople();
        renderSummary();
      }
      useLastBillBtn.disabled = true;
    });
  }

  async function loadGroups() {
    if (!groupSelect) return;
    try {
      const res = await fetch(window.API_BASE + "/api/groups");
      const groups = await res.json();
      groupSelect.innerHTML = '<option value="">Load a group...</option>';
      groups.forEach((g) => {
        const opt = document.createElement("option");
        opt.value = JSON.stringify(g.people);
        opt.textContent = g.name;
        groupSelect.appendChild(opt);
      });
    } catch (err) {
      // groups are a nice-to-have; ignore failures silently
    }
  }

  if (groupSelect) {
    groupSelect.addEventListener("change", () => {
      if (!groupSelect.value) return;
      const names = JSON.parse(groupSelect.value);
      let addedAny = false;
      names.forEach((name) => {
        if (addPerson(name)) addedAny = true;
      });
      if (addedAny) {
        renderPeople();
        renderSummary();
      }
      groupSelect.value = "";
    });
  }

  if (saveGroupBtn) {
    saveGroupBtn.addEventListener("click", async () => {
      if (!state.people.length) {
        showToast("Add some people first.", "error");
        return;
      }
      const name = window.prompt("Name this group:");
      if (!name || !name.trim()) return;
      try {
        const res = await fetch(window.API_BASE + "/api/groups", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: name.trim(),
            people: state.people.map((p) => p.name),
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Failed to save group.", "error");
          return;
        }
        showToast("Group saved!", "success");
        loadGroups();
      } catch (err) {
        showToast("Failed to save group.", "error");
      }
    });
  }

  addItemForm.addEventListener("submit", (e) => {
    e.preventDefault();

    if (!state.people.length) {
      showToast("Add a person before adding items.", "error");
      return;
    }

    const name = itemNameInput.value.trim();
    const price = parseFloat(itemPriceInput.value);
    if (!name) {
      flashError(itemNameInput);
      return;
    }
    if (isNaN(price) || price <= 0) {
      flashError(itemPriceInput);
      return;
    }
    const buyerIds = Array.from(
      itemBuyersRow.querySelectorAll("input[type=checkbox]:checked")
    ).map((cb) => parseInt(cb.value, 10));

    if (!buyerIds.length) {
      showToast("Select at least one buyer.", "error");
      return;
    }

    state.items.push({
      client_id: nextClientId++,
      name,
      price,
      buyer_ids: buyerIds,
    });
    itemNameInput.value = "";
    itemPriceInput.value = "";
    itemNameInput.focus();
    renderItems();
    renderSummary();
  });

  taxInput.addEventListener("input", renderSummary);
  tipInput.addEventListener("input", renderSummary);

  saveForm.addEventListener("submit", async (e) => {
    e.preventDefault();

    if (!state.people.length) {
      showToast("Add at least one person first.", "error");
      return;
    }
    if (!billNameInput.value.trim()) {
      flashError(billNameInput);
      return;
    }
    if (!billStoreInput.value.trim()) {
      flashError(billStoreInput);
      return;
    }

    const payload = {
      name: billNameInput.value.trim(),
      store: billStoreInput.value.trim(),
      tax: parseFloat(taxInput.value) || 0,
      tip: parseFloat(tipInput.value) || 0,
      people: state.people.map((p) => ({
        client_id: p.client_id,
        name: p.name,
        code: p.code,
      })),
      items: state.items.map((i) => ({
        name: i.name,
        price: i.price,
        buyer_ids: i.buyer_ids,
      })),
    };

    saveBtn.disabled = true;
    const originalLabel = saveBtn.textContent;
    saveBtn.textContent = editingBillId ? "Updating..." : "Saving...";

    const url = editingBillId ? window.API_BASE + "/api/bills/" + editingBillId : window.API_BASE + "/api/bills";
    const method = editingBillId ? "PUT" : "POST";

    try {
      const res = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Failed to save bill.", "error");
        saveBtn.disabled = false;
        saveBtn.textContent = originalLabel;
        return;
      }
      showToast(editingBillId ? "Bill updated!" : "Bill saved!", "success");
      setTimeout(() => {
        window.location.href = window.API_BASE + "/bills/" + data.id;
      }, 400);
    } catch (err) {
      showToast("Failed to save bill.", "error");
      saveBtn.disabled = false;
      saveBtn.textContent = originalLabel;
    }
  });

  function hydrateFromInitialState() {
    const tag = document.getElementById("initial-state");
    if (!tag) return;
    const initial = JSON.parse(tag.textContent);
    editingBillId = initial.bill_id;

    nextClientId = 1;
    state.people = initial.people.map((p) => {
      nextClientId = Math.max(nextClientId, p.client_id + 1);
      return { client_id: p.client_id, name: p.name, code: p.code };
    });
    state.items = initial.items.map((i) => {
      nextClientId = Math.max(nextClientId, i.client_id + 1);
      return {
        client_id: i.client_id,
        name: i.name,
        price: i.price,
        buyer_ids: i.buyer_ids,
      };
    });

    billNameInput.value = initial.name;
    billStoreInput.value = initial.store;
    taxInput.value = initial.tax;
    tipInput.value = initial.tip;
    saveBtn.textContent = "Update bill";
    if (useLastBillBtn) useLastBillBtn.style.display = "none";
  }

  hydrateFromInitialState();
  loadGroups();
  renderPeople();
  renderItems();
  renderSummary();
})();
