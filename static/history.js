(function () {
  const searchInput = document.getElementById("search-input");
  const storeFilter = document.getElementById("store-filter");
  const rows = Array.from(document.querySelectorAll("#bills-body tr"));
  const noResultsMsg = document.getElementById("no-results-msg");

  function applyFilter() {
    const query = (searchInput.value || "").trim().toLowerCase();
    const store = storeFilter.value;
    let visibleCount = 0;
    rows.forEach((row) => {
      const matchesName = !query || row.dataset.name.includes(query);
      const matchesStore = !store || row.dataset.store === store;
      const visible = matchesName && matchesStore;
      row.style.display = visible ? "" : "none";
      if (visible) visibleCount++;
    });
    noResultsMsg.style.display = visibleCount ? "none" : "block";
  }

  if (searchInput) searchInput.addEventListener("input", applyFilter);
  if (storeFilter) storeFilter.addEventListener("change", applyFilter);

  document.querySelectorAll(".delete-bill-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      if (!window.confirm("Delete this bill? This cannot be undone.")) return;
      const res = await fetch(window.API_BASE + "/bills/" + id, { method: "DELETE" });
      if (res.ok) {
        const row = document.querySelector(`#bills-body tr[data-id="${id}"]`);
        if (row) row.remove();
      }
    });
  });
})();
